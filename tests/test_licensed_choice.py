"""Tests for the user's choice of licensed tools at ``funsuite setup`` (T668, board decisions 77 and 78).

Every package is a synthetic stand-in made by the tests that already exist for the three tools (``make_signalp``, ``make_phobius``,
``make_deeploc2``): no file of SignalP 6, DeepLoc 2.1 or Phobius is in the repository. The prompt is driven through an injected input
function (never a terminal); ``tests/conftest.py`` gives each test its own empty asset root for every licensed tool.

Covered: the record and the states it gives (:func:`licensed_use`), the pre-flight in its two states, the record surviving a new copy and
not being a package file, the prompt, the non-interactive option and the stop that names it, a tool chosen without files, the recorded choice
kept by a plain run and changed by an option, an installation made before T668, ``--check-only`` printing the choice, the CLI's exit
statuses, ``GET /api/health``'s summary and the run-time records ("not chosen at setup", never "not installed").
"""

from __future__ import annotations

import io
import json
import shutil
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from test_deeploc2 import make_deeploc2
from test_phobius_assets import make_phobius
from test_signalp6_assets import make_signalp

from funsuite_bgc_np import cli, interproscan, licensed_tools, setup_tools
from funsuite_bgc_np.bgc_annotate.annotator import annotator_tools, unrequested_licensed_tools
from funsuite_bgc_np.licensed_tools import (
    BASIS_CHOSEN,
    BASIS_DECLINED,
    BASIS_EXPLICIT_DIR,
    BASIS_INSTALLED,
    BASIS_UNDECIDED,
    BASIS_UNREADABLE,
    CHOICE_NAME,
    MANIFEST_NAME,
    NOT_CHOSEN,
)
from funsuite_bgc_np.setup_tools import (
    OPTIONAL,
    check_tool_health,
    ensure_tool_ready,
    record_licensed_choices,
    required_tools_for_step,
    resolve_licensed_choices,
    setup_all_tools,
    setup_plan,
)

PROMPT_TOOLS = ("signalp6", "deeploc2", "phobius", "targetp")
real_health = check_tool_health


def answers(*texts: str):
    """An injected input function: it gives the texts in turn and keeps what it was asked."""
    asked: list[str] = []
    remaining = list(texts)

    def ask(question: str) -> str:
        asked.append(question)
        if not remaining:
            raise EOFError
        return remaining.pop(0)

    ask.asked = asked  # type: ignore[attr-defined]
    return ask


def never_asked(question: str) -> str:
    raise AssertionError(f"nobody should have been asked: {question}")


@pytest.fixture(autouse=True)
def no_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    """Nobody is at a terminal in these tests, even under ``pytest -s`` in one: a test that wants the prompt injects ``ask``."""
    monkeypatch.setattr("sys.stdin", io.StringIO(""))


@pytest.fixture
def quiet() -> list[str]:
    return []


def test_setup_asks_only_where_there_is_a_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    assert setup_tools.terminal_ask() is None  # stdin is not a terminal
    terminal = MagicMock()
    terminal.isatty.return_value = True
    monkeypatch.setattr("sys.stdin", terminal)
    monkeypatch.setattr("sys.stdout", terminal)
    assert setup_tools.terminal_ask() is input
    monkeypatch.setattr("sys.stdout", io.StringIO())  # output piped to a file: the question could not be read
    assert setup_tools.terminal_ask() is None


# --------------------------------------------------------------------------------------------------
# The record and the states it gives
# --------------------------------------------------------------------------------------------------


def test_with_nothing_recorded_and_nothing_installed_the_tool_is_not_chosen() -> None:
    use = licensed_tools.licensed_use("phobius")
    assert (use.requested, use.basis) == (False, BASIS_UNDECIDED)
    assert use.words == "not chosen at setup: no choice recorded, not used"
    assert licensed_tools.read_choice("phobius") is None and not licensed_tools.is_requested("phobius")


def test_a_recorded_answer_decides_and_says_when_and_how() -> None:
    record = licensed_tools.record_choice("signalp6", True, decided_by="--licensed signalp6")
    assert record["tool"] == "signalp6" and record["use"] is True and record["format"] == licensed_tools.CHOICE_FORMAT
    assert record["decided_by"] == "--licensed signalp6" and record["decided_at"].endswith("Z")
    assert licensed_tools.choice_path("signalp6").name == CHOICE_NAME
    assert licensed_tools.choice_path("signalp6").is_file()
    use = licensed_tools.licensed_use("signalp6")
    assert (use.requested, use.basis, use.decided_by) == (True, BASIS_CHOSEN, "--licensed signalp6")
    assert use.words.startswith("used (chosen at setup 20") and "--licensed signalp6" in use.words
    licensed_tools.record_choice("signalp6", False, decided_by="prompt")
    use = licensed_tools.licensed_use("signalp6")
    assert (use.requested, use.basis) == (False, BASIS_DECLINED) and use.words.startswith(f"{NOT_CHOSEN} (20")
    assert not list(licensed_tools.package_root("signalp6").glob(".*partial*"))  # the file is replaced whole


