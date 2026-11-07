import io
import logging
import os
import signal
import subprocess
import sys
import textwrap
import time
from pathlib import Path
from unittest import mock

import pytest

from funsuite_bgc_np.defaults import INSTALL_TIMEOUT_S, PROBE_TIMEOUT_S, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.reporting import (
    CommandStopped,
    PipelineReporter,
    ProcessStop,
    TimeLimit,
    ToolTimeoutError,
    configure_step_logger,
    process_group_options,
    run_installation,
    run_process,
)

REPO = Path(__file__).resolve().parents[1]


def test_reporter_captures_tool_output_in_a_structured_log(tmp_path: Path) -> None:
    reporter = PipelineReporter(tmp_path)
    log = reporter.start_tool("bgc_mining", 1, 2, "example")

    reporter.run_command(
        [sys.executable, "-c", "print('tool output')"], log_file=log, limit=TimeLimit.start("funbgcex")
    )
    reporter.complete_tool("bgc_mining", 1, 2, "example")
    reporter.close()

    assert "tool output" in log.read_text()
    assert "Exit code: 0" in log.read_text()
    assert reporter.initialization_log.is_file()


def test_a_tool_name_too_long_for_a_file_name_is_cut(tmp_path: Path) -> None:
    """BGC Annotate's label lists every annotator it runs: 18 names made the log file's name 258 characters, past the 255 bytes a file system allows (T692; the cut is T680's, `LOG_NAME_MAX_CHARS`)."""
    names = ["antismash_harvest", "interproscan_ingest", "context_ingest", "reference_homology", "eggnog_mapper", "kofamscan", "dbcan", "merops", "tcdb", "localization",
             "transcription_factors", "catalytic_integrity", "p450", "ec_predictor_hitec", "contp", "self_resistance", "curated_match", "another_annotator_of_the_future"]  # fmt: skip
    reporter = PipelineReporter(tmp_path)
    log = reporter.start_tool("bgc_annotate", 1, 1, f"Annotation runner ({', '.join(names)})")
    assert len(log.name.encode("utf-8")) <= 255 and log.is_file() and log.name.startswith("tool_01_annotation_runner_antismash_harvest_")
    assert log.name.endswith(".log") and not log.name.endswith("_.log")  # the cut leaves no dangling underscore; the tool number keeps two cut names apart
    assert reporter.start_tool("bgc_annotate", 3, 1, f"Annotation runner ({', '.join(names)})") .name.replace("tool_03", "tool_01") == log.name  # the same name is cut the same way
    short = reporter.start_tool("bgc_annotate", 4, 1, "Annotation runner (context_ingest)")
    assert short.name == "tool_04_annotation_runner_context_ingest.log"  # a name that fits is as it always was


def test_reporter_progress_and_initialization_separation(
    tmp_path: Path, capsys
) -> None:
    reporter = PipelineReporter(tmp_path)
    reporter.initialization("Verifying binaries...")
    reporter.complete_initialization()

    log1 = reporter.start_tool("bgc_mining", 1, 2, "antiSMASH (sample_01)")
    reporter.progress("Scanned 1 contig(s)", log_file=log1)
    reporter.progress("Identified 3 BGC region(s)", log_file=log1)
    reporter.complete_tool("bgc_mining", 1, 2, "antiSMASH (sample_01)", details="results/antismash/sample_01")

    log2 = reporter.start_tool("bgc_mining", 2, 2, "CASSIS (sample_01)")
    reporter.progress("SMIPS: detected 2 anchor gene(s)", log_file=log2)
    reporter.progress("CASSIS: delimited 2 BGC cluster(s)", log_file=log2)
    reporter.complete_tool("bgc_mining", 2, 2, "CASSIS (sample_01)", details="results/cassis/sample_01")

    reporter.complete_step("bgc_mining")
    reporter.close()

    init_text = reporter.initialization_log.read_text()
    assert "Verifying binaries..." in init_text
    assert "All pre-flight checks passed" in init_text
    # Initialization log must NOT contain runtime analysis from tools
    assert "Scanned 1 contig(s)" not in init_text
    assert "Identified 3 BGC region(s)" not in init_text
    assert "SMIPS: detected 2 anchor gene(s)" not in init_text
    assert "CASSIS: delimited 2 BGC cluster(s)" not in init_text

    # Tool logs must contain their own respective progress messages
    log1_text = log1.read_text()
    assert "Scanned 1 contig(s)" in log1_text
    assert "Identified 3 BGC region(s)" in log1_text
    assert "SMIPS: detected 2 anchor gene(s)" not in log1_text

    log2_text = log2.read_text()
    assert "SMIPS: detected 2 anchor gene(s)" in log2_text
    assert "CASSIS: delimited 2 BGC cluster(s)" in log2_text
    assert "Identified 3 BGC region(s)" not in log2_text

    # Captured stdout must show formatted progress bullets
    captured = capsys.readouterr().out
    assert "• Scanned 1 contig(s)" in captured
    assert "• SMIPS: detected 2 anchor gene(s)" in captured
    assert "✓ Tool 1/2: antiSMASH (sample_01) -> results/antismash/sample_01" in captured
    assert "✓ Tool 2/2: CASSIS (sample_01) -> results/cassis/sample_01" in captured


