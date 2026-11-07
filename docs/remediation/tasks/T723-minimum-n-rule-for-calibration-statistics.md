# T723 · The minimum-n rule for calibration statistics, in one place (T460, split from T441 part (a))

**Status:** done (branch t731-t737-t723-holdout-kcb-own-strain-min-n, the `T723` commit; the number is the user's, 30 for every stage, provisional, board decision 83 of 2026-11-07; verified by `tests/test_minimum_n.py` and the neighbouring suites; `curated_holdout.Interval.text()` and the TCDB / GPI / resistance harnesses are deliberately left for T441 part (b))

**Feature:** Validation (calibration reporting)

Python, tests · effort S · depends on: nothing (T441 part (a), the hold-out mode, is done and does not need it) · spec: `docs/remediation/development_plan_2026-10-27.md` section 7, "Q8, T441" ("each stage has a statistic and a minimum n; below it the report prints 'not assessed at this depth', never a number")

## Why

T441's design (decision 56, Q8) asks every calibration statistic to carry a minimum number of items, and a cell with fewer prints "not assessed at this depth", never a rate or an
interval. T460 was never carded; `bgc_annotate/ec_calibration.py` says it outright ("T441 builds the held-out sets and T460 sets the minimum number of items a cell needs; neither is
built") and takes `min_n` as a REQUIRED argument for that reason. The held-out runs of T441 part (b) cannot be reported until the rule exists, because a leave-own-genus-out cell of 3
genes would otherwise print a precision of 1.00.

## What a read of the code found (2026-11-07, base `origin/main` 6ab59956)

| Site | Its own minimum n | Prints a statistic below it? | Moves a recorded number if pointed at the rule? |
| --- | --- | --- | --- |
| `bgc_annotate/ec_calibration.py` `calibrate()` / `sweep()` | `min_n` argument, required, no default; a cell below it is `{"status": "not_assessed", "n", "reason"}` | no: the cell has no number, but also no fixed wording | no recorded number exists yet (it measures nothing by itself) |
| `bgc_annotate/virulence_calibration.py` `MIN_QUERIES = 30` (also `criterion.min_queries` of the records `resources/virulence/*_calibration.json`) | 30 queries called, a SELECTION criterion for a floor, not a printed cell | no | no, if the rule's value for that stage is 30 (the records keep `min_queries: 30`) |
| `bgc_annotate/curated_holdout.py` `Interval.text()`, `wilson()` | none: a rate and a Wilson interval for any n >= 1, `n/a (0 clusters)` for 0 | YES: `1/1 = 1.00 [0.21, 1.00]`. `s2_claim_check()` writes that text into `holdout.json` | YES: T607's recorded text on Af293 (a handful of clusters per cell) would become "not assessed at this depth"; leave it for the card that re-runs T607 on the held-out genomes |
| `bgc_annotate/tcdb_calibration.py`, `gpi_proxy.py`, `resistance_calibration.py` | none (precision and recall at a chosen point; GPI uses a Wilson interval and a PPV floor) | yes (a PPV on any n) | list only |

## Task

1. **One module, `src/funsuite_bgc_np/minimum_n.py`** (pure): `minimum_for(stage)` reading one table of `TOOL_DEFAULTS` (a new `calibration_min_n` section in `FIXED_SECTIONS`:
   a `default` and per-stage overrides; `version`), `NOT_ASSESSED_AT_DEPTH = "not assessed at this depth"`, a small `cell(n, minimum, ...)` that returns either the statistic or
   `{"status": "not_assessed", "n", "min_n", "text": NOT_ASSESSED_AT_DEPTH, "reason": ...}`, and `text_of(statistic_text, n, minimum)` for a printed statistic.
2. **`ec_calibration.calibrate()` / `sweep()`** take `min_n=None` and read the rule (stage `ec_consensus`); a cell below it carries `text: "not assessed at this depth"`.
3. **`virulence_calibration.MIN_QUERIES`** reads the rule (stage `virulence_floor`) **only if its value stays 30**, so no record moves (`tests/test_virulence_calibration.py` keeps the records equal).
4. Do NOT touch `curated_holdout.Interval.text()` or the GPI / TCDB / resistance harnesses here; name them in the Outcome for the card that runs them on the held-out genomes (T441 part (b)).
5. Docs: `docs/bgc_annotate.md` (the calibration paragraph that quotes `ec_calibration`), the data dictionary only if a record gains a field, `CLAUDE.md` one sentence.

## Decision needed (the PI, or the user)

**The number.** No document fixes a minimum n. T688 used 30 queries as a floor-selection criterion (`MIN_QUERIES`); that is the only precedent in the repository. Proposed: `default: 30`
for every stage, `curation_status: proposed`, so a leave-own-genus-out cell of fewer than 30 genes with a reference EC, or fewer than 30 proteins called, prints "not assessed at this depth". The
PI may want a smaller number for the stages whose truth sets are small by construction (a curated cluster is one item) or a larger one for a precision claim (a Wilson interval at n = 30 is
about +-0.15 wide at 0.9). Do not guess: record the number the PI gives.

## Acceptance

- A report cell under its minimum n prints "not assessed at this depth" (unit test over `ec_calibration.calibrate`, with the cell's `n` and the minimum in it), and a cell at the minimum prints its numbers.
- `minimum_for` of an unknown stage raises (never a silent default); the table is in `defaults.py`, `FIXED_SECTIONS` and the docs; `ruff check src workflow tests` 0.
- The virulence records are byte for byte what they were; `python -m pytest -m "not integration" -q` as before.

## Outcome

*2026-11-07.* Built as the Task says. `funsuite_bgc_np/minimum_n.py` (pure) reads the new fixed section `TOOL_DEFAULTS["calibration_min_n"]` (`version` 1, `curation_status` provisional, `default` 30, `stages` `ec_consensus` and `virulence_floor`, `overrides` empty by
decision: one number for every stage): `minimum_for(stage)` (an unknown stage raises `MinimumNError`, a `ValueError`), `check`, `enough`, `not_assessed`, `cell(n, minimum, statistic)` (the statistic is a mapping or a function called only when the cell is assessed, so a cell below the minimum computes no
rate) and `text_of`, with `NOT_ASSESSED_AT_DEPTH = "not assessed at this depth"`. `ec_calibration.calibrate` / `sweep` take `min_n=None` and read stage `ec_consensus`; an assessed cell is byte for byte what it was, a not-assessed one gains `min_n` and `text`. `virulence_calibration.MIN_QUERIES` is
`minimum_for("virulence_floor")`, 30, so the three records of `resources/virulence/*_calibration.json` keep `min_queries: 30` (a test compares them). Docs: `docs/bgc_annotate.md` (the EC-consensus calibration paragraph and the P17 summary line), `CLAUDE.md`, `CHANGELOG.md`; no data record gained a field.

**Left, as the Task says (item 4), for the card that runs them on the held-out genomes (T441 part (b)):** `curated_holdout.Interval.text()` / `wilson()` (T607's `holdout.json` prints `1/1 = 1.00 [0.21, 1.00]` for any n >= 1: pointing it here changes recorded text), `tcdb_calibration.py` and `gpi_proxy.py` (a PPV on any n), `resistance_calibration.py` (precision and recall at a chosen point).

