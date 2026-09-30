# T130 · `FUNSUITE_BIGSCAPE_MIBIG` feeds BiG-SCAPE's `--reference-dir`, which is not its MIBiG option (found in T99)

Phase 4 · effort S (was "S (L for option B)") · depends on: T99, T89; after T118 (`setup_tools.py`, `bigscape.py`) and T65 (CLAUDE.md) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

**Status: decided (decision 22, 2026-09-30): option A.** The user answered "Accept all recommendations", so this card runs option A only (rename to `FUNSUITE_BIGSCAPE_REFERENCE_DIR`, old name refused loudly). The decision is recorded in `docs/remediation/README.md` (Decisions list, number 22); the unchosen options' work items were removed from this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why this card exists (state on 2026-09-29, tip `322d859`)

- `bigscape.py:182-183`: `MIBIG_REF_VARIABLE = "FUNSUITE_BIGSCAPE_MIBIG"`, described as the "reference GenBank directory passed as `--reference-dir`"; `find_bigscape_mibig_ref` (`:294-330`) resolves it (explicit value used alone since T99), with defaults `~/.funsuite/bigscape/mibig` and `<FUNSUITE_BIGSCAPE_ENV>/share/bigscape/mibig` (`:280-287`); `run_bigscape(mibig_ref_dir=...)` adds `--reference-dir <dir>` (`:783`) and the cache key includes it (`:715-727`); the pre-flight (`setup_tools.py:776-785`) and `tests/test_bigscape.py:322-390` follow. There is no `funsuite bigscape` flag for it, only the variable and the parameter. Nowhere in `src` or `workflow` is `--mibig-version` passed.
- BiG-SCAPE 2.0.3's own options (`big_scape/cli/cli_common_options.py:194-221` in the `funsuite-bigscape` env): `-m/--mibig-version` ("MIBiG release number ... If not provided, MIBiG will not be required, BiG-SCAPE will download the MIBiG database to ./big_scape/MIBiG/mibig_antismash_<version>_gbk. For advanced users: any custom (antiSMASH-processed) MIBiG collection can be used as long as the expected folder is present") and `-r/--reference-dir` ("Path to directory containing user defined, **non-MIBiG**, antiSMASH processed reference BGCs"). `file_input/load_files.py:27-61` (`get_mibig`) shows an already-present `mibig_antismash_<version>_gbk` folder is used without a download; from which directory BiG-SCAPE looks for `./big_scape/MIBiG/` (the working directory or elsewhere) is to be read from the source at run time, not assumed.
- So the variable's name promises MIBiG comparison but its effect is "extra reference records that BiG-SCAPE treats as user references". `docs/step_01_bgc_mining.md:148` documents the behaviour honestly (T99); the name still misleads and there is no way to get BiG-SCAPE's MIBiG mode.

## Decision (user, 2026-09-30)

**Option A: keep the mechanism, rename it** (decision 22; the card's recommendation, taken as written). `FUNSUITE_BIGSCAPE_REFERENCE_DIR` replaces `FUNSUITE_BIGSCAPE_MIBIG` (and the `mibig_ref_dir` parameter of `run_bigscape` is renamed to match), the docs say "non-MIBiG reference BGCs, antiSMASH-processed", and the old name fails with a message naming the new one (never a silent alias: `AGENTS.md`). Accepted cost: S; anyone who exported the old variable gets a clear error once. MIBiG comparison stays out of scope.

Not chosen: **B** (rewire to BiG-SCAPE's real MIBiG mode: `--mibig-version` with a pinned, sha256-checked antiSMASH-processed MIBiG archive staged by `funsuite setup`; L in effect, a separate future feature that is not started and would need its own card) and **C** (drop the variable, the parameter, the two default directories and the cache-key part: loses the ability to add reference BGCs).

Effort: **"S (L for option B)" becomes S.**

## Task card

**T130 · Rename the BiG-SCAPE reference-directory variable** — S · spec — · depends T99, T89 (after T118, T65)

Files: `src/funsuite_bgc_np/bigscape.py` (`:182-183`, `:280-330`, `:715-727`, `:783`), `src/funsuite_bgc_np/setup_tools.py` (`:776-785`), `CLAUDE.md` (the asset-variable paragraph lists `FUNSUITE_BIGSCAPE_MIBIG`), `docs/step_01_bgc_mining.md` (`:148`), `tests/test_bigscape.py` (`:322-390`), `tests/test_tools.py`, and `tests/conftest.py` (a consequence of the rename, not part of the decision: T120 makes `_no_host_tool_envs` clear `FUNSUITE_BIGSCAPE_MIBIG`, so its list gets the new name and keeps the old one cleared, otherwise a host that still exports the old name trips the new refusal in unrelated unit tests).

Do: rename in code (variable, constant, `mibig_ref_dir` parameter), docs and CLAUDE.md; the old variable name is refused with a message naming the new one; tests for both; the pre-flight message names the new variable. Open point the decision did not settle: `find_bigscape_mibig_ref` and the two default directories (`~/.funsuite/bigscape/mibig`, `<FUNSUITE_BIGSCAPE_ENV>/share/bigscape/mibig`) still carry `mibig` in their names. The run renames the function with the rest; a default directory is not renamed silently (an existing user's directory would stop being found), so the report says what was done with it.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_bigscape.py tests/test_tools.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
funsuite setup --check-only --tools bigscape
FUNSUITE_BIGSCAPE_MIBIG=/tmp/x funsuite bigscape data/genomes/NC_007194.1 --output-dir "$(mktemp -d)" --log-dir "$(mktemp -d)"     # refused, names FUNSUITE_BIGSCAPE_REFERENCE_DIR
git grep -n FUNSUITE_BIGSCAPE_MIBIG -- . ':!docs/remediation'                                                                       # only the refusal and its test remain
```

Done when: the variable's name says what BiG-SCAPE does with it, the old name fails loudly and names the new one, and CLAUDE.md, the docs and the tests agree.

Commit: `refactor(bigscape): name the reference-directory variable for what it does`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