def test_setup_messages_carry_the_stage_they_belong_to(tmp_path: Path, capsys) -> None:
    PipelineReporter(tmp_path / "a").initialization("Verifying binaries")
    PipelineReporter(tmp_path / "b", stage="Installation").initialization("Downloading databases")
    out = capsys.readouterr().out
    assert "○ Initialization" in out and "→ Initialization: Verifying binaries" in out
    assert "○ Installation" in out and "→ Installation: Downloading databases" in out


def test_close_says_when_the_run_finished_with_errors(tmp_path: Path, capsys) -> None:
    reporter = PipelineReporter(tmp_path)
    reporter.close(ok=False)
    assert "✗ Run finished with errors" in capsys.readouterr().out
    assert "finished with errors" in reporter.initialization_log.read_text()


def test_a_failed_command_carries_the_end_of_its_output(tmp_path: Path) -> None:
    reporter = PipelineReporter(tmp_path)
    script = "import sys\nfor i in range(30): print(f'line {i}')\nsys.exit(2)"
    with pytest.raises(subprocess.CalledProcessError) as excinfo:
        reporter.run_command(
            [sys.executable, "-c", script],
            log_file=reporter.initialization_log,
            limit=TimeLimit.start("funbgcex"),
        )
    assert excinfo.value.returncode == 2
    assert excinfo.value.output.splitlines() == [f"line {i}" for i in range(18, 30)]
    assert "line 0" in reporter.initialization_log.read_text()


# ---------------------------------------------------------------------------------------------
# A closed standard input (T117)
# ---------------------------------------------------------------------------------------------

#: A tool that asks a question on the terminal, as FunBGCeX 1.0.1 does in ``-m pfam`` for a name
#: it does not know (``input("Do you want to check the available protein family names? y/n: ")``).
_ASKS_ON_THE_TERMINAL = "input('Do you want to check the available protein family names? y/n: ')"

#: Runs ``run_process`` / ``run_command`` of the package from a process whose own standard input
#: is a pipe the test keeps open and silent: a child that inherited it would wait for ever.
_STDIN_RUNNER = textwrap.dedent(
    """
    import subprocess, sys, tempfile
    from pathlib import Path
    from funsuite_bgc_np.reporting import PipelineReporter, TimeLimit, run_process

    via, program, stdin_mode = sys.argv[1:4]
    child = [sys.executable, "-c", program]
    limit = TimeLimit.fixed("the child", 20, "nothing")
    extra = {} if stdin_mode == "default" else {"stdin": None}
    if via == "run_process":
        done = run_process(child, limit=limit, capture_output=True, text=True, **extra)
        print(done.returncode, repr(done.stdout), done.stderr.strip().splitlines()[-1:] or "")
    else:
        reporter = PipelineReporter(tempfile.mkdtemp())
        try:
            reporter.run_command(child, log_file=reporter.initialization_log, limit=limit, **extra)
            print(0)
        except subprocess.CalledProcessError as exc:
            print(exc.returncode, exc.output.strip().splitlines()[-1:])
    """
)


def _run_with_an_open_silent_stdin(via: str, program: str, stdin_mode: str, *, feed: bytes = b"") -> tuple[str, float]:
    """The runner's last output line and the seconds it took, with a stdin pipe that never reaches
    EOF (``feed`` is written to it first). A child that inherited it waits until the runner's own
    20 s limit kills it, which fails the assertions on the answer and on the time."""
    env = {**os.environ, "PYTHONPATH": str(REPO / "src")}
    started = time.monotonic()
    proc = subprocess.Popen(
        [sys.executable, "-c", _STDIN_RUNNER, via, program, stdin_mode],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=env,
        text=False,
    )
    assert proc.stdin is not None and proc.stdout is not None
    try:
        if feed:
            proc.stdin.write(feed)
            proc.stdin.flush()
        output = proc.stdout.read().decode()  # to EOF: the runner ends by itself, at the latest at its limit
        proc.wait(timeout=30)
    finally:
        proc.stdin.close()
        if proc.poll() is None:
            proc.kill()
        proc.stdout.close()
    return output.strip().splitlines()[-1], time.monotonic() - started  # the last line: the reporter prints a banner


