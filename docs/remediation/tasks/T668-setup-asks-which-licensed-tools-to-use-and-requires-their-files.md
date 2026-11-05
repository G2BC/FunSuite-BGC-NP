# T668 · `funsuite setup` asks first which licensed tools to use, and each one chosen needs the user's licence files

**Status:** done (t668-setup-asks-which-licensed-tools, the branch's single commit, stacked on t306-phobius-from-the-users-licensed-copy; items 1 to 6 built and checked with synthetic packages: 42 new unit tests in `tests/test_licensed_choice.py` and the changed ones, a live run of the real CLI (`funsuite setup`, `--check-only`) under a pseudo-terminal and without a terminal with every asset root in the scratchpad, and a headless-Chrome render of the launcher line at 1280, 390 and 320 px in both themes; NOT checked: a real SignalP 6, DeepLoc 2.1 or Phobius copy, the interactive prompt in a real terminal window (a pty was used), the Linux host, and the web job pre-flight beyond its unit test)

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

## Decided

The user's rule of 2026-11-04 (decisions 77 and 78) is quoted in "Why". Where the card left a choice, it was decided from the code, with these reasons:

1. **Where the choice is recorded: one file per tool in the tool's own asset root** (`funsuite_licensed_choice.json`, `licensed_tools.CHOICE_NAME`, beside `funsuite_licensed_manifest.json`), not one shared file. Asset locations go through `tool_assets` only, and the tool's root already follows `FUNSUITE_<TOOL>_DIR`, so a second variable or a base of its own was not needed; it is ANNEVO's pattern. Three consequences were handled and tested: `install_package` carries the record over when it replaces the copy (it replaces the whole root), the "root holds files but no manifest" refusal ignores it, and `scan_files` / `licence_files` leave it out (its name holds "licen", which `licence_files` would have taken for a licence file, and `docs/linux_host.md` rsyncs an installed root to the host and gives it to `--licensed-package` there: the host must not inherit the Mac's choice or record it as a package file).
2. **Existing installations (SignalP 6 and DeepLoc 2.1 installed, no record): an installed copy, or a `FUNSUITE_<TOOL>_DIR` the user set, counts as chosen until the user answers** (`licensed_use` basis `installed_copy` / `explicit_dir`). A run keeps working after the upgrade (the least surprising); `--check-only` and the launcher say "no choice recorded"; the next `funsuite setup` asks (at a terminal) or stops and names `--licensed` (without one: the card's "never assumes an answer"), and the stop message says which tool has a copy that counts as chosen. An unreadable record counts as chosen too, so the pre-flight fails on it instead of dropping the tool. **Confirmed by the user on 2026-11-04** ("YES", keep it as built): the alternative, a copy with no record counted as not chosen, would have dropped SignalP 6 and DeepLoc 2.1 from the runs of a host such as the user's Mac without saying so.
3. **`--licensed` is the whole answer for the tools in the plan** (tool ids, `all`, `none`; a list declines the planned tools it leaves out) and **`ask`** asks again where a choice is recorded. **A package given (`--licensed-package`, or `FUNSUITE_<TOOL>_PACKAGE`) chooses the tool**: giving the files is choosing it, and the option contradicting it is a `ValueError`. `--licensed` with `--check-only` is refused (an audit records nothing), like `--skip`.
4. **A recorded choice is kept without asking; the prompt asks only about tools with no answer.** An answer equal to the record is not written again (the first decision's date and source stand).
5. **A tool chosen with no usable files stops setup before anything is installed or recorded, exit 1** (a failed outcome per tool, not an exception: the card says exit 1), naming the tool, what is missing and the command; the alternative, installing everything else and failing at the end, would waste a multi-hour installation on a fact known at the start. **No choice and no terminal is exit 2** (a usage error, `parser.error`) naming `--licensed`. Every check that can refuse the run, `--skip annevo` included, runs before the first question, and nothing is recorded (the licensed answers or ANNEVO's opt-out) until all of them pass.
6. **"Not chosen at setup" is one state** for a declined tool and for a tool nobody has chosen (no record, no copy); the note says which. It is `not_requested` in every record, and "not installed" no longer appears in a run's records. Declining a tool whose files are installed leaves the files on disk, unused.

## Outcome

**What changed.**

- `licensed_tools.py`: the record (`CHOICE_NAME`, `record_choice`, `read_choice`), the state (`licensed_use`, `LicensedUse`, `is_requested`, `BASIS_*`), `NOT_CHOSEN` / `not_chosen_note` (they replace `NOT_INSTALLED`, `is_optional_absence` and `not_installed_note`), `package_health` in its two states (a tool not chosen is `optional` and `not_requested`; a tool chosen and not installed is a failure naming `funsuite setup`), `installation_summary`.
- `setup_tools.py`: `resolve_licensed_choices` (the prompt through an injected input function, `--licensed`, the packages, the checks of the files), `record_licensed_choices`, `terminal_ask`, `validate_opt_outs` (split out of `resolve_opt_outs` so a bad `--skip` is refused before anything is asked), the outcome and summary words, the "Licensed tools" block that setup and `--check-only` print. `cli.py`: `--licensed`.
- Runs follow the choice on every path through the helpers they already call: `required_tools_for_step("bgc_annotate")` (CLI, web job pre-flight, Snakemake `onstart`) lists `signalp6` / `phobius` / `deeploc2` only when chosen (`interproscan_ingest.optional_licensed_tools` is new), `unrequested_licensed_tools` (was `absent_optional_tools`) says "not chosen at setup", `interproscan.licensed_member_settings` (and so the application list, `licensed.conf` and the `interproscan_ingest` cache key) follows the choice, `licensed_member_problems` makes a chosen member whose copy is not ready a failure of the InterProScan check, `localization` records `not_requested` with the reason, and the install record's list of licensed members left out is `not_requested` (was `not_installed`).
- `GET /api/health` has `licensed_tools` (tool, label, licensor, used, choice, installed, decided_at: no path); the launcher says which tools the installation uses (`utils/licensedTools.ts`, one paragraph in the BGC Annotate InterProScan section, drawn only when a tool is used).
- Docs: `README.md`, `CLAUDE.md`, `NOTICE`, `CHANGELOG.md`, `docs/third_party_licenses.md`, `docs/linux_host.md`, `docs/bgc_annotate.md`, `docs/bgc_mining.md`, `config/README.md`, `config/config.yaml`. No tool was added, so `NOTICE` only changes its wording.
- Tests: `tests/test_licensed_choice.py` (42), updated `test_setup.py`, `test_signalp6_assets.py`, `test_phobius_assets.py`, `test_deeploc2.py`, `test_interproscan.py`, `test_annotation_localization.py`, `test_annotation_interproscan.py`, `test_pipeline_runner.py`, `test_server.py`, `conftest.py` (each test gets its own asset root for the licensed tools, since setup now writes a record there), `web/src/tests/licensedTools.test.mjs`.

**Cost to know.** `localization`'s cache key holds `deeploc.status`; a host without DeepLoc re-reads its cached localization chunks once (the status word changed from "not installed (licensed, optional)" to "not chosen at setup"; no tool is run, DeepLoc was not there). The licensed InterProScan members' reports written before T668 keep their old words and load unchanged.

**Verified.** `ruff check src workflow tests`: 0. Unit tier (`-m "not integration"`), in two runs because the first process was killed from outside at 93 % with no summary: 10,572 tests with 2 failures, both in `tests/test_starbase_batch.py` (`test_a_failure_stays_with_its_worker`, `test_the_queue_runs_the_shortest_first_or_with_longest_first_the_longest`; a file this card does not touch, timing-sensitive tests of a stand-in job API run while another session loaded the machine), which pass alone (43 passed); then the remaining files, 757 passed. The files that touch what changed were run again after the last code edit (225 passed). `npm --prefix web test`: 2,688 tests, 0 failed, 18 skipped; `npm --prefix web run build`: passes; `snakemake -n` and `snakefmt --check` pass. Live (synthetic packages, every asset root in the scratchpad): `funsuite setup --check-only` on fresh roots (nothing chosen, exit 0); no terminal and no choice (exit 2, names `--licensed`); under a pseudo-terminal (an empty answer and a bad answer asked again, a bad directory asked again, the choice and the files recorded and installed, exit 0); a plain re-run with no terminal keeps the choice; `--check-only` prints it; a chosen tool with no files and with a broken package (exit 1, nothing recorded, nothing installed); an installation with no record (counts as chosen, the prompt notes the copy); the run-time helpers over the same roots (a chosen tool whose copy was shortened stops the pre-flight naming `funsuite setup`; a declined tool is left out of the pre-flight, of InterProScan's members and of `GET /api/health`); and the launcher in headless Chrome 155 with a staged genome at 1280, 390 and 320 px, light and dark (the paragraph is 12.33 px, slate-700 / slate-300, no sideways scroll).

**Not verified.** A real SignalP 6, DeepLoc 2.1 or Phobius copy (every package is a synthetic stand-in); the prompt in an interactive terminal window (a pty drove it); the host on Linux; the web job's pre-flight beyond `test_pipeline_runner.py`; Snakemake's `onstart` gate (it calls the same `required_tools_for_step`; `snakemake -n` does not run it).

**Commands.** On this Mac, after `git checkout t668-setup-asks-which-licensed-tools`: `funsuite setup` (at a terminal: it asks, answers `1,2,3` or `all` keep what is installed, and records), or without asking `funsuite setup --licensed signalp6,deeploc2,phobius`; `funsuite setup --check-only` prints the choice. On the EBC host: `funsuite setup --skip-snakemake-envs --log-dir $W/logs --licensed signalp6,phobius,deeploc2 --licensed-package signalp6=$W/licensed/signalp6 --licensed-package phobius=$W/licensed/phobius --licensed-package deeploc2=$W/licensed/deeploc2` (`docs/linux_host.md` section 4.3).
