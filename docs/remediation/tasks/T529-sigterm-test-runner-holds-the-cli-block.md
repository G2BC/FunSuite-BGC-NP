# T529 · The SIGTERM test's runner holds `stop_commands_on_sigterm`, as `funsuite <tool>` does

**Status:** done (t529-sigterm-test-holds-the-cli-block, this commit; the test passed 8 of 8 runs and `tests/test_reporting.py` 38 of 38; ruff 0; production code unchanged)

**Feature:** tests · `tests/test_reporting.py` · found by the orchestrator in the full unit runs of 2026-10-29

## Why this card exists

`test_sigterm_to_the_funsuite_process_stops_the_tool_it_runs` failed in full unit runs under load (`assert -15 == 143`) and passed
alone. Its runner called `run_process` directly. `run_process` installs the SIGTERM handler through `guard_process` only after
`Popen` has started the tool, so a SIGTERM sent as soon as the tool wrote its pid could reach the runner before the handler.
The runner then died with the default action (-15) and the tool was orphaned. A real `funsuite <tool>` has no such window:
`cli.main` holds `stop_commands_on_sigterm()` for the whole command, before any tool starts.

## Outcome

The runner script now holds `stop_commands_on_sigterm()` around `run_process`, as `cli.main` does, so the handler is in
place before the tool starts and the test waits for the tool's pid before it signals. The assertion is unchanged (143, the
tool gone). No production code changed: every `funsuite` command already holds the block.