@pytest.mark.parametrize("via", ["run_process", "run_command"])
def test_a_child_that_reads_the_terminal_gets_end_of_file_at_once(via: str) -> None:
    """No wrapped tool is meant to read the terminal: its question would be captured into a log
    nobody watches (FunBGCeX's pfam prompt), so the child's input is /dev/null and it fails at once
    instead of waiting for an answer, although the caller's own input is open and silent."""
    output, seconds = _run_with_an_open_silent_stdin(via, _ASKS_ON_THE_TERMINAL, "default")
    assert output.startswith("1 ") and "EOFError" in output, output
    assert seconds < 15


@pytest.mark.parametrize("via", ["run_process", "run_command"])
def test_stdin_none_hands_the_callers_input_to_the_child(via: str) -> None:
    """The opt-out: ``stdin=None`` inherits the caller's input (no FunSuite tool needs it)."""
    program = "import sys; sys.exit(0 if sys.stdin.readline() == 'from the caller\\n' else 3)"
    output, _seconds = _run_with_an_open_silent_stdin(via, program, "inherit", feed=b"from the caller\n")
    assert output.startswith("0"), output


def test_stdin_can_be_another_file(tmp_path: Path) -> None:
    answer = tmp_path / "answer.txt"
    answer.write_text("n\n", encoding="utf-8")
    with answer.open(encoding="utf-8") as handle:
        done = run_process(
            [sys.executable, "-c", "print(repr(input()))"],
            limit=TimeLimit.fixed("the child", 20, "nothing"),
            capture_output=True,
            text=True,
            stdin=handle,
        )
    assert done.stdout.strip() == "'n'"


def test_a_probe_limit_is_fixed_and_says_so() -> None:
    limit = TimeLimit.probe("the probe run with python")
    assert limit.minutes == PROBE_TIMEOUT_S / 60
    assert "nothing: probes have a fixed limit" in limit.setting
    assert TimeLimit.probe("the health check", 600).minutes == 10


# ---------------------------------------------------------------------------------------------
# Time limits (T88)
# ---------------------------------------------------------------------------------------------


def _worker_tool(pid_file: Path) -> list[str]:
    """A tool that starts a worker (a grandchild of the caller), records its pid and waits."""
    return ["/bin/sh", "-c", f"sleep 300 & echo $! > {pid_file}; echo started; wait"]


def _gone(pid: int, within_s: float = 5.0) -> bool:
    deadline = time.monotonic() + within_s
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    return False


def _worker_pid(pid_file: Path) -> int:
    deadline = time.monotonic() + 5
    while not (pid_file.is_file() and pid_file.read_text().strip()):
        assert time.monotonic() < deadline, "the worker never started"
        time.sleep(0.05)
    return int(pid_file.read_text())


def test_time_limit_defaults_to_the_table_and_rejects_non_positive_values() -> None:
    limit = TimeLimit.start("antismash", tool="antiSMASH (s1)")
    assert limit.minutes == TOOL_TIMEOUTS_MIN["antismash"]
    assert limit.setting == "--timeout-min, or timeouts.antismash in config/config.yaml"
    assert 0 < limit.remaining_s() <= TOOL_TIMEOUTS_MIN["antismash"] * 60
    assert TimeLimit.start("antismash", 2.5).minutes == 2.5
    for bad in (0, -1):
        with pytest.raises(ValueError, match="timeouts.antismash"):
            TimeLimit.start("antismash", bad)
    with pytest.raises(KeyError):
        TimeLimit.start("not-a-tool")


def test_run_command_past_its_limit_kills_the_whole_process_group(tmp_path: Path) -> None:
    """The tool and the worker it started are both gone, the error names the tool, the limit
    and the setting that raises it, and the log says the run was stopped."""
    reporter = PipelineReporter(tmp_path / "logs")
    log = reporter.start_tool("bgc_mining", 1, 1, "toy")
    pid_file = tmp_path / "worker.pid"
    started = time.monotonic()
    with pytest.raises(ToolTimeoutError) as excinfo:
        reporter.run_command(
            _worker_tool(pid_file), log_file=log, limit=TimeLimit.start("funbgcex", 0.02, tool="FunBGCeX (s1)")
        )
    assert time.monotonic() - started < 15
    message = str(excinfo.value)
    assert "FunBGCeX (s1) did not finish within its time limit of 1.2 s" in message
    assert "process group was killed" in message
    assert "--timeout-min, or timeouts.funbgcex in config/config.yaml" in message
    assert _gone(_worker_pid(pid_file))
    text = log.read_text()
    assert "started" in text and "Stopped: time limit of 1.2 s reached" in text


