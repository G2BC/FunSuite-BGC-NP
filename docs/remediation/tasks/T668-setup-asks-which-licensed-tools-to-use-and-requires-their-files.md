# T668 · `funsuite setup` asks first which licensed tools to use, and each one chosen needs the user's licence files

**Status:** todo (decided by the user on 2026-11-04, board decision 77; replaces item 3 of T306; for the next release)

**Feature:** Installation (licensed tools)

Python (setup, pre-flight) + docs · effort M · depends on: T306 (Phobius as a licensed package), T293 (done: the licensed-package mechanism) · related: T657

## Why

Today a licensed tool is installed only when the user gives a copy (`--licensed-package <tool>=<dir>` or `FUNSUITE_<TOOL>_PACKAGE`); otherwise setup
skips it and still succeeds, and every pre-flight reports it "not installed (licensed, optional)" (`licensed_tools.NOT_INSTALLED`, decisions 39 and
40, T293). Nothing asks the user whether they want the tool, so a host can lack SignalP 6 or DeepLoc 2.1 without anyone having chosen that. T306's
item 3 proposed making every licensed member required, which would fail the pre-flight on any host without the user's copies.

The user's rule (2026-11-04): "before start the setup, it should be asked if the user want to use the licensed tools: DTU, Phobius and possible
others to be included. Then, the user must provide the license files for each tool."

## Task

1. **Ask before anything is installed.** At the start of `funsuite setup`, before its first phase, ask once which licensed tools to use, one line
   per tool with its licensor and licence: today `licensed_tools.PACKAGES` (DTU's SignalP 6 and DeepLoc 2.1), Phobius once T306 adds it. Verify
   the licence of any other candidate before adding it. DeepTMHMM2 is not on the list: it is free for academic use (the user, 2026-11-04, as
   decision 40 says) and stays a member installed by default (T657 brings it to Linux without containers).
2. **Non-interactive setup** (no terminal: the batch scripts, `--skip-snakemake-envs` runs on the Linux host): an explicit option, for example
   `--licensed signalp6,deeploc2,phobius` or `--licensed none`. With neither a choice recorded nor the option given, setup stops and names the
   option; it never assumes an answer.
3. **Each tool chosen needs its files.** The user gives the licensed package for each chosen tool (the existing `--licensed-package <tool>=<dir>`,
   the `FUNSUITE_<TOOL>_PACKAGE` variable, or a path given at the prompt); setup checks and installs it with the existing code
   (`licensed_tools.resolve_source`, `layout_problems`, the `funsuite_licensed_manifest.json` with every file's sha256). A chosen tool whose files
   are missing or fail the check fails setup (exit 1), naming the tool, what is missing and the command to give the files.
4. **Record the choice** beside the assets (the pattern of ANNEVO's opt-out record: `setup_tools.OPT_OUT_TOOLS`, `resolve_opt_outs`,
   `funsuite_annevo_opted_out.json`), so a later plain `funsuite setup` keeps it, a re-run can change it, and `--check-only` reports it.
5. **Pre-flight and runs follow the choice** on every path (CLI, web job, Snakemake `onstart`): a chosen tool is required (missing or broken is a
   pre-flight failure naming `funsuite setup`); a tool not chosen is `not_requested` with the reason "not chosen at setup", never "not installed".
   The launcher and `GET /api/health` say which licensed tools the installation uses.
6. **Docs:** `README.md` (setup), `docs/linux_host.md`, `docs/third_party_licenses.md`, `NOTICE` if a tool is added, and the licensed-tools
   paragraph of `CLAUDE.md` (decision 39's "setup skips the tool and still succeeds" now holds only for a tool the user did not choose).

## Acceptance

- Unit tests with synthetic packages (no real licensed file; `tests/conftest.py` already redirects `licensed_tools.package_root`): the prompt's
  choices, the non-interactive option, the stop when neither is given, a chosen tool without files failing setup, the recorded choice reused, and
  the pre-flight's two states.
- `funsuite setup --check-only` prints the recorded choice.

## Outcome

*Written by the session that runs this card.*