def test_an_installed_copy_with_no_record_counts_as_chosen_until_the_user_answers(tmp_path: Path) -> None:
    """An installation made before T668: nothing records a choice, and a run must keep working."""
    licensed_tools.install_package("signalp6", make_signalp(tmp_path / "dl"), say=lambda _m: None)
    use = licensed_tools.licensed_use("signalp6")
    assert (use.requested, use.basis) == (True, BASIS_INSTALLED)
    assert "counts as chosen until 'funsuite setup' asks" in use.words
    health = check_tool_health("signalp6")
    assert health["ready"] is True and health["requested"] is True and health["choice"] == BASIS_INSTALLED
    # the user's answer then wins over the copy that is on disk
    licensed_tools.record_choice("signalp6", False, decided_by="prompt")
    health = check_tool_health("signalp6")
    assert health["ready"] is False and health["optional"] is True and health["installed"] is True
    assert health["errors"][0].startswith(f"{NOT_CHOSEN}: SignalP 6.0 (fast) was left out when you ran 'funsuite setup'")


def test_a_directory_variable_with_no_record_counts_as_chosen_and_stays_strict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FUNSUITE_PHOBIUS_DIR", str(tmp_path / "empty"))
    assert licensed_tools.licensed_use("phobius").basis == BASIS_EXPLICIT_DIR
    health = check_tool_health("phobius")
    assert health["ready"] is False and health["optional"] is False and "FUNSUITE_PHOBIUS_DIR names this directory" in health["errors"][0]
    # a recorded decline beats the variable: the tool is not requested
    licensed_tools.record_choice("phobius", False, decided_by="--licensed none")
    assert check_tool_health("phobius")["optional"] is True


def test_a_tool_chosen_that_is_not_installed_is_a_failure_naming_setup_never_an_optional_absence() -> None:
    licensed_tools.record_choice("deeploc2", True, decided_by="prompt")
    health = check_tool_health("deeploc2")
    assert health["ready"] is False and health["optional"] is False and health["requested"] is True
    (error,) = health["errors"]
    assert error.startswith("DeepLoc 2.1 was chosen at setup but is not installed in ") and "funsuite setup --tools deeploc2" in error
    assert "not chosen" not in error


def test_an_unreadable_record_stops_the_pre_flight_instead_of_dropping_the_tool() -> None:
    licensed_tools.choice_path("signalp6").parent.mkdir(parents=True)
    licensed_tools.choice_path("signalp6").write_text("{not json")
    use = licensed_tools.licensed_use("signalp6")
    assert (use.requested, use.basis) == (True, BASIS_UNREADABLE)
    health = check_tool_health("signalp6")
    assert health["ready"] is False and health["optional"] is False
    assert "cannot be read" in health["errors"][0] and "funsuite setup --licensed signalp6" in health["errors"][0]
    licensed_tools.choice_path("signalp6").write_text(json.dumps({"tool": "phobius", "use": True}))  # another tool's record
    assert licensed_tools.licensed_use("signalp6").basis == BASIS_UNREADABLE


# --------------------------------------------------------------------------------------------------
# The record beside the copy
# --------------------------------------------------------------------------------------------------


def test_the_record_survives_a_new_copy_and_is_no_file_of_the_package(tmp_path: Path) -> None:
    licensed_tools.record_choice("signalp6", True, decided_by="--licensed-package")
    root = licensed_tools.package_root("signalp6")
    # the record alone is not "files that setup did not install": the first copy goes in
    manifest = licensed_tools.install_package("signalp6", make_signalp(tmp_path / "dl"), say=lambda _m: None)
    assert (root / CHOICE_NAME).is_file() and licensed_tools.licensed_use("signalp6").decided_by == "--licensed-package"
    assert CHOICE_NAME not in [record["path"] for record in manifest["files"]] and manifest["licence_files"][0]["path"] != CHOICE_NAME
    # another package replaces the copy and the answer stays
    other = make_signalp(tmp_path / "dl2", model=b"another model\n")
    licensed_tools.install_package("signalp6", other, say=lambda _m: None)
    assert licensed_tools.licensed_use("signalp6").decided_by == "--licensed-package"
    assert (root / "signalp-6-package" / "models" / "distilled_model_signalp6.pt").read_bytes() == b"another model\n"


