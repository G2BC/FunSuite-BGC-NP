# T137 · `funsuite setup` re-runs the antiSMASH database downloader on a complete database: a network fetch and a 15 s checksum pass on every run, and an offline re-run fails and blocks MIBiG BLAST and BiG-SCAPE (found in the end-to-end runs)

Phase 4 · effort S · depends on: T118 (`setup_tools.py`); merge one at a time with T131 (`setup_tools.py`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-09-30, origin/main `878cf84`)

The end-to-end sessions saw `funsuite setup` re-download `antismash.js` and "re-press" the antiSMASH databases on a host that had everything. Verified today; the size of the problem is smaller than the report but real:

- `mining.setup_antismash` (`mining.py:214-230`) runs `download-antismash-databases --database-dir <dir>` unconditionally, and `setup_tools.bootstrap_tool("antismash")` (`setup_tools.py:1080-1082`) calls it whatever the directory holds.
- Upstream's downloader (antiSMASH 8.0.4, `antismash/download_databases.py`) always starts with `download_antismash_js` (`:244-248`, called at `:502`): an unconditional `urlopen` that raises `DownloadError("File not found on server. Please check your internet connection.")` (`:130-136`) when there is no network, before it looks at any database. Then it checksums every database file (`present_and_checksum_matches`, "present and checked") and runs `prepare_module_data()` ("Pre-building all databases...").
- The user's own log shows it on a complete 9.4 GB database (`logs/run-20260930T075835Z-38105/initialization.log:41-77`): `Downloading antismash.js: 100.00% downloaded.` (276,648 bytes; the file's mtime moves on every run, `third_party/antismash/databases/as-js/<version>/antismash.js`), one "Creating checksum of ..." / "present and checked" pair per database, `Pre-building all databases... done.`: 15 s of a 50 s setup, and nothing else downloaded. "Pre-building" took under a second there, so it is not a cost; the checksum pass and the network dependency are.
- Consequence: `funsuite setup` on a host that has everything but no network (a train, a meeting room, an unreachable mirror) fails at its first tool. `mibig_blast` and `bigscape` `require` the `antismash` step (`setup_tools.py:199`, `:203`), so both are reported blocked as well, although their assets are on disk.
- The rest of a re-run is idempotent and is left alone: the upstream clones are fetched only when HEAD differs from the pin (`cassis.py:1245-1248`, `fbgm.py:530-548`, `maspr.py:477-487`); the six reused envs' post-deploy scripts took about 1 s each in the same log (`setup_envs.py:644-652`, documented as idempotent at `:562`); BGC-MAC verifies four md5 sums (5 s); InterProScan reports "already installed".

## Task card

**T137 · Do not run antiSMASH's downloader on a database that is already complete** — S · spec —

Files: `src/funsuite_bgc_np/mining.py`, `src/funsuite_bgc_np/setup_tools.py`, `tests/test_mining.py`, `tests/test_setup.py`, `README.md` (Installation / re-running setup), `docs/step_01_bgc_mining.md` (the antiSMASH databases paragraph).

Do:
1. Decide "complete" with upstream's own offline checker, not with directory presence: `antismash --check-prereqs --databases <dir>` (the first end-to-end session reported "All prerequisites satisfied" on the real directory on 2026-09-30; not re-run for this card), plus the `as-js/<version>/antismash.js` file if `--check-prereqs` does not look at it (establish that in a scratch database directory: do not assume). Directory presence alone (`check_antismash_databases`, `mining.py:195-201`) is not enough: an interrupted download leaves the directories and would never be repaired.
2. `setup_antismash` skips the downloader when that test passes and says so ("antiSMASH databases complete in <dir> (antismash --check-prereqs); nothing to download"); otherwise it runs it as today. `funsuite setup --tools antismash` always runs it (naming the tool asks for the checksum pass); document that, no new flag.
3. The run-time pre-flight (`prepare_antismash`, `mining.py:233-258`) is unchanged: verify only.
4. Tests (`tests/test_mining.py:120-132` shows the pattern): complete database -> the downloader is not called and the message is logged; incomplete -> it is called; `--tools antismash` -> it is called.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_mining.py tests/test_setup.py -q -m "not integration"
python -m pytest -m "not integration" -q
ruff check src workflow tests
# read-only audit (downloads nothing)
funsuite setup --check-only --tools antismash
# offline re-run on a host that has everything: turn Wi-Fi off, then
funsuite setup --skip-snakemake-envs 2>&1 | grep -iE 'antismash.js|checksum|nothing to download|not ready|blocked'
# expected: no "Downloading antismash.js", no checksum lines, mibig_blast and bigscape not blocked
```

Done when: a second `funsuite setup` on a complete host neither contacts the network for antiSMASH nor re-checksums its databases, an offline re-run no longer blocks `mibig_blast`/`bigscape`, an incomplete database is still repaired, and `funsuite setup --tools antismash` still runs upstream's downloader.

Commit: `fix(setup): skip the antiSMASH downloader when its databases are complete (no network, no checksum pass on a re-run)`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
