# T194 · MASPR: answer a whole sample in ONE driver process (the window retry as data the driver evaluates), not two (found in T190)

**Status:** done (t194-maspr-one-driver-process-per-sample, one commit off t215-web-gcf-drawer-takes-focus-from-the-keyboard `7359577`, unpushed; queued by the user on 2026-10-07 ("include T194 in the to do queue"). Verified: real A/B against the T190 driver (a `git archive` of `7359577`, `__file__` asserted) on the demo NC_007199.1 and GCF_000585535.1 with their antiSMASH files, `funsuite maspr` and `funsuite structure --engine maspr`, two rounds each: every output JSON identical field by field (214, 222, 512, 1,707 fields), driver processes 2 -> 1, wall time 14.3/12.1 s -> 11.5/9.1 s (peak RSS 5.5-5.9 GB either way), no port open in 554 watcher samples; `tests/test_maspr_real.py` 2 passed on the real model; unit tier 2941 passed (base 2926), `ruff check src workflow tests` 0, `snakefmt --check` clean, `snakemake -n` ok, `npm --prefix web test` 701 pass + 17 skip (as at the base). Not verified: a cold page cache (`purge` needs root; T190 measured ~40 s for the first model load), linux-x86-64, CUDA, a web job (the web runner never runs this engine)).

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

## Outcome

**What changed.** A sample takes one driver process (none when nothing is missing). `MasprRunner.prepare` builds a plan of `MasprQuery(sequence, expect, then)`: per gene with a protein, the protein, the number of A domains Step 2 isolated in it, and the window (or own slice) of each of those domains as follow-up queries; per gene with no protein, the domains' own slices outright. The request (format version 2, `PROTOCOL_VERSION` in `maspr_driver.py`; version 1 is the same rows without follow-ups) gives each such query `expect` and `then`; `maspr_driver.run_batch` asks a follow-up only when the answer to its parent is a refusal or ranks a number of A-domains other than `expect` (`matches`: the one comparison, the same one `MasprRunner._whole_protein_rankings` applies to the answer), writes the follow-up rows right after the parent's and says in the parent's row whether it asked them (`then_asked`). The driver still imports nothing of the package (a test pins that) and still returns upstream's `detail` verbatim; any other exception still ends the batch. `MasprDriver.ask` (new) returns `{sequence: answer}` for what was asked and `read_answers` rejects any row the request did not allow (an answer of another version, a missing `then_asked`, an out-of-order or extra row); `predict_many` stays as the flat batch. The one memory the driver adds is an answer per `(sequence, k)`: a sequence asked twice in one request (overlapping BGCs with different plans, a window that covers its whole protein) goes to upstream once, which is what "each distinct sequence once" meant in T190.

**The two tests cannot disagree silently.** `predict` still decides every call from the answers; a window it wants and the driver skipped is asked in a process of its own, now all of a BGC's missing windows together (before T194 one process each), with a warning in the run log (`MASPR: N sequence(s) were not in the prepared batch ...`). The unit tests run the REAL driver loop against the runner's rule (`FakeMasprClient` calls `run_batch` over a stand-in route) for a refusal, no ranking, one, exactly the expected number and one too many, and a test with a driver that never asks follow-ups proves the fallback. On the two real samples the warning never fired (none of the 8 T194 run logs) and the sequences asked equal the T190 driver's, round by round (6 proteins + 1 window and 14 + 13).

**Alternatives still rejected** (as the card says): asking every window up front costs one ESM-2 forward per matched domain (NC_007199.1: 8 of 9 windows would have been asked for nothing; GCF_000585535.1: 3 of 16), and a worker that lives between two requests is a server without a port.

**Docs.** `docs/step_02_structure_prediction.md` §4.3 items 3, 7 (note) and 8 (the A/B table) and the `funsuite maspr` paragraph, `README.md` (tool table), `CLAUDE.md` (the `FUNSUITE_MASPR_ENV` bullet), `config/README.md` (`step2.engine: maspr`), the `--timeout-min` help of `funsuite maspr`. `docs/third_party_licenses.md` and `NOTICE` stay accurate (the run mode they describe, a batch driver that imports `maspr_server.py` and calls its route function, is unchanged); the `funsuite-maspr` spec is untouched, so no rebuild.

**Run it** (real data, from a scratch directory so `logs/` does not land in the checkout):

```bash
cd "$(mktemp -d)" && RESULTS=$(mktemp -d)
mkdir -p "$RESULTS/NC_007199.1/consolidated" "$RESULTS/NC_007199.1/antismash"
D=~/funsuite-demo/results/NC_007199.1
cp "$D/consolidated/fungi_bgc_consolidated.json" "$RESULTS/NC_007199.1/consolidated/"
cp "$D"/antismash/*.gbk "$D"/antismash/*.json "$RESULTS/NC_007199.1/antismash/"
funsuite maspr "$RESULTS/NC_007199.1/consolidated/fungi_bgc_consolidated.json" --output "$RESULTS/maspr.json"
funsuite structure --engine maspr "$RESULTS/NC_007199.1/consolidated/fungi_bgc_consolidated.json" --output "$RESULTS/structures-maspr/step2_predictions.json"
```

The run log (`structures/logs/run-*/`) shows one `[maspr driver]` process: `MASPR n/N expected E: asking F follow-up(s)` or `... not needed` per gene, then `MASPR: C upstream call(s), S follow-up(s) not needed`.