def test_an_installed_copy_carried_to_another_host_is_a_valid_source_and_brings_no_choice(tmp_path: Path) -> None:
    """docs/linux_host.md rsyncs third_party/<tool>/ to the host and gives it to --licensed-package there."""
    licensed_tools.install_package("signalp6", make_signalp(tmp_path / "dl"), say=lambda _m: None)
    licensed_tools.record_choice("signalp6", True, decided_by="prompt")
    carried = tmp_path / "carried"
    shutil.copytree(licensed_tools.package_root("signalp6"), carried)
    assert (carried / CHOICE_NAME).is_file() and (carried / MANIFEST_NAME).is_file()
    files, _excluded = licensed_tools.scan_files(carried)
    assert CHOICE_NAME not in files and MANIFEST_NAME not in files
    assert licensed_tools.licence_files(carried) == ["signalp-6.0_license.txt"]  # "licen" in the record's name is not a licence file


def test_phobius_given_as_its_installed_root_is_read_from_its_inner_directory_alone(tmp_path: Path) -> None:
    licensed_tools.install_package("phobius", make_phobius(tmp_path / "dl"), say=lambda _m: None)
    licensed_tools.record_choice("phobius", True, decided_by="prompt")
    carried = tmp_path / "carried"
    shutil.copytree(licensed_tools.package_root("phobius"), carried)
    files, _excluded, licences = licensed_tools._package_files(licensed_tools.PHOBIUS, carried)
    assert all(name.startswith("phobius/") for name in files) and licences == []


# --------------------------------------------------------------------------------------------------
# The prompt
# --------------------------------------------------------------------------------------------------


def plan_of(*tools: str):
    return setup_plan(list(tools))


def test_the_prompt_lists_every_tool_with_its_licensor_licence_and_address(quiet: list[str]) -> None:
    plan = plan_of(*PROMPT_TOOLS)
    assert [step.tool for step in plan if step.licensed] == ["signalp6", "phobius", "deeploc2", "targetp"]  # the order of the numbers
    ask = answers("none")
    choices = resolve_licensed_choices(plan, None, None, ask, quiet.append)
    assert choices.answers == {tool: (False, "prompt") for tool in ("signalp6", "phobius", "deeploc2", "targetp")} and choices.failures == {}
    assert len(ask.asked) == 1 and "Which of these do you want to use?" in ask.asked[0]
    shown = "\n".join(quiet)
    assert "FunSuite never ships or downloads them" in shown and "A tool you choose is required" in shown
    assert "[1] signalp6: SignalP 6.0 (fast), DTU Health Tech: academic licence" in shown
    assert "[2] phobius: Phobius 1.01, Stockholm University (Stockholm Bioinformatics Centre): academic licence" in shown
    assert "[3] deeploc2: DeepLoc 2.1, DTU Health Tech: academic licence" in shown
    assert "[4] targetp: TargetP 2.0, DTU Health Tech: academic licence" in shown
    assert "https://services.healthtech.dtu.dk/services/TargetP-2.0/" in shown
    assert "https://software.sbc.su.se/phobius.html" in shown and "https://services.healthtech.dtu.dk/services/SignalP-6.0/" in shown


def test_a_choice_by_number_name_or_all_and_the_bad_answers(tmp_path: Path, quiet: list[str]) -> None:
    for tool, maker in (("signalp6", make_signalp), ("phobius", make_phobius), ("deeploc2", make_deeploc2)):
        licensed_tools.install_package(tool, maker(tmp_path / tool), say=lambda _m: None)
    order = ["signalp6", "phobius", "deeploc2"]
    plan = setup_plan(order)

    def decide(text: str):
        # all three are installed (no record: asked); chosen tools need no directory
        return resolve_licensed_choices(plan, None, None, answers(text), quiet.append).answers

    assert decide("1") == {"signalp6": (True, "prompt"), "phobius": (False, "prompt"), "deeploc2": (False, "prompt")}
    assert decide("3, phobius") == {"signalp6": (False, "prompt"), "phobius": (True, "prompt"), "deeploc2": (True, "prompt")}
    assert decide("NONE ") == {tool: (False, "prompt") for tool in order}
    assert all(use for use, _ in decide("all").values())
    assert not any(use for use, _ in decide("none").values())
    # an unknown word, a number out of range and an empty answer are asked again, never read as an answer
    quiet.clear()
    ask = answers("", "7", "signalp6")
    assert resolve_licensed_choices(plan, None, None, ask, quiet.append).answers["signalp6"] == (True, "prompt")
    assert len(ask.asked) == 3 and any("setup does not assume one" in line for line in quiet)
    assert any("'7' is not one of the tools above" in line for line in quiet)
    assert resolve_licensed_choices(plan, None, None, answers("foo", "2"), quiet.append).answers["phobius"] == (True, "prompt")
    assert any("'foo' is not one of the tools above" in line for line in quiet)
    with pytest.raises(ValueError, match="no valid answer after 3 tries; name the licensed tools with --licensed"):
        resolve_licensed_choices(plan, None, None, answers("x", "y", "z"), quiet.append)
    with pytest.raises(ValueError, match="its input ended; name them with --licensed"):
        resolve_licensed_choices(plan, None, None, answers(), quiet.append)