def test_a_thrown_process_stop_kills_the_whole_process_group_and_says_why(tmp_path: Path) -> None:
    """T266: a web job runs BGC Annotate and Chemical Structure at the same time, and a failure in either stops the other's
    process. `stop()` from another thread terminates the command's group (the tool and the worker it started); the
    command raises CommandStopped with the reason, and its log says it was stopped and why."""
    import threading

    reporter = PipelineReporter(tmp_path / "logs")
    log = reporter.start_tool("chemical_structure", 1, 1, "toy")
    pid_file = tmp_path / "worker.pid"
    stop = ProcessStop()
    thrower = threading.Thread(target=lambda: (_worker_pid(pid_file), stop.stop("BGC Annotate failed")))
    thrower.start()
    started = time.monotonic()
    with pytest.raises(CommandStopped) as excinfo:
        reporter.run_command(_worker_tool(pid_file), log_file=log, limit=TimeLimit.start("chemical_structure"), stop=stop)
    thrower.join()
    assert time.monotonic() - started < 15
    assert excinfo.value.reason == "BGC Annotate failed" and stop.reason == "BGC Annotate failed"
    assert str(excinfo.value).startswith("stopped because BGC Annotate failed; its process group was terminated")
    assert _gone(_worker_pid(pid_file))
    text = log.read_text()
    assert "started" in text and "Stopped: BGC Annotate failed" in text
    # Only the first call stops and keeps its reason.
    assert stop.stop("another reason") is False and stop.reason == "BGC Annotate failed"


def test_a_command_started_under_a_thrown_stop_is_stopped_at_once(tmp_path: Path) -> None:
    reporter = PipelineReporter(tmp_path / "logs")
    log = reporter.start_tool("bgc_annotate", 1, 1, "toy")
    stop = ProcessStop()
    assert stop.reason is None and stop.stop("the other branch failed") is True
    started = time.monotonic()
    with pytest.raises(CommandStopped, match="the other branch failed"):
        reporter.run_command(["/bin/sleep", "30"], log_file=log, limit=TimeLimit.start("bgc_annotate"), stop=stop)
    assert time.monotonic() - started < 15


def test_a_command_under_a_stop_that_is_never_thrown_runs_as_before(tmp_path: Path) -> None:
    """The switch changes nothing while it is not thrown: the output, the exit code and a failure are the command's."""
    reporter = PipelineReporter(tmp_path / "logs")
    log = reporter.start_tool("bgc_annotate", 1, 1, "toy")
    stop = ProcessStop()
    reporter.run_command([sys.executable, "-c", "print('ok')"], log_file=log, limit=TimeLimit.start("bgc_annotate"), stop=stop)
    assert "ok" in log.read_text() and "Exit code: 0" in log.read_text()
    with pytest.raises(subprocess.CalledProcessError):
        reporter.run_command(
            [sys.executable, "-c", "raise SystemExit(3)"], log_file=log, limit=TimeLimit.start("bgc_annotate"), stop=stop
        )
    assert stop.reason is None


def test_run_process_past_its_limit_kills_the_whole_process_group(tmp_path: Path) -> None:
    pid_file = tmp_path / "worker.pid"
    limit = TimeLimit.fixed("toy tool", 1.0, "the toy setting")
    with pytest.raises(ToolTimeoutError, match="toy tool did not finish within its time limit of 1 s") as excinfo:
        run_process(_worker_tool(pid_file), limit=limit, capture_output=True, text=True)
    assert "raise the toy setting" in str(excinfo.value)
    assert excinfo.value.command[:2] == ["/bin/sh", "-c"]
    assert _gone(_worker_pid(pid_file))


#: What antiSMASH 8.0.4's `parallel_execute` (`antismash/common/subprocessing/base.py`) does before its CASSIS starts
#: MEME and FIMO: make itself the leader of a process group. A session leader may not (EPERM).
_SETPGID = "import os; os.setpgid(0, 0); print(os.getpgid(0) == os.getpid(), os.getsid(0) == os.getpid())"


