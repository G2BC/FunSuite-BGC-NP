# T150 · Step 2's antiSMASH harvest mixes the full-record and the region GenBanks, so A/AT domain coordinates are region-relative and depend on file order (found in T115)

Phase 4 · effort S · depends on: T115 (same function, `AntiSmashHarvester.harvest_domains`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-09-30, after T115)

`AntiSmashHarvester.harvest_domains` (`src/funsuite_bgc_np/step2_structure_predictor.py`) reads `*genomic.gbk` when one exists, else **every** `*.gbk` of the antiSMASH directory, and stores each `aSDomain` by its `domain_id` (`gbk_domains[did] = {...}`), so the file read last wins. A real antiSMASH output directory holds the record GenBank (`NC_007199.1.gbk`, scaffold coordinates) and one GenBank per region (`NC_007199.1.region004.gbk`, coordinates relative to the region), and both carry the same domain ids.

Verified on the demo copy of NC_007199.1 (`~/funsuite-demo/results-full/NC_007199.1/antismash/`, read-only): 14 of the 14 `aSDomain` ids of `region004` are also in the record GenBank, with different coordinates, e.g. `nrpspksdomains_AFUA_6G09590_PKS_ER.1` is `2336478..2337011` in `NC_007199.1.gbk` and `26941..27474` in `region004`. The Step 2 report of that sample (`structures/step2_predictions.json`, BGC_007 at `2273973..2410042`) carries the A domains at `31950..33117`, `48317..49551`, `45186..46366`: region-relative, where the data contract says 1-based inclusive coordinates on the scaffold. The same values come out of the base and of the T115 branch, so this is not a T115 effect. Which file wins depends on the order the file system lists them, so another machine may give absolute values.

Consequences to check: `ADomainFeature.start/end` in `step2_predictions.json` and the web domain table; `stachelhaus_nn_predictions.tsv` (`start`, `end`); `_extract_subsequence(gene, start, end)`, which reads a slice of the gene with these numbers when the domain has no translation; the order of the domains within a gene (all of a gene's domains come from the same file, so the order is right, but nothing guarantees it).

## Task card

**T150 · One coordinate system for the harvested domains** — S · spec — · depends T115

Files: `src/funsuite_bgc_np/step2_structure_predictor.py`, `tests/test_step2.py`, `docs/step_02_structure_prediction.md`, `docs/data_dictionary.md` (only the wording of `ADomainFeature.start/end`, if it changes).

Do:
1. Pick the rule and say why, from what the two kinds of file give: read only the record-level GenBank(s) (scaffold coordinates) and use the region files for nothing in the harvest, or convert a region file's coordinates with its `Orig. start` (`antismash_region_span` already reads it). Either way the result may not depend on the order of `glob`.
2. Keep T115's behaviour: a file that cannot be read is recorded in `AntiSmashHarvest.problems`, never dropped silently.
3. Tests: a directory with both kinds of file gives scaffold coordinates whatever order they are read in (patch `Path.glob` to reverse it); the harvest of a directory with only region files is unchanged or converted, as decided; the real fixture of `tests/fixtures/antismash/` still parses.
4. Live check on a scratch copy of the NC_007199.1 sample (never the user's results): BGC_007's A domains fall inside `2273973..2410042`.

Verify: the tests above; the live check; `ruff check src workflow tests`; `python -m pytest -m "not integration" -q`.

Done when: every `start`/`end` of a harvested domain is a 1-based inclusive scaffold coordinate, in any file order.

Commit: `fix(step2): harvested A/AT domains carry scaffold coordinates whatever order the antiSMASH files are read in`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
