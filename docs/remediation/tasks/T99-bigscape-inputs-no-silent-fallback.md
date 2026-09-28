# T99 · BiG-SCAPE inputs: an explicit `FUNSUITE_PFAM_PATH` / `FUNSUITE_BIGSCAPE_MIBIG` is never replaced by another candidate (found in T89)

Phase 4 · effort S · depends on: T89 · spec: C4.4 (standing rule: no silent fallback)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Background (measured 2026-09-28 on branch `t89-asset-root-helper`)

T89 made every `FUNSUITE_<TOOL>_DIR` asset root strict (`src/funsuite_bgc_np/tool_assets.py`). A wrong directory fails the pre-flight with a message that names the variable, and the default is never used in its place. It left alone the variables that are not asset roots. Two of them in `src/funsuite_bgc_np/bigscape.py` still fall back without saying so:

- `find_pfam_database()`: `FUNSUITE_PFAM_PATH` (else `PFAM_PATH`) is only the first entry of a candidate list. If it names no file, the loop goes on to `~/.funsuite/pfam/Pfam-A.hmm` and then to every `Pfam-A.hmm` under the antiSMASH databases (`antismash_database_dir() / "pfam" / <version>`). BiG-SCAPE then runs on another Pfam release than the one the user named. The final error does not name the variable either. The explicit `custom_path` argument is already strict.
- `find_bigscape_mibig_ref()`: `FUNSUITE_BIGSCAPE_MIBIG` works the same way. It is followed by `~/.funsuite/bigscape/mibig` and then `<FUNSUITE_BIGSCAPE_ENV or sys.prefix>/share/bigscape/mibig`, and the function returns `None` when nothing matches. The explicit `custom_dir` argument is not strict either: it is also only the first candidate.

T73 fixed the same pattern for `FUNSUITE_MIBIG_DIR` (`mibig_blast.find_mibig_database`). An explicit directory is used alone, and a miss raises an error naming `--mibig-dir` / `FUNSUITE_MIBIG_DIR` and the default it would otherwise have used.

## Task card

Files: `src/funsuite_bgc_np/bigscape.py`, `src/funsuite_bgc_np/setup_tools.py` (the `bigscape` health message and `bootstrap_bigscape`), `tests/test_bigscape.py`, `tests/test_tools.py` (bigscape health), `README.md` (readiness table `bigscape` row, "Where the assets go" paragraph), `docs/step_01_bgc_mining.md`, `CLAUDE.md` (the asset-root paragraph lists these two variables).
Do:
- An explicit Pfam file (`custom_path`, else `FUNSUITE_PFAM_PATH`, else `PFAM_PATH`) is used alone. If it is not a file, the error names the variable that set it and the default it replaced, as T73 does. The default candidates are searched only when none is set.
- Treat an explicit MIBiG reference directory (`custom_dir` / `FUNSUITE_BIGSCAPE_MIBIG`) the same way. Keep `None` as "no reference set configured" only when nothing explicit was given. Check which callers treat `None` as optional (BiG-SCAPE runs without the MIBiG reference set) before changing it.
- Keep the variable names. Whether `~/.funsuite/pfam/Pfam-A.hmm` should stay a default candidate at all is a question for the base-unification decision T89 recorded; do not change it here.
Verify: `python -m pytest tests/test_bigscape.py tests/test_tools.py -q`; `python -m pytest -m "not integration" -q`. Run `funsuite setup --check-only --tools bigscape` with `FUNSUITE_PFAM_PATH=/nonexistent`: bigscape is not ready and the message names the variable. Before this card, the same command reported `Ready (2/2): antismash, bigscape`: it picked up the antiSMASH copy (measured on `t89-asset-root-helper`, 2026-09-28).
Commit: `fix(bigscape): never replace an explicit Pfam or MIBiG reference path`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
