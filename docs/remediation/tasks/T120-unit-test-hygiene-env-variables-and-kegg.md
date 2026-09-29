# T120 · Unit-test hygiene: `conftest.py` leaves the Pfam and MIBiG-reference variables set, and a web test asserts data no input guarantees (found in T99, T84)

Phase 4 · effort S · depends on: T99, T84, T60 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why this card exists (state on 2026-09-29, tip `322d859`)

- **(2) Host variables leak into unit tests.** `tests/conftest.py:121-142` (`_no_host_tool_envs`) deletes the variable of every `TOOL_ENVS` entry (`:138-140`) and sets `FUNSUITE_ANTISMASH_DIR` (`:141`) and `FUNSUITE_STARFISH_DIR` (`:142`); the Stachelhaus directory is set by its own fixture (`:87`). The variables `funsuite setup` stores are all `*_ENV` or `FUNSUITE_MEME_DIR` (`setup_envs.py:143-210`), so the fixture clears exactly those. It does not clear `FUNSUITE_PFAM_PATH`, `PFAM_PATH` or `FUNSUITE_BIGSCAPE_MIBIG` (only `tests/test_bigscape.py:116-117,302-303` clear them locally). Since T99 (`460ebb1`) a named path is used alone and a wrong one fails: a developer who exports a `PFAM_PATH` for another tool now breaks any unit test that reaches `find_pfam_database()` / `find_bigscape_mibig_ref()` (`bigscape.py:181-183`; `setup_tools.py:759-762`). The package reads more variables of this kind that the fixture leaves alone: `FUNSUITE_MIBIG_DIR`, `MIBIG_DB_DIR`, `FUNSUITE_INTERPROSCAN_DIR`, `AUGUSTUS_CONFIG_PATH`, `FUNSUITE_FUNBGCEX_SCRIPT`, `FUNSUITE_MASPR_DIR`, `FUNSUITE_ICSBGC_DIR`, `FUNSUITE_FBGM_DIR`, `FUNSUITE_COREFINDER_DIR`, `FUNSUITE_CASSIS_DIR`, `FUNSUITE_BGC_MAC_MAP_DIR` (`grep -rhno "FUNSUITE_[A-Z_]*" src` lists them; T89 routes the `*_DIR` ones through `tool_assets.tool_asset_root`).
- **(3) A data-dependent assertion in the web tests.** `web/src/tests/dataIngestion.test.mjs:190-213`: inside a test that runs only when a local `results/<sample>/consolidated/fungi_bgc_consolidated.json` (or `FUNSUITE_CONSOLIDATED_JSON`) exists (`:64-83`; CI skips it, `ci.yml:76-80`), a branch for `sample_id === 'GCA_014839625.1'` (`:194`) asserts that some gene carries KEGG (`:204`, `'Must have genes with KEGG annotations'`), EggNOG, secreted and membrane annotations (`:206-213`). KEGG reaches a gene only from qualifiers the input GenBank happens to carry (`consolidation/genome_io.py:205-209`), so the assertion tests the local sample's annotation, not the ingestion code; the extraction itself is already unit-tested in Python (`tests/test_consolidation.py:895-910`). Added in `74d6c34`, never changed.

## Task card

**T120 · Make the unit tier independent of the host and of the local sample** — S · spec — · depends T99, T84, T60

Files: `tests/conftest.py`, `web/src/tests/dataIngestion.test.mjs`, `tests/fixtures/README.md` (one paragraph on the fixture).

Do:
1. In `_no_host_tool_envs`, clear every variable the package reads that names an asset root, a tool location or a database (the list above, plus `FUNSUITE_PFAM_PATH`, `PFAM_PATH`, `FUNSUITE_BIGSCAPE_MIBIG`), importing the names from the modules that define them where they exist (`bigscape.PFAM_PATH_VARIABLES`, `bigscape.MIBIG_REF_VARIABLE`, `mining.ANTISMASH_DB_DIR_VAR`, `TOOL_ENVS`) and listing the rest once, in one tuple, with a comment. A test that fails when `grep`-able variable names of the form `FUNSUITE_*_DIR` / `*_PATH` read by `src/` are missing from that list (scan the source text), so a new asset root cannot be forgotten. Integration-marked tests keep the host's values, as today.
2. Remove the local `monkeypatch.delenv` calls in `tests/test_bigscape.py` that this makes redundant, only if the tests stay explicit about what they set.
3. `dataIngestion.test.mjs`: keep the schema checks (types and shapes of `kegg`, `eggnog`, `go_terms`, `secreted`, `membrane`: when present they are arrays/booleans of the documented type), and delete the presence assertions that depend on the sample (`genesWithKegg.length > 0` and its EggNOG/secreted/membrane siblings). The Python test already covers the extraction; if a JS-side check of "annotations survive ingestion" is wanted, build a tiny synthetic consolidated report inside the test (mock data belongs to tests, `AGENTS.md`) and assert on that.

Verify:

```bash
conda activate funsuite-bgc-np
PFAM_PATH=/nonexistent FUNSUITE_PFAM_PATH=/nonexistent FUNSUITE_BIGSCAPE_MIBIG=/nonexistent FUNSUITE_MIBIG_DIR=/nonexistent python -m pytest -m "not integration" -q     # same result as without the variables
python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web test
FUNSUITE_CONSOLIDATED_JSON=results/GCA_014839625.1/consolidated/fungi_bgc_consolidated.json npm --prefix web test      # passes with the local sample, and with a sample without KEGG
```

Done when: the unit tier gives the same result with hostile values in every asset-root variable, a new asset-root variable that is not cleared fails a test, and the web ingestion test asserts nothing that only one sample's annotation can satisfy.

Commit: `test: clear every asset-root variable in unit tests; drop the sample-dependent KEGG assertion`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