def test_a_tool_chosen_at_the_prompt_is_asked_for_its_directory_and_the_directory_is_checked(tmp_path: Path, quiet: list[str]) -> None:
    package = make_signalp(tmp_path / "dl")
    ask = answers("signalp6", str(tmp_path / "nowhere"), str(package))
    choices = resolve_licensed_choices(plan_of("signalp6"), None, None, ask, quiet.append)
    assert choices.failures == {} and choices.sources == {"signalp6": package.resolve()}
    assert choices.answers == {"signalp6": (True, "prompt")}
    assert any("does not exist" in line for line in quiet)
    assert "signalp-6-package" not in ask.asked[0] and "services.healthtech.dtu.dk" in ask.asked[1]
    # the directory is the inner one: read from its parent, as resolve_source does
    inner = package / "signalp-6-package"
    assert resolve_licensed_choices(plan_of("signalp6"), None, None, answers("1", str(inner)), quiet.append).sources == {
        "signalp6": package.resolve()
    }


def test_a_blank_directory_stops_asking_and_the_tool_fails_naming_the_command(quiet: list[str]) -> None:
    choices = resolve_licensed_choices(plan_of("phobius"), None, None, answers("phobius", ""), quiet.append)
    assert choices.sources == {} and set(choices.failures) == {"phobius"}
    message = choices.failures["phobius"]
    assert "you chose Phobius 1.01, which needs your own licensed copy, and no directory was given" in message
    assert "funsuite setup --tools phobius --licensed-package phobius=<the directory you extracted" in message
    assert "FUNSUITE_PHOBIUS_PACKAGE" in message and "funsuite setup --licensed none" in message


# --------------------------------------------------------------------------------------------------
# No terminal: the option, and the stop that names it
# --------------------------------------------------------------------------------------------------


def test_without_a_terminal_a_choice_given_is_needed_and_the_stop_names_the_option() -> None:
    with pytest.raises(ValueError) as stop:
        resolve_licensed_choices(setup_plan(), None, None, None)
    text = str(stop.value)
    assert "there is no terminal to ask on" in text and "never assumes an answer" in text
    assert "--licensed signalp6,deeploc2,phobius,targetp (or --licensed all), or --licensed none" in text
    for tool in PROMPT_TOOLS:
        assert tool in text


def test_the_stop_says_which_tool_has_a_copy_that_counts_as_chosen_for_runs(tmp_path: Path) -> None:
    licensed_tools.install_package("signalp6", make_signalp(tmp_path / "dl"), say=lambda _m: None)
    with pytest.raises(ValueError, match=r"signalp6 \(SignalP 6.0 \(fast\), DTU Health Tech, a copy is installed here, which counts as chosen for runs until you answer\)"):
        resolve_licensed_choices(plan_of("signalp6"), None, None, None)


def test_the_option_none_declines_every_planned_tool_and_all_chooses_them(tmp_path: Path) -> None:
    plan = setup_plan()
    declined = resolve_licensed_choices(plan, ["none"], None, None)
    assert declined.answers == {tool: (False, "--licensed none") for tool in PROMPT_TOOLS} and declined.failures == {}
    chosen = resolve_licensed_choices(plan, ["all"], None, None)
    assert all(use for use, _ in chosen.answers.values())
    assert set(chosen.failures) == set(PROMPT_TOOLS)  # chosen, no files, no terminal: they fail, each naming its command


def test_a_list_is_the_whole_answer_so_a_tool_it_leaves_out_is_declined(tmp_path: Path) -> None:
    package = make_phobius(tmp_path / "dl")
    choices = resolve_licensed_choices(setup_plan(), ["phobius"], {"phobius": str(package)}, None)
    assert choices.answers["phobius"][0] is True and choices.answers["signalp6"] == (False, "--licensed phobius")
    assert choices.answers["deeploc2"] == (False, "--licensed phobius")
    assert choices.sources == {"phobius": package.resolve()} and choices.failures == {}


@pytest.mark.parametrize(
    ("option", "packages", "plan_tools", "message"),
    [
        (["foo"], None, ["signalp6"], "--licensed names foo, which is not a licensed tool"),
        (["none", "phobius"], None, ["phobius"], "stand alone"),
        (["ask", "all"], None, ["phobius"], "stand alone"),
        (["signalp6"], None, ["phobius"], "--licensed names signalp6, which --tools does not select"),
        (["phobius"], {"signalp6": "x"}, ["phobius", "signalp6"], "--licensed-package signalp6 contradicts --licensed"),
        (None, {"antismash": "x"}, ["phobius"], "not a licensed tool"),
        (["ask"], None, ["phobius"], "--licensed ask needs a terminal"),
    ],
)
def test_options_that_contradict_or_name_nothing_are_refused(option, packages, plan_tools, message) -> None:
    with pytest.raises(ValueError, match=message):
        resolve_licensed_choices(setup_plan(plan_tools), option, packages, None)