def test_new_session_false_lets_the_command_lead_its_own_group_inside_this_session(tmp_path: Path) -> None:
    """T258: a command started with new_session=False is the leader of its own process group but not of a session, so
    it may call os.setpgid(0, 0) as antiSMASH's CASSIS does; the default (a session of its own) may not."""
    limit = TimeLimit.start("antismash")
    led = run_process([sys.executable, "-c", _SETPGID], limit=limit, capture_output=True, text=True, new_session=False)
    assert (led.returncode, led.stdout) == (0, "True False\n")
    refused = run_process([sys.executable, "-c", _SETPGID], limit=limit, capture_output=True, text=True)
    assert refused.returncode == 1 and "PermissionError" in refused.stderr
    reporter = PipelineReporter(tmp_path / "logs")
    log = reporter.start_tool("bgc_mining", 1, 1, "toy")
    reporter.run_command([sys.executable, "-c", _SETPGID], log_file=log, limit=limit, new_session=False)
    assert "True False" in log.read_text()
    assert process_group_options() == {"start_new_session": True}
    assert process_group_options(False) == ({"process_group": 0} if sys.version_info >= (3, 11) else {"preexec_fn": os.setpgrp})


@pytest.mark.parametrize("via", ["run_process", "run_command"])
def test_a_command_in_its_own_group_is_killed_whole_past_its_limit(tmp_path: Path, via: str) -> None:
    pid_file = tmp_path / "worker.pid"
    limit = TimeLimit.fixed("toy tool", 1.0, "the toy setting")
    with pytest.raises(ToolTimeoutError, match="toy tool did not finish within its time limit of 1 s"):
        if via == "run_process":
            run_process(_worker_tool(pid_file), limit=limit, capture_output=True, text=True, new_session=False)
        else:
            reporter = PipelineReporter(tmp_path / "logs")
            log = reporter.start_tool("bgc_mining", 1, 1, "toy")
            reporter.run_command(_worker_tool(pid_file), log_file=log, limit=limit, new_session=False)
    assert _gone(_worker_pid(pid_file))


def test_run_process_behaves_as_subprocess_run_within_its_limit(tmp_path: Path) -> None:
    limit = TimeLimit.start("fbgm")
    done = run_process([sys.executable, "-c", "print('ok')"], limit=limit, capture_output=True, text=True)
    assert (done.returncode, done.stdout) == (0, "ok\n")
    with pytest.raises(subprocess.CalledProcessError):
        run_process([sys.executable, "-c", "raise SystemExit(3)"], limit=limit, check=True)
    out = tmp_path / "out.log"
    with out.open("w") as handle:
        run_process([sys.executable, "-c", "print('to file')"], limit=limit, stdout=handle)
    assert out.read_text() == "to file\n"
    # A budget already spent stops the next command at once.
    with pytest.raises(ToolTimeoutError):
        run_process(["/bin/sleep", "5"], limit=TimeLimit.fixed("spent", 0.0, "x"))


def test_an_error_while_waiting_stops_the_process_group(tmp_path: Path) -> None:
    """Anything raised while the command runs (Ctrl-C, SIGTERM, a failing reader) stops it."""
    reporter = PipelineReporter(tmp_path / "logs")
    pid_file = tmp_path / "worker.pid"

    def boom(_line: str) -> None:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        reporter.run_command(
            _worker_tool(pid_file),
            log_file=reporter.initialization_log,
            limit=TimeLimit.start("funbgcex"),
            on_line=boom,
        )
    assert _gone(_worker_pid(pid_file))


def test_sigterm_to_the_funsuite_process_stops_the_tool_it_runs(tmp_path: Path) -> None:
    """A rule's adapter stops `funsuite <tool>` with SIGTERM: the tool it runs in its own
    process group is stopped too instead of being orphaned. The runner holds stop_commands_on_sigterm as
    `funsuite <tool>` does (cli.main holds it for the whole command, T529): without it the handler is installed by
    guard_process only after Popen, so a SIGTERM sent as soon as the tool wrote its pid killed the runner with
    the default action under load (-15, the tool orphaned)."""
    pid_file = tmp_path / "worker.pid"
    script = tmp_path / "runner.py"
    script.write_text(
        textwrap.dedent(
            f"""
            from funsuite_bgc_np.reporting import TimeLimit, run_process, stop_commands_on_sigterm
            with stop_commands_on_sigterm():
                run_process({_worker_tool(pid_file)!r}, limit=TimeLimit.start("funbgcex"))
            """
        )
    )
    env = {**os.environ, "PYTHONPATH": str(REPO / "src")}
    proc = subprocess.Popen([sys.executable, str(script)], env=env)
    worker = _worker_pid(pid_file)
    proc.send_signal(signal.SIGTERM)
    assert proc.wait(timeout=30) == 128 + signal.SIGTERM
    assert _gone(worker)


