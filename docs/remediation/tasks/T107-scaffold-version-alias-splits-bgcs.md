# T107 · A versioned/unversioned scaffold alias puts one locus into two BGCs (found in T90, T77)

Phase 4 · effort S · depends on: T100 (`consolidation/etl.py` signatures), T64 · spec: —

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

- `consolidation/genome_io.py:580-582` keys every GenBank record twice, `records[rec.id]` and `records[rec.id.split(".")[0]]` (added in `643ee80` so lookups by the unversioned name work; the same aliasing repeats in the GenBank export at `:704-708`). `consolidation/etl.py:191-192` (and `:472`, the `mibig_blast_sample` route) then builds `known_scaffolds = set(assembly_recs.keys())`, aliases included.
- `consolidation/ontology.py:173-188` `standardize_scaffold_name(scaffold, known_scaffolds)` returns the name unchanged as soon as `clean in known_scaffolds` (`:179-180`) and only tries the stem match afterwards. With the alias in the set, FunBGCeX's unversioned `NC_007198` (from `parsers/funbgcex.py:67`) is "known" and stays unversioned, while antiSMASH's `NC_007198.1` (`parsers/antismash.py:115`) stays versioned.
- The merger groups candidates by the exact string (`consolidation/merger.py:80`, `by_scaffold[bgc.scaffold]`), so the same locus reported by both tools is two consolidated BGCs on two "scaffolds"; the distance-0 BiG-SCAPE pairs between them are the visible symptom. The T77 nearest-captain lookup skips a captain whose contig differs (`consolidation/consolidator.py:211`, `if captain.contig != scaffold: continue`); in the Af293 review of T90 only 4 of 61 BGCs got a nearest captain (a figure from that session's notes, not re-measured here).
- The unit test hides it: `tests/test_consolidation.py:397-401` passes a `known` set without aliases (`{"NC_007194.1", "NC_007195.1"}`), which is not what `load_or_synthesize_genome_records` returns for a versioned GenBank.

## Task card

**T107 · One canonical scaffold name: the assembly's own record id** — S · spec — · depends T100 (run after it: `etl.py`)

Files: `src/funsuite_bgc_np/consolidation/etl.py` (`consolidate_sample` and `mibig_blast_sample`: how `known_scaffolds` is built), `src/funsuite_bgc_np/consolidation/ontology.py`, `src/funsuite_bgc_np/consolidation/genome_io.py` (the alias keys stay for lookups, but must not be mistaken for scaffold names), `tests/test_consolidation.py`, `docs/step_01_bgc_mining.md`.

Do:
1. `known_scaffolds` is the set of the assembly's **record ids** (`{rec.id for rec in the loaded records}`), never the lookup dict's keys. `standardize_scaffold_name` then resolves `NC_007198` to `NC_007198.1` for every parser (antiSMASH `:115` and `:304`, FunBGCeX `:67`, CASSIS, f-BGM, SMIPS, icsBGC, CoreFinder, starfish: grep `standardize_scaffold_name`). An assembly whose record ids carry no dot (`scaffold_1`) behaves as before.
2. Keep the unversioned alias only where a lookup needs it (`records.get(...)`), and say so in a comment at each of the three alias sites.
3. Invariant, in code and test: after `extract_predictions`, no two raw BGCs of one assembly record carry different spellings of it.
4. Tests: a FunBGCeX candidate on `NC_007198` and an antiSMASH region on `NC_007198.1` over the same span merge into one consolidated BGC; the nearest-captain lookup finds a captain on `NC_007198.1` for a BGC that came from an unversioned name; rewrite the masking test so its `known` set is built the way production builds it (from real `load_or_synthesize_genome_records` output, alias keys included).

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_consolidation.py tests/test_consolidator.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
# live, in a scratch copy: FunBGCeX and antiSMASH on the same versioned chromosome give one BGC per locus
S="$(mktemp -d)" && funsuite mine data/genomes/NC_007194.1 --tools antismash,funbgcex --output-dir "$S/results" --log-dir "$S/logs"
jq '[.bgcs[].scaffold] | unique' "$S/results/NC_007194.1/consolidated/fungi_bgc_consolidated.json"      # only versioned names
jq '[.bgcs[] | [.scaffold, .max_start, .max_end]] | group_by(.) | map(select(length > 1)) | length' "$S/results/NC_007194.1/consolidated/fungi_bgc_consolidated.json"   # 0
```

Done when: every scaffold name in a consolidated report is a record id of the assembly, a locus found by tools that spell the record differently is one BGC, and the test builds its `known_scaffolds` as production does.

Commit: `fix(consolidation): resolve scaffold aliases to the assembly's record ids`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