def test_a_package_given_chooses_the_tool_and_so_does_the_variable_but_the_option_wins_over_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = make_phobius(tmp_path / "dl")
    given = resolve_licensed_choices(setup_plan(["phobius"]), None, {"phobius": str(package)}, None)
    assert given.answers == {"phobius": (True, "--licensed-package")} and given.sources == {"phobius": package.resolve()}
    monkeypatch.setenv("FUNSUITE_PHOBIUS_PACKAGE", str(package))
    by_variable = resolve_licensed_choices(setup_plan(["phobius"]), None, None, None)
    assert by_variable.answers == {"phobius": (True, "FUNSUITE_PHOBIUS_PACKAGE")} and by_variable.sources == {"phobius": package.resolve()}
    declined = resolve_licensed_choices(setup_plan(["phobius"]), ["none"], None, None)
    assert declined.answers == {"phobius": (False, "--licensed none")} and declined.sources == {} and declined.failures == {}


def test_a_package_that_is_not_usable_fails_the_tool_before_anything_is_installed(tmp_path: Path) -> None:
    broken = make_signalp(tmp_path / "dl", version="5.0")
    choices = resolve_licensed_choices(setup_plan(["signalp6"]), None, {"signalp6": str(broken)}, None)
    assert set(choices.failures) == {"signalp6"} and choices.sources == {}
    assert "the directory it was given is not usable" in choices.failures["signalp6"] and "FunSuite wraps SignalP 6.0" in choices.failures["signalp6"]


# --------------------------------------------------------------------------------------------------
# The record kept, changed, and an installation made before T668
# --------------------------------------------------------------------------------------------------


def test_a_recorded_choice_is_kept_by_a_later_run_with_no_option_and_no_terminal(tmp_path: Path) -> None:
    licensed_tools.install_package("signalp6", make_signalp(tmp_path / "dl"), say=lambda _m: None)
    first = resolve_licensed_choices(plan_of("signalp6", "phobius"), ["signalp6"], None, None)
    assert record_licensed_choices(first) == ["phobius", "signalp6"]
    again = resolve_licensed_choices(plan_of("signalp6", "phobius"), None, None, never_asked)  # nothing is asked
    assert again.answers == {} and again.failures == {} and again.sources == {}
    assert record_licensed_choices(again) == []
    # the same answer given again is not written again: the first decision's date and source stand
    same = resolve_licensed_choices(plan_of("signalp6", "phobius"), ["signalp6"], None, None)
    assert record_licensed_choices(same) == []
    assert licensed_tools.licensed_use("signalp6").decided_by == "--licensed signalp6"
    # a re-run can change it
    changed = resolve_licensed_choices(plan_of("signalp6", "phobius"), ["none"], None, None)
    assert record_licensed_choices(changed) == ["signalp6"]
    assert licensed_tools.licensed_use("signalp6").basis == BASIS_DECLINED
    # and `ask` asks again even where a choice is recorded
    ask = answers("none")
    asked_again = resolve_licensed_choices(plan_of("signalp6", "phobius"), ["ask"], None, ask)
    assert len(ask.asked) == 1 and asked_again.answers == {"signalp6": (False, "prompt"), "phobius": (False, "prompt")}


def test_an_installation_made_before_t668_is_asked_once_and_the_copy_needs_no_directory(tmp_path: Path, quiet: list[str]) -> None:
    licensed_tools.install_package("signalp6", make_signalp(tmp_path / "dl"), say=lambda _m: None)
    ask = answers("signalp6")
    choices = resolve_licensed_choices(plan_of("signalp6"), None, None, ask, quiet.append)
    assert choices.answers == {"signalp6": (True, "prompt")} and choices.sources == {} and choices.failures == {}
    assert len(ask.asked) == 1  # the choice only: the copy that is installed is the files
    assert any("[a copy is installed here]" in line for line in quiet)
    # a damaged copy is not "files": the tool fails, naming the problem
    (licensed_tools.package_root("signalp6") / "signalp-6-package" / "models" / "distilled_model_signalp6.pt").write_bytes(b"x")
    damaged = resolve_licensed_choices(plan_of("signalp6"), ["signalp6"], None, None)
    assert "the copy installed in" in damaged.failures["signalp6"] and "is 1 bytes" in damaged.failures["signalp6"]


# --------------------------------------------------------------------------------------------------
# funsuite setup
# --------------------------------------------------------------------------------------------------


