# T194 · MASPR: answer a whole sample in ONE driver process (the window retry as data the driver evaluates), not two (found in T190)

**Status:** todo

Phase 5 · effort S · depends on: T190 (`maspr_driver.py`, `MasprRunner.prepare`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` and `CLAUDE.md` ("Wrapping external bioinformatics tools") apply to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm (the driver keeps calling upstream's route function and returns its `detail` verbatim); a missing binary/package/weight is a loud preflight failure, never a silent fallback; anything marked *unverified* is measured, never guessed (reproduce on the base first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-06, T190 done)

T190 replaced the `uvicorn` server of MASPR by a batch driver (`src/funsuite_bgc_np/maspr_driver.py`, run with the interpreter of `funsuite-maspr`). The retry of a domain on its own window of the protein depends on the answer to the whole protein (`MasprRunner.predict`: the window is asked only when upstream found another number of A domains than Step 2 isolated), so `MasprRunner.prepare` sends a sample in **two rounds**: every gene's protein in the first driver process and, in a second process, only the windows that the first answers made necessary. Each process imports `maspr_server`, which loads ESM-2 650M and `maspr_model.pt`: the second round costs one more model load. Measured in T190 (darwin/arm64, CPU, 10 cores, weights in the page cache): `funsuite structure --engine maspr` on GCF_000585535.1 took 22.0 s against 9.7 s for the old server (which loaded the model once), `funsuite maspr` on the same sample 21.8 s against 14.1 s, on NC_007199.1 23.3 s against 20.1 s; the first load of a cold cache took about 40 s on this host, so a cold sample pays that twice. The answers are identical (`docs/step_02_structure_prediction.md` §4.3 item 7), so this is only a cost, in an engine that is not the default (`--engine maspr`, `funsuite maspr`). BGC-MAC / BGC-MAP, FunBGCeX and CoreFinder run one process per sample, which is what the user asked MASPR to be like ("encapsulated in the same way as the other third party tools").

Two ways to get one process were weighed in T190 and not taken: asking every window up front costs one ESM-2 forward per domain whose gene already matched (about 1 to 2 s each, more than the load saved on a sample with many matched domains), and a worker that stays alive between two requests is a server in all but its port.

## Task card

**T194 · One driver process per sample: a query may carry the follow-up queries to ask only when its answer does not match** — S · spec —

Files: `src/funsuite_bgc_np/maspr_driver.py`, `src/funsuite_bgc_np/maspr.py` (`MasprDriver.predict_many` or a sibling that takes the plan), `src/funsuite_bgc_np/step2_structure_predictor.py` (`MasprRunner.prepare`, `_whole_protein_rankings`, `_retries`), `tests/test_maspr.py`, `tests/test_step2.py`, `tests/test_maspr_real.py`, `docs/step_02_structure_prediction.md` §4.3, `README.md`, `CLAUDE.md` (the `FUNSUITE_MASPR_ENV` sentence says "at most two processes").

Do:
1. The request gives each gene query an optional list of follow-up queries and the number of rankings it expects (`{"key", "sequence", "k", "expect": 3, "then": [{"key", "sequence", "k"}, ...]}`). The driver asks a follow-up only when the answer to its parent is a refusal or a ranking count other than `expect`, and returns every answer it produced under its key. The only logic in the driver is that one comparison, which `MasprRunner._whole_protein_rankings` already states; the runner remains the one that chooses which slices exist, and its `predict` still decides every call from the answers (a follow-up the driver did not ask is never needed by it). A follow-up the driver skipped and the runner wants anyway (they disagree) is asked alone, as `_query` already does for an unprepared sequence, and a test fails if that ever happens on the real-data fixtures.
2. Group the queries so that a gene shared by overlapping consolidated BGCs is asked once (key by protein, expected count and window set), as `prepare` dedupes by sequence today.
3. Reproduce the T190 A/B on the same samples (`GCF_000585535.1` and the demo `NC_007199.1` with their antiSMASH JSON, the old server path from a `git archive` of `origin/main` `5f18d65`): the answers must stay identical to the server's, the number of driver processes per sample must be 1, and the wall time must be at or under the T190 driver's; report both.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
cd "$(mktemp -d)" && RESULTS=$(mktemp -d) && cp -R ~/funsuite-demo/results/NC_007199.1 "$RESULTS"/
funsuite maspr "$RESULTS/NC_007199.1/consolidated/fungi_bgc_consolidated.json" --output "$RESULTS/maspr.json"
funsuite structure --engine maspr "$RESULTS/NC_007199.1/consolidated/fungi_bgc_consolidated.json" --output "$RESULTS/structures-maspr/step2_predictions.json"
```

Done when: a sample takes one driver process, its predictions equal the server path's and the T190 driver's on real data (counts reported), no port is opened (`lsof -i` while it runs), the driver still imports nothing of the package, and the docs say "one process per sample".

Commit: `perf(maspr): answer a whole sample in one driver process, the window retry as data the driver evaluates`

## Reporting

End with: the `Verify` output (honest, including failures), the before/after table, the docs you updated, the Conventional Commits message, and the `**Status:**` update in this file (never `docs/remediation/README.md`). Do not edit `AGENTS.md`. Never send a licence request, issue or e-mail.