def test_sigterm_to_a_funsuite_process_stops_the_tools_its_threads_run(tmp_path: Path) -> None:
    """T305: `funsuite bgc-annotate` runs its annotators' tools in a thread pool, so a SIGTERM that only stopped a command
    of the main thread left them running, each in a session of its own (a web job's cancel, a time limit). Under
    stop_commands_on_sigterm (cli.main holds it) the SIGTERM terminates the group of every command still running, from
    any thread, and of one started after it (the queued third), then the process exits with 143."""
    pids = [tmp_path / f"worker{n}.pid" for n in (1, 2, 3)]
    script = tmp_path / "runner.py"
    script.write_text(
        textwrap.dedent(
            f"""
            from concurrent.futures import ThreadPoolExecutor
            from funsuite_bgc_np.reporting import TimeLimit, run_process, stop_commands_on_sigterm

            def tool(command):
                run_process(command, limit=TimeLimit.start("bgc_annotate"))

            with stop_commands_on_sigterm():
                with ThreadPoolExecutor(max_workers=2) as pool:
                    for future in [pool.submit(tool, command) for command in {[_worker_tool(p) for p in pids]!r}]:
                        future.result()
            """
        )
    )
    env = {**os.environ, "PYTHONPATH": str(REPO / "src")}
    proc = subprocess.Popen([sys.executable, str(script)], env=env, start_new_session=True)
    workers = [_worker_pid(pids[0]), _worker_pid(pids[1])]
    proc.send_signal(signal.SIGTERM)
    assert proc.wait(timeout=60) == 128 + signal.SIGTERM
    assert all(_gone(worker) for worker in workers), "a tool started by a thread outlived the SIGTERM"
    # The third command was queued: if it started at all, it was stopped at once.
    if pids[2].is_file() and pids[2].read_text().strip():
        assert _gone(int(pids[2].read_text()))


def test_stop_commands_on_sigterm_installs_its_handler_in_the_main_thread_only_and_restores_the_default() -> None:
    import threading

    from funsuite_bgc_np import reporting

    assert signal.getsignal(signal.SIGTERM) is signal.SIG_DFL
    with reporting.stop_commands_on_sigterm():
        assert signal.getsignal(signal.SIGTERM) is reporting._stop_commands_and_exit
        with reporting.stop_commands_on_sigterm():  # nested: the handler in place is kept
            assert signal.getsignal(signal.SIGTERM) is reporting._stop_commands_and_exit
        assert signal.getsignal(signal.SIGTERM) is reporting._stop_commands_and_exit
    assert signal.getsignal(signal.SIGTERM) is signal.SIG_DFL
    seen: list[object] = []

    def elsewhere() -> None:
        with reporting.stop_commands_on_sigterm():
            seen.append(signal.getsignal(signal.SIGTERM))

    thread = threading.Thread(target=elsewhere)
    thread.start()
    thread.join()
    assert seen == [signal.SIG_DFL]


def test_every_funsuite_command_runs_under_the_sigterm_stop(monkeypatch) -> None:
    """cli.main holds stop_commands_on_sigterm for the whole command (T305), and restores the default after it."""
    from funsuite_bgc_np import cli, reporting

    seen: list[object] = []
    monkeypatch.setattr(cli, "_main", lambda argv=None: seen.append(signal.getsignal(signal.SIGTERM)) or 0)
    assert cli.main(["--help"]) == 0
    assert seen == [reporting._stop_commands_and_exit]
    assert signal.getsignal(signal.SIGTERM) is signal.SIG_DFL


def test_terminate_process_groups_signals_every_group_before_it_waits() -> None:
    """A stop of two commands sends SIGTERM to both at once (T305): before, the second got it only once the first had
    ended or been killed, up to the whole grace later."""
    from funsuite_bgc_np import reporting

    calls: list[tuple[int, int]] = []
    alive = {101, 202}

    def killpg(pgid: int, sig: int) -> None:
        calls.append((pgid, sig))
        if pgid not in alive:
            raise ProcessLookupError
        if sig == signal.SIGTERM:
            alive.discard(pgid)  # each group ends at its SIGTERM

    procs = [mock.Mock(pid=101), mock.Mock(pid=202)]
    with mock.patch.object(reporting.os, "killpg", killpg):
        reporting.terminate_process_groups(procs, grace_s=5.0)
    assert calls[:2] == [(101, signal.SIGTERM), (202, signal.SIGTERM)]
    assert (101, signal.SIGKILL) not in calls and (202, signal.SIGKILL) not in calls


