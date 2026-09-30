# T121 · The SMIPS InterProScan 6 fixtures are git-ignored, so three unit tests fail on a fresh checkout (found in T61, T65)

Phase 4 · effort S · depends on: T80, T65 (licence analysis and `NOTICE`), T60 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

**Status: done (branch `t121-smips-fixture-tests-integration`, 2026-09-30): option C; the board row in `docs/remediation/README.md` records what was verified.** Decided (decision 20, 2026-09-30): option C. The user answered "Accept all recommendations", so this card runs option C only (mark the three tests integration). The decision is recorded in `docs/remediation/README.md` (Decisions list, number 20); the unchosen options' work items were removed from this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why this card exists (state on 2026-09-29, tip `322d859`)

- `git ls-files tests/fixtures/smips/interproscan6` lists three files: `NC_007199.1_smips_anchors.txt`, `NC_007199.1_smips_runs.json` and `README.md` (last touched by `6ccaa0a`). Five more files the tests read exist only in the main checkout because `.gitignore` ignores them: `annotation.tsv` and `proteins.fasta.tsv` (`.gitignore:71`, `*.tsv`), the two `proteins.fasta.tsv.anchor_*.csv` (`:72`, `*.csv`) and `smips.log` (`:102`, `*.log`). The parent `tests/fixtures/smips/` files of the same types *are* tracked (force-added, as `tests/fixtures/README.md:30` requires); the `interproscan6/` ones never were.
- Unit-tier tests that read them, so CI (`ci.yml:42`, `-m "not integration"`) fails on a fresh checkout: `tests/test_cassis.py:2352` `test_fixture_anchor_types_match_the_reference_transliteration` (through `_fixture_dirs()`, `:2321-2322`, which includes `SMIPS_IPS6_FIXTURES`), `tests/test_cassis.py:2381` `test_real_interproscan6_output_is_the_layout_smips_pl_reads` (reads `proteins.fasta.tsv`, asserts 202 rows, 15 columns and the set `PROSITE patterns / SUPERFAMILY / Pfam / SMART / NCBIFAM`), and `tests/test_consolidation.py:2444` `TestSMIPSParser::test_reads_the_real_interproscan6_run`. `tests/test_cassis.py:2326` `test_real_smips_pl_reproduces_the_fixture_tables` is integration and would fail too. A skip outside `integration` fails the run (`tests/conftest.py`), so there is no quiet way out.
- The files: `proteins.fasta.tsv` is the InterProScan 6 TSV reduced to the 33 proteins carrying an anchor domain (202 of 4076 rows; by column 4: Pfam 75, SUPERFAMILY 74, PROSITE patterns 25, SMART 15, NCBIFAM 13; `tests/fixtures/smips/interproscan6/README.md`), 36 KB; the two CSVs are `smips.pl`'s tables of the full run (9 KB and 7 KB); `annotation.tsv` 53 KB; `smips.log` 3 KB.
- Licence: `docs/third_party_licenses.md:128` already records the problem: "git-ignored and untracked, so the three unit tests fail on a fresh checkout (known; T65 left that alone); tracking them would ship a full InterProScan output with PROSITE (CC BY-NC-ND 4.0) and SMART matches, so read those terms first" (SMART data is "free to academics, but not commercial users", `:192`). The parent `smips/` fixture already ships 3 PROSITE and 2 SMART match rows (`:127`), accepted there as "small analysis results, not the member databases themselves". Note that the row calls the files "a full InterProScan output" and that is wrong: the tracked-to-be TSV is the 202-row subset. `smips.pl` reads Pfam, SUPERFAMILY, PROSITE patterns, SMART and NCBIfam signatures (`cassis.py:48-51,306-325`); whether its anchor calls depend on the PROSITE/SMART rows is **not known** and decides whether a fixture without them can reproduce the same tables.

## Decision (user, 2026-09-30)

**Option C: mark the three tests `integration`** (decision 20; the card's recommendation, taken as written). The unit-tier tests that read the untracked `tests/fixtures/smips/interproscan6/` files become integration tests whose skip reason names those files, like the other real-run tests, and the tracked parent `tests/fixtures/smips/` fixture (real, small) stays the unit-tier coverage of `smips.pl` output. Nothing is redistributed, no PROSITE/SMART licence reading is needed, and CI turns green at once (it is red today on these three tests). Accepted cost: CI no longer pins the InterProScan 6 layout facts (15 columns, the `PROSITE patterns` / `NCBIFAM` names) and the `interproscan6` anchors parse; those stay checked on a host that has the files.

Not chosen: **A** (track the reduced files: 25 PROSITE-pattern and 15 SMART rows would enter the history of an AGPL repository that may be used commercially, which CC BY-NC-ND and SMART's academic-use terms may not allow, and it cannot be undone once pushed) and **B** (regenerate a smaller fixture without PROSITE/SMART rows: an InterProScan 6 run or a real `smips.pl` run plus new provenance, feasible only if `smips.pl`'s anchor calls do not need those signatures). B stays the way back if the coverage is wanted in CI.

This card has no dependency left on an open card (T80, T65 and T60 are done): it can run at any time.

## Task card

**T121 · Fix CI's three failing SMIPS tests: mark them integration** — S · spec — · depends T80, T65, T60

Files: `tests/test_cassis.py` (`_fixture_dirs()` `:2321-2322`, `:2352`, `:2381-2416`), `tests/test_consolidation.py` (`:2444-2468`), `tests/fixtures/smips/interproscan6/README.md` (the "Files" table must say which files are tracked and why), `tests/fixtures/README.md`, `docs/third_party_licenses.md` (`:128`: correct the "full InterProScan output" wording and the outcome). No `NOTICE` change: nothing is redistributed.

Do:
- `@pytest.mark.integration` on the three tests (or `_fixture_dirs()` without `SMIPS_IPS6_FIXTURES` for the unit tier plus a separate integration test for the `interproscan6` directory, so the tracked parent fixture keeps its unit-tier coverage), with a skip message that names the files.
- The fixture README and the licence table say the directory is not tracked on purpose and why (tracking the reduced TSV would ship PROSITE, CC BY-NC-ND 4.0, and SMART match rows in an AGPL repository), and that the tracked parent fixture is the unit-tier coverage.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_cassis.py tests/test_consolidation.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
git status --ignored tests/fixtures/smips | head          # what is still ignored
# the real check, in a fresh clone of the committed branch: an untracked fixture passes locally and fails CI
T="$(mktemp -d)" && git clone -q . "$T/clone" && (cd "$T/clone" && python -m pytest -m "not integration" -q)
```

Done when: `python -m pytest -m "not integration" -q` passes in a fresh clone of the branch, and the README, the fixture README and the licence table say which files are tracked and why.

Commit: `test(smips): make the InterProScan 6 tests independent of untracked fixtures`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