@pytest.fixture
def mocked_phases(monkeypatch: pytest.MonkeyPatch):
    """The four phases of setup recorded; the licensed tools' own bootstrap is real (an install copies the synthetic package) and the health
    check is the real one, so a tool chosen and installed verifies."""
    calls: list[tuple] = []
    monkeypatch.delenv("FUNSUITE_DEEPLOC2_ENV", raising=False)

    def bootstrap(tool, reporter=None, force=False, package=None):
        calls.append(("install", tool, package))
        if tool in ("signalp6", "phobius"):
            licensed_tools.install_or_verify(tool, package, say=lambda _m: None)
        return True

    with (
        patch("funsuite_bgc_np.setup_tools.ensure_tool_env", side_effect=lambda spec, r=None: calls.append(("env", spec.key)) or Path(f"/envs/{spec.name}")),
        patch("funsuite_bgc_np.setup_tools.find_env_prefix", return_value=None),
        patch("funsuite_bgc_np.setup_tools._store_helper_variables", MagicMock()),
        patch("funsuite_bgc_np.setup_tools.bootstrap_tool", side_effect=bootstrap),
        patch("funsuite_bgc_np.setup_tools.prebuild_snakemake_env", side_effect=lambda f, r=None: calls.append(("rule_env", f))),
        patch(
            "funsuite_bgc_np.setup_tools.check_tool_health",
            side_effect=lambda tool, **_kw: real_health(tool) if tool in PROMPT_TOOLS else {"name": tool, "ready": True, "errors": []},
        ),
    ):
        yield calls


def test_setup_asks_before_it_does_anything_records_the_answer_and_installs_what_was_chosen(
    tmp_path: Path, mocked_phases, capsys
) -> None:
    package = make_phobius(tmp_path / "dl")
    order: list[str] = []

    def ask(question: str) -> str:
        order.append(f"asked, phases so far: {len(mocked_phases)}")
        return "phobius" if "Which of these" in question else str(package)

    report = setup_all_tools(tools=["phobius", "signalp6"], ask=ask)
    assert order == ["asked, phases so far: 0", "asked, phases so far: 0"]  # both questions come before the first phase
    assert report.ok and report.outcomes["phobius"].state == "ready" and report.outcomes["signalp6"].state == OPTIONAL
    assert ("install", "phobius", package.resolve()) in mocked_phases and not any(c[1] == "signalp6" for c in mocked_phases if c[0] == "install")
    assert licensed_tools.licensed_use("phobius").decided_by == "prompt" and licensed_tools.licensed_use("signalp6").basis == BASIS_DECLINED
    out = capsys.readouterr().out
    assert "Recorded: phobius: used (prompt)" in out and "Recorded: signalp6: not chosen at setup (prompt)" in out
    assert "Licensed tools (your choice" in out and "phobius (Phobius 1.01): used (chosen at setup" in out
    assert "Not chosen at setup, skipped: signalp6" in out and "not installed" not in out.lower().replace("not installed by", "")


def test_a_later_plain_run_keeps_the_choice_and_asks_nothing(tmp_path: Path, mocked_phases, capsys) -> None:
    package = make_phobius(tmp_path / "dl")
    assert setup_all_tools(tools=["phobius"], licensed=["phobius"], licensed_packages={"phobius": str(package)}).ok
    mocked_phases.clear()
    report = setup_all_tools(tools=["phobius"], ask=never_asked)
    assert report.ok and report.outcomes["phobius"].state == "ready"
    assert ("install", "phobius", None) in mocked_phases  # the installed copy is verified again
    # and a re-run changes it
    report = setup_all_tools(tools=["phobius"], licensed=["none"])
    assert report.ok and report.outcomes["phobius"].state == OPTIONAL
    assert "Recorded: phobius: not chosen at setup (--licensed none)" in capsys.readouterr().out


def test_a_tool_chosen_without_files_fails_setup_before_anything_is_installed_or_recorded(mocked_phases, capsys) -> None:
    report = setup_all_tools(tools=["signalp6", "deeploc2", "antismash"], licensed=["signalp6"])
    assert not report.ok and set(report.outcomes) == {"signalp6"}
    assert report.outcomes["signalp6"].state == "installation failed"
    assert "you chose SignalP 6.0 (fast), which needs your own licensed copy, and none is installed in " in report.outcomes["signalp6"].errors[0]
    assert mocked_phases == []  # no environment, no install, no verification: nothing was begun
    assert licensed_tools.read_choice("signalp6") is None and licensed_tools.read_choice("deeploc2") is None  # nothing recorded
    out = capsys.readouterr().out
    assert "installation stopped before it began (nothing was installed, nothing was recorded)" in out
    assert "funsuite setup --tools signalp6 --licensed-package signalp6=<the directory you extracted" in out


def test_a_stop_for_a_tool_chosen_without_files_records_no_opt_out_either(
    tmp_path: Path, mocked_phases, monkeypatch: pytest.MonkeyPatch
) -> None:
    from funsuite_bgc_np.gene_prediction.annevo import annevo_opted_out

    monkeypatch.setenv("FUNSUITE_ANNEVO_DIR", str(tmp_path / "annevo"))
    report = setup_all_tools(licensed=["signalp6"], skip=["annevo"])
    assert not report.ok and set(report.outcomes) == {"signalp6"} and mocked_phases == []
    assert not annevo_opted_out() and not (tmp_path / "annevo").exists()  # "nothing was recorded" is true of every record
    with pytest.raises(ValueError, match="--skip names foo, which cannot be opted out of"):
        setup_all_tools(licensed=["none"], skip=["foo"], ask=never_asked)  # a bad option is refused before anything is asked