def test_a_stop_that_does_not_wait_returns_at_once_and_still_kills_a_group_that_ignores_sigterm(tmp_path: Path) -> None:
    """A web job's cancel answers at once (T305): `stop(..., wait=False)` records the reason, terminates the groups in a
    thread of its own and kills what ignores SIGTERM after the switch's grace; the command raises CommandStopped."""
    import threading

    reporter = PipelineReporter(tmp_path / "logs")
    log = reporter.start_tool("bgc_annotate", 1, 1, "toy")
    pid_file = tmp_path / "worker.pid"
    stubborn = ["/bin/sh", "-c", f"trap '' TERM; sleep 300 & echo $! > {pid_file}; echo started; wait"]
    stop = ProcessStop(grace_s=1.0)
    raised: list[BaseException] = []

    def run() -> None:
        try:
            reporter.run_command(stubborn, log_file=log, limit=TimeLimit.start("bgc_annotate"), stop=stop)
        except BaseException as exc:  # the test reads it
            raised.append(exc)

    command = threading.Thread(target=run)
    command.start()
    worker = _worker_pid(pid_file)
    assert stop.running == 1
    started = time.monotonic()
    assert stop.stop("the job was cancelled", wait=False) is True
    assert time.monotonic() - started < 0.5  # the grace is spent in another thread
    assert stop.reason == "the job was cancelled"
    command.join(timeout=60)
    assert not command.is_alive()
    assert len(raised) == 1 and isinstance(raised[0], CommandStopped) and raised[0].reason == "the job was cancelled"
    assert _gone(worker), "SIGKILL after the grace did not reach the worker that ignores SIGTERM"
    assert stop.running == 0


def test_version_probe_has_a_fixed_limit(tmp_path: Path) -> None:
    reporter = PipelineReporter(tmp_path)
    with mock.patch(
        "funsuite_bgc_np.reporting.subprocess.run",
        side_effect=subprocess.TimeoutExpired(["tool", "--version"], PROBE_TIMEOUT_S),
    ) as run:
        reporter.version("Tool", ["tool", "--version"])
    assert run.call_args.kwargs["timeout"] == PROBE_TIMEOUT_S
    assert f"Tool version: unavailable (no answer within {PROBE_TIMEOUT_S} s)" in (
        reporter.initialization_log.read_text()
    )


def test_installation_commands_have_a_fixed_limit_and_say_so() -> None:
    with mock.patch(
        "funsuite_bgc_np.reporting.subprocess.run",
        side_effect=subprocess.TimeoutExpired(["git", "clone"], INSTALL_TIMEOUT_S),
    ) as run:
        with pytest.raises(RuntimeError, match="The clone did not finish within its time limit of 360 min") as excinfo:
            run_installation(["git", "clone", "x"], what="The clone", check=True)
    assert run.call_args.kwargs == {"timeout": INSTALL_TIMEOUT_S, "check": True}
    assert "rerun 'funsuite setup'" in str(excinfo.value)


# ----------------------------------------------------------------------------- step loggers (T119)


@pytest.fixture
def step_logger_name():
    """A logger name of its own, cleaned of every handler after the test."""
    name = f"funsuite.test_{os.getpid()}_{time.monotonic_ns()}"
    yield name
    log = logging.getLogger(name)
    for handler in list(log.handlers):
        log.removeHandler(handler)
        handler.close()


def _terminal(log: logging.Logger) -> io.StringIO:
    """Point the logger's terminal handler at a buffer (it was bound to stderr when created)."""
    (handler,) = [h for h in log.handlers if type(h) is logging.StreamHandler]
    buffer = io.StringIO()
    handler.setStream(buffer)
    return buffer


def test_a_step_logger_writes_each_record_once_even_with_a_root_handler(step_logger_name: str) -> None:
    """PIKAChU's module-level `logging.info()` installs a root handler; a propagating step logger
    printed every later record a second time, as `INFO:funsuite.chemical_structure:...` (T119)."""
    log = configure_step_logger(step_logger_name, "Step 9")
    terminal = _terminal(log)
    root_output = io.StringIO()
    root_handler = logging.StreamHandler(root_output)
    logging.getLogger().addHandler(root_handler)
    try:
        log.info("one record")
    finally:
        logging.getLogger().removeHandler(root_handler)
    assert log.propagate is False
    assert root_output.getvalue() == ""
    (line,) = terminal.getvalue().splitlines()
    assert line.endswith("[INFO] [Step 9] one record")


