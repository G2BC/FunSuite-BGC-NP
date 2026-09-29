# T110 · Stachelhaus-NN: ties are broken by row order without a trace, and the table's checksum is not in Step 2's output (found in T72)

Phase 4 · effort S · depends on: T72, T68 · spec: —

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

- `StachelhausNearestNeighbour` (`step2_structure_predictor.py:564-632`): an exact code match returns the first row that matches (`:612-615`); near matches keep the best with `if sim > best.get(sub, -1.0)` and a stable sort (`:625`, `:629`), so among substrates with the same similarity the first one in table order wins. The reference table has 88 codes that map to several substrates, so ties are not hypothetical. The winner depends on the row order of the downloaded table, and nothing in the output says a tie was broken.
- The table is pinned by sha256 (`:471`), verified by the pre-flight (`:515`) and by setup (`setup_tools.py:1217`, `:1258`), but the sha256 is not written into a Step 2 report: `metadata` of the report (`:3258-3295`, a free `dict[str, Any]` in `Step2StructureReport`, `models.py:378`) has `tools` with only the FunSuite `__version__` (`:718-722`), and the per-domain record holds only `stachelhaus_code` (`:353`, `:412`, `:1121`). A report cannot say which table produced it.
- The matcher is FunSuite's own heuristic (`funsuite-heuristic:stachelhaus-nn`, T13/T68), so a tie rule is FunSuite's to define; it has to be visible.

## Task card

**T110 · Record ties and the reference table's identity** — S · spec — · depends T72, T68

Files: `src/funsuite_bgc_np/step2_structure_predictor.py`, `tests/test_step2.py`, `docs/step_02_structure_prediction.md`, and only if a typed field is added: `src/funsuite_bgc_np/consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs` (change all of them together).

Do:
1. The matcher returns, besides its choice, every substrate tied at the best similarity (and every substrate of an exact code with several rows). The choice stays deterministic (document the rule: table order of the checksum-verified table) and the per-domain record gets `stachelhaus_ties` (the tied substrates, empty when unique) so a consumer can see that the call was ambiguous. No probability or confidence is invented for it.
2. The Step 2 report's `metadata.tools` gains the reference table's identity: the pinned `sha256`, the row count, the source (the pinned MASPR commit and URL from `setup_tools.py`), read from the same constants the pre-flight checks, plus the number of calls that had a tie. Use the existing free `metadata` dict; add typed fields only if a view needs them, then in all three contract places.
3. `docs/step_02_structure_prediction.md`: the tie rule, the new fields, how to read `stachelhaus_ties`.
4. Tests: a code that ties two substrates yields both in `stachelhaus_ties` and the first in the choice; a unique code yields none; the metadata carries the sha256 the pre-flight verified (patch `tool_assets.third_party_dir`, as the other Step 2 tests do).

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_step2.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
S="$(mktemp -d)" && cp -R results/GCA_014839625.1 "$S/"
funsuite structure "$S/GCA_014839625.1" --log-dir "$S/logs"        # needs FUNSUITE_RAICHU_ENV (funsuite setup --tools raichu)
jq '.metadata.tools' "$S/GCA_014839625.1/structures/step2_predictions.json"
```

Done when: a Step 2 report names the reference table it used (sha256, rows, source), an ambiguous call lists its tied substrates, and the docs state the tie rule.

Commit: `feat(step2): record Stachelhaus-NN ties and the reference table's checksum`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