def test_without_a_terminal_setup_stops_and_names_the_option_and_installs_nothing(mocked_phases) -> None:
    with pytest.raises(ValueError, match="--licensed signalp6,deeploc2,phobius"):
        setup_all_tools(tools=["signalp6"])
    assert mocked_phases == [] and licensed_tools.read_choice("signalp6") is None


def test_a_plan_with_no_licensed_tool_asks_nothing(mocked_phases) -> None:
    assert setup_all_tools(tools=["npclassifier"], ask=never_asked).ok
    with pytest.raises(ValueError, match="which --tools does not select"):
        setup_all_tools(tools=["npclassifier"], licensed=["phobius"])


def test_check_only_prints_the_recorded_choice_asks_nothing_and_records_nothing(tmp_path: Path, mocked_phases, capsys) -> None:
    licensed_tools.install_package("signalp6", make_signalp(tmp_path / "dl"), say=lambda _m: None)  # installed before T668: no record
    licensed_tools.record_choice("phobius", False, decided_by="--licensed none")
    with patch("funsuite_bgc_np.setup_tools.verify_tool", side_effect=lambda step, problems=None: check_tool_health(step.tool)):
        report = setup_all_tools(check_only=True, tools=["signalp6", "phobius", "deeploc2"], ask=never_asked)
    out = capsys.readouterr().out
    assert report.ok
    assert "signalp6 (SignalP 6.0 (fast)): used (no choice recorded: the installed copy counts as chosen until 'funsuite setup' asks)" in out
    assert "phobius (Phobius 1.01): not chosen at setup (20" in out and "not used" in out
    assert "deeploc2 (DeepLoc 2.1): not chosen at setup: no choice recorded, not used" in out
    assert licensed_tools.read_choice("signalp6") is None and licensed_tools.read_choice("deeploc2") is None
    with pytest.raises(ValueError, match="--licensed records a choice: it cannot be combined with --check-only"):
        setup_all_tools(check_only=True, tools=["signalp6"], licensed=["none"])


def test_declining_a_tool_that_is_installed_leaves_the_files_and_stops_using_them(tmp_path: Path, mocked_phases) -> None:
    licensed_tools.install_package("phobius", make_phobius(tmp_path / "dl"), say=lambda _m: None)
    assert licensed_tools.is_requested("phobius") and interproscan.licensed_member_settings().keys() == {"Phobius"}
    assert setup_all_tools(tools=["phobius"], licensed=["none"]).ok
    assert licensed_tools.is_installed("phobius") and not licensed_tools.is_requested("phobius")
    assert interproscan.licensed_member_settings() == {}  # InterProScan's licensed.conf no longer names it
    assert "Phobius" not in interproscan.expected_applications()


# --------------------------------------------------------------------------------------------------
# The command line
# --------------------------------------------------------------------------------------------------


def test_the_cli_exits_1_for_a_tool_chosen_without_files_and_2_when_nobody_can_be_asked(tmp_path: Path, capsys) -> None:
    def log(name: str) -> list[str]:
        return ["--log-dir", str(tmp_path / name)]  # one run directory is named by the second and the process: one log directory each

    assert cli.main(["setup", "--tools", "phobius", "--licensed", "phobius", *log("one")]) == 1
    assert "you chose Phobius 1.01" in capsys.readouterr().out
    with pytest.raises(SystemExit) as stop:
        cli.main(["setup", "--tools", "phobius", *log("two")])
    assert stop.value.code == 2
    assert "--licensed signalp6,deeploc2,phobius" in capsys.readouterr().err
    with pytest.raises(SystemExit) as stop:
        cli.main(["setup", "--check-only", "--licensed", "none", *log("three")])
    assert stop.value.code == 2 and "cannot be combined with --check-only" in capsys.readouterr().err


def test_the_cli_documents_the_option_and_that_a_package_chooses_the_tool(capsys) -> None:
    with pytest.raises(SystemExit) as stop:
        cli.main(["setup", "--help"])
    assert stop.value.code == 0
    text = " ".join(capsys.readouterr().out.split())
    assert "Which licensed tools to use" in text and "signalp6, deeploc2, phobius" in text and "'none'" in text
    assert "Naming a copy chooses the tool" in text and "setup stops and names this option" in text
    assert "not installed (licensed" not in text


# --------------------------------------------------------------------------------------------------
# What a run does with the choice
# --------------------------------------------------------------------------------------------------