def test_a_second_call_with_the_same_file_adds_no_handler(step_logger_name: str, tmp_path: Path) -> None:
    log_file = tmp_path / "logs" / "step.log"
    configure_step_logger(step_logger_name, "Step 9", log_file)
    log = configure_step_logger(step_logger_name, "Step 9", log_file)
    assert sorted(h.__class__.__name__ for h in log.handlers) == ["FileHandler", "StreamHandler"]
    _terminal(log)
    log.info("written once")
    assert log_file.read_text(encoding="utf-8").count("written once") == 1


def test_another_file_replaces_the_previous_one(step_logger_name: str, tmp_path: Path) -> None:
    """A second run in the same process (the web runner, a test session) writes to its own log
    only: the first run's file is closed and gets nothing more."""
    first, second = tmp_path / "first.log", tmp_path / "second" / "run.log"
    configure_step_logger(step_logger_name, "Step 9", first).info("for the first")
    log = configure_step_logger(step_logger_name, "Step 9", second)
    _terminal(log)
    log.info("for the second")
    assert "for the first" in first.read_text(encoding="utf-8")
    assert "for the second" not in first.read_text(encoding="utf-8")
    assert second.read_text(encoding="utf-8").count("for the second") == 1
    assert "for the first" not in second.read_text(encoding="utf-8")


def test_no_file_drops_the_previous_file_handler(step_logger_name: str, tmp_path: Path) -> None:
    log_file = tmp_path / "step.log"
    configure_step_logger(step_logger_name, "Step 9", log_file)
    log = configure_step_logger(step_logger_name, "Step 9")
    assert [type(h) for h in log.handlers] == [logging.StreamHandler]
    _terminal(log)
    log.info("terminal only")
    assert log_file.read_text(encoding="utf-8") == ""


def test_a_child_logger_reaches_the_step_handlers_once(step_logger_name: str, tmp_path: Path) -> None:
    """Deep-PK's logger is `funsuite.bioactivity_properties.deeppk`: its records use the file and terminal of Bioactivity & Properties."""
    log_file = tmp_path / "step.log"
    parent = configure_step_logger(step_logger_name, "Step 9", log_file)
    terminal = _terminal(parent)
    logging.getLogger(f"{step_logger_name}.service").info("from the child")
    assert terminal.getvalue().count("[Step 9] from the child") == 1
    assert log_file.read_text(encoding="utf-8").count("[Step 9] from the child") == 1


def test_a_handler_somebody_else_attached_is_left_alone(step_logger_name: str, tmp_path: Path) -> None:
    """pytest attaches its own (file and capture) handlers to a logger that does not propagate;
    reconfiguring must not close or remove a handler it did not create."""

    class ForeignFileHandler(logging.FileHandler):
        pass

    foreign = ForeignFileHandler(tmp_path / "foreign.log", encoding="utf-8")
    logging.getLogger(step_logger_name).addHandler(foreign)
    configure_step_logger(step_logger_name, "Step 9", tmp_path / "a.log")
    log = configure_step_logger(step_logger_name, "Step 9", tmp_path / "b.log")
    assert foreign in log.handlers and foreign.stream is not None


def test_a_reporter_without_a_directory_resolves_it_as_the_commands_do(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T129: ``None`` is ``FUNSUITE_LOG_DIR``, else ``logs/`` of the current directory; an explicit
    root is used as given and the run directory is made in it."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("FUNSUITE_LOG_DIR", raising=False)
    here = PipelineReporter()
    assert here.run_dir.parent == (tmp_path / "logs").resolve()
    monkeypatch.setenv("FUNSUITE_LOG_DIR", str(tmp_path / "from-variable"))
    assert PipelineReporter().run_dir.parent == tmp_path / "from-variable"
    assert PipelineReporter(tmp_path / "explicit").run_dir.parent == tmp_path / "explicit"


def test_a_run_directory_that_cannot_be_made_names_it_and_the_two_ways_to_choose_another(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x")
    with pytest.raises(OSError, match=r"cannot make the run-log directory .*file.*--log-dir or FUNSUITE_LOG_DIR"):
        PipelineReporter(blocker)
    # two reporters of one process in one second share a name: still the FileExistsError the web runner reports
    first = PipelineReporter(tmp_path / "logs")
    stamp = first.run_dir.name.removeprefix("run-").removesuffix(f"-{os.getpid()}")
    with mock.patch("funsuite_bgc_np.reporting.datetime") as clock:
        clock.now.return_value.strftime.return_value = stamp
        with pytest.raises(FileExistsError):
            PipelineReporter(tmp_path / "logs")
