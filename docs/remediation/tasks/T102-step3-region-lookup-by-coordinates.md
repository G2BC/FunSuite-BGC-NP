# T102 · Step 3: find each BGC's region GenBank by its coordinates

Phase 4 · effort S · depends on: T51 · spec: — (found in T51)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Task card

**T102 · Step 3 region lookup by coordinates** — S · found in T51 · depends T51.

Step 3 hands BGC-MAC and CHAMOIS the regional GenBank file of each BGC through `Step3ChemicalClassifier._find_bgc_genbank(sample_dir, bgc_id)`. It only has the BGC id: `clusters/<id>.gbk`, else a file whose name holds the id, else a file of `antismash/` whose name holds the scaffold (the id's last `_` field). Before T51 that last glob returned its first match, so on a scaffold with several antiSMASH regions every BGC of the scaffold got the same region (on GCA_014839625.1: BGC_015/016 on WIWV01000005.1, BGC_018/019 on WIWV01000053.1, BGC_020/021 on WIWV01000006.1, 6 of 30 BGCs). T51 made the glob refuse more than one match, so those BGCs now get no BGC-MAC and no CHAMOIS value and a warning ("... or several candidates for its scaffold"). A BGC on a scaffold with one region still gets that region even when it does not overlap it (e.g. a FunBGCeX-only BGC elsewhere on the scaffold).

Step 2 solved the same problem with `locate_antismash_region(bgc, antismash_dir)` (`step2_structure_predictor.py`): the region named by the BGC's antiSMASH evidence (`original_id` = `regionNNN`, `Orig.` span overlapping the BGC), else the region of the scaffold whose `Orig.` span overlaps the BGC the most, never a first match.

To do: give Step 3 the `ConsolidatedBGC` of every record (the Step 1 report `consolidated/fungi_bgc_consolidated.json` of the sample, or the consolidated/with-structures input itself) and look the region up with `locate_antismash_region`; keep `clusters/<id>.gbk` first; a BGC without a consolidated record keeps the id-based lookup without the scaffold glob. The warnings name the reason (no region overlaps, no antiSMASH evidence, no consolidated record). Both BGC-MAC and CHAMOIS use the one lookup.

Files: `src/funsuite_bgc_np/step3_chemical_classifier.py`, `src/funsuite_bgc_np/step2_structure_predictor.py` (only if `locate_antismash_region` moves to a shared module), `tests/test_step3.py`, `tests/test_chamois.py` (`TestStep3.test_a_scaffold_with_several_regions_is_ambiguous`), `tests/test_bgc_mac_map.py` (the Step 3 batch test), `docs/step_03_chemical_classification.md` (§2.6, §2.7 "Region lookup").

Verify: `python -m pytest tests/test_step3.py tests/test_chamois.py tests/test_bgc_mac_map.py -q`; `python -m pytest -m "not integration" -q`; `funsuite classify <copy of results/GCA_014839625.1> --skip-bgc-mac --skip-npclassifier --skip-classyfire` with `FUNSUITE_CHAMOIS_ENV` set: all 30 BGCs get a region (the 6 above each their own), and each BGC's `chamois.genbank_file` is the region its coordinates overlap.

Commit: `fix(step3): locate each BGC's region by its coordinates`.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