def test_a_tool_chosen_is_verified_by_the_pre_flight_and_a_missing_copy_stops_it_naming_setup() -> None:
    from funsuite_bgc_np.pipeline_steps import BGC_ANNOTATE

    default = required_tools_for_step(BGC_ANNOTATE)
    assert not {"signalp6", "phobius", "deeploc2", "targetp"} & set(default)
    assert unrequested_licensed_tools(None) == ["signalp6", "phobius", "deeploc2", "targetp"]
    licensed_tools.record_choice("phobius", True, decided_by="prompt")
    chosen = required_tools_for_step(BGC_ANNOTATE)
    assert "phobius" in chosen and not {"signalp6", "deeploc2", "targetp"} & set(chosen)
    assert unrequested_licensed_tools(None) == ["signalp6", "deeploc2", "targetp"]
    with pytest.raises(RuntimeError) as stop:
        ensure_tool_ready("phobius", auto_download=False)
    assert "funsuite setup" in str(stop.value) and "chosen at setup but is not installed" in str(stop.value)
    assert annotator_tools(None).count("phobius") == 1


def test_a_chosen_member_whose_copy_is_not_ready_stops_interproscan_and_one_not_chosen_is_only_noted(tmp_path: Path) -> None:
    licensed_tools.record_choice("phobius", True, decided_by="prompt")
    assert interproscan.licensed_member_settings() == {}
    (problem,) = interproscan.licensed_member_problems({})
    assert problem.startswith("Phobius was chosen at setup but its copy is not ready: Phobius 1.01 was chosen at setup but is not installed")
    assert "funsuite setup --tools phobius,interproscan" in problem
    assert interproscan.licensed_member_problems({}, names=["Pfam"]) == []
    notes = interproscan.licensed_member_notes({})
    assert set(notes) == {"SignalP-Euk"} and notes["SignalP-Euk"].startswith("SignalP-Euk: not chosen at setup")  # a chosen member is no note
    assert interproscan.members_not_run(["Pfam"], licensed={})["Phobius"] == "licensed copy chosen at setup but not ready"
    # installed and chosen: ready, no problem
    licensed_tools.install_package("phobius", make_phobius(tmp_path / "dl"), say=lambda _m: None)
    assert set(interproscan.licensed_member_settings()) == {"Phobius"} and interproscan.licensed_member_problems() == []
    # not chosen although installed: not run, and said so
    licensed_tools.record_choice("phobius", False, decided_by="--licensed none")
    assert interproscan.licensed_member_settings() == {}
    assert interproscan.licensed_member_notes({})["Phobius"].startswith("Phobius: not chosen at setup: Phobius 1.01 was left out when you ran")


def test_a_run_records_not_requested_never_not_installed_for_a_tool_not_chosen() -> None:
    from funsuite_bgc_np.bgc_annotate import localization

    setup = localization.deeploc_setup()
    assert setup.installed is False and setup.note is not None and setup.note.startswith(NOT_CHOSEN)
    run = localization.Localization._deeploc_run(setup)
    assert run.not_run_reason is not None and run.not_run_reason.startswith(NOT_CHOSEN) and "not installed" not in run.not_run_reason
    licensed_tools.record_choice("deeploc2", True, decided_by="prompt")  # chosen, no copy: a failure the pre-flight reports, not a quiet skip
    with pytest.raises(RuntimeError, match="DeepLoc 2.1 was chosen at setup but is not ready"):
        localization.deeploc_setup()


# --------------------------------------------------------------------------------------------------
# GET /api/health
# --------------------------------------------------------------------------------------------------


def test_the_installation_summary_says_which_tools_the_installation_uses(tmp_path: Path) -> None:
    rows = {row["tool"]: row for row in licensed_tools.installation_summary()}
    assert list(rows) == ["signalp6", "deeploc2", "phobius", "targetp"]
    assert all(row["used"] is False and row["choice"] == BASIS_UNDECIDED and row["installed"] is False for row in rows.values())
    licensed_tools.record_choice("phobius", True, decided_by="prompt")
    licensed_tools.install_package("signalp6", make_signalp(tmp_path / "dl"), say=lambda _m: None)  # installed before T668
    rows = {row["tool"]: row for row in licensed_tools.installation_summary()}
    assert rows["phobius"]["used"] is True and rows["phobius"]["choice"] == BASIS_CHOSEN and rows["phobius"]["decided_at"]
    assert rows["phobius"]["licensor"] == "Stockholm University (Stockholm Bioinformatics Centre)" and rows["phobius"]["label"] == "Phobius 1.01"
    assert rows["signalp6"]["used"] is True and rows["signalp6"]["choice"] == BASIS_INSTALLED and rows["signalp6"]["installed"] is True
    assert rows["deeploc2"]["used"] is False
    assert json.dumps(rows)  # the payload is JSON, and holds no path
    assert not any(str(tmp_path) in json.dumps(row) for row in rows.values())
