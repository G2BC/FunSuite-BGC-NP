# T50 · BiG-SLiCE (dropped)

**Dropped by the user on 2026-09-28: BiG-SLiCE will not be included in FunSuite.** Do not run this card. It is kept only as a record, like T49 and T69; nothing about BiG-SLiCE exists in the code or docs.

Phase 3 · effort M · depends on: T02,T04 · spec: C2.1

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

Dependencies are minimal by design: Phase 1 cards unblock everything; Phase 2 cards (relabel/delete) need only T01; Phase 3 wrappers need T01–T04 and, where noted, T06/T34.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Task card

**T50 · BiG-SLiCE** — M · spec C2.1 · depends T02,T04 — env (`bigslice` 2.0.2), setup `download_bigslice_hmmdb`, adapter, rule, config key, parser + fixture, cite 10.1093/gigascience/giaa154.

Reviewed 2026-09-28 against `origin/main` `cb5c3ea`: nothing exists yet (`grep -rni "bigslice\|big-slice\|big_slice"` over `src workflow config web/src docs README.md tests` finds nothing outside this card). Project rule since 2026-09-25: every third-party tool runs in its own conda env, and the root `environment.yml` carries none. BiG-SLiCE is a CLI, so it follows the BiG-SCAPE pattern: the wrapper launches the tool's interpreter or binary through `FUNSUITE_BIGSLICE_ENV`, and its `SetupStep` has `helpers=("bigslice",)`.

Files (template: BiG-SCAPE; line numbers as of `cb5c3ea`):
- new `src/funsuite_bgc_np/bigslice.py`: `BIGSLICE_ENV_FILE/NAME/VAR` and the runtime lookup, mirroring `bigscape.py:65-67,101-153` (`bigscape_python`, `bigscape_runtime_problem`, `verify_bigscape_dependencies`); probe packages in the other interpreter with `tool_envs.module_status`, as `fbgm.py` does.
- new `workflow/envs/bigslice.yaml` (with `-e ../..`, as `bigscape.yaml`).
- `src/funsuite_bgc_np/setup_envs.py` (`TOOL_ENV_SPECS`, a `CondaEnvSpec` like the `bigscape` one); `src/funsuite_bgc_np/setup_tools.py` (a `SetupStep("bigslice", helpers=("bigslice",), rule_envs=("bigslice.yaml",))` next to `bigscape` at `:180`, `KNOWN_TOOLS`, a health branch like `:680-705`, and `bootstrap_bigslice`, where `download_bigslice_hmmdb` runs: setup only, never at run time).
- `workflow/scripts/adapters/bigslice.py` + `workflow/scripts/factory.py` (as `adapters/bigscape.py`, `factory.py:93`); a rule in `workflow/rules/step_01_bgc_mining.smk` (as `:192-209`) with a dual-mode `workflow/scripts/run_bigslice.py`; `config/config.yaml` + `config/README.md` (`bigslice:` key).
- `src/funsuite_bgc_np/cli.py` (`funsuite bigslice`, as `:1403-1452`); a parser that records `method: upstream:bigslice@<version>`, and `tests/test_bigslice.py` with a real output fixture (`tests/fixtures/README.md`).
- Tests that list the tool envs: `tests/test_setup.py` (`THIRD_PARTY_TOOLS`, the helper-order assertion), `tests/test_workflow_patterns.py` (`EXPECTED_ENV_EXTRAS`).
- Docs listing the dedicated envs: `environment.yml` header comment, `config/README.md`, the `setup_envs.py` and `setup_tools.py` docstrings, `README.md`, `docs/step_01_bgc_mining.md`.

This is more than ten files: split the web launcher card (stage card, availability) into its own card if it grows, as T70 did for SMIPS/CASSIS.

Unverified, check upstream before coding: whether `bigslice` 2.0.2 is on bioconda or only PyPI, its Python/hmmer/pyhmmer requirements, the size and location of the HMM database `download_bigslice_hmmdb` fetches, and the exact CLI flags and output format (fetch the upstream README and the 2.0.2 source).

Verify: `python -m pytest tests/test_bigslice.py tests/test_setup.py tests/test_workflow_patterns.py -q`; `python -m pytest -m "not integration" -q`; `snakemake -n --configfile .tests/integration/config/config.yaml`; `funsuite setup --tools bigslice` then a real `funsuite bigslice` run on a sample with antiSMASH regions.

Commit: `feat(bigslice): integrate BiG-SLiCE`.

## Specification (from the audit report, Section C2.1)

- **C2.1 BiG-SLiCE — effort M.** Separate env (`bigslice` 2.0.2 on PyPI; bioconda unverified), setup step running `download_bigslice_hmmdb`, `BigSliceAdapter` + rule + config key. Cite Kautsar et al. 2021, GigaScience, DOI 10.1093/gigascience/giaa154 (Crossref-verified); BiG-SCAPE 2/BiG-SLiCE 2: Nat Commun 2026, DOI 10.1038/s41467-026-68733-5.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
