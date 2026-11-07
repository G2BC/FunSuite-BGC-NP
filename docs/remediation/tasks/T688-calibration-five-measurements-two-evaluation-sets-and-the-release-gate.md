# T688 · Calibration: the five measurements, the two evaluation sets, and the release gate

**Status:** in progress (branch t688-m3-funvfpred-calibration, off integrate-lanes-2026-11-07; measurements 1, 1b, 2 and **3 done and recorded**: measurement 3 ran on 2026-11-07 (FunVFPred, the retrained forest, on the 206 A. fumigatus mammalian-host PHI-base proteins, 522 s at 3 CPUs, training overlap declared per protein) and **no threshold reaches the bar, the cap stands (E5)**; the harness of 4 and 5 is built and tested; **4 and 5 wait for the user's compute approval of the 3 to 6 genomes**. Verified: ruff 0; unit tier 12,737 passed and 4 failed on the first full run (the 2 order-dependent ctrl-c tests of tests/test_starbase_batch.py, which pass alone, and 2 tests that read the overlap table / the planted PHI-base tree, fixed: all 705 of the 11 affected files then pass); policies 1.44.0 (1.43.0 is T736's, a sibling branch); five mutants of the record, the policies and the call threshold each caught; the nine web test files that read the docs and policies pass (1,227 passed, 0 failed); unverified: a browser render (nothing in web/ changed), the Linux host)

**Feature:** BGC Annotate (Step 2) · virulence submodule · benchmark (the T282 pattern)

Fixes the numbers that T679–T683 leave as starting values, and states what may not ship until they exist.

## Why this card exists

Every threshold in the E-track is currently a borrowed value. The project's rule 3 requires a threshold to be a
named constant with the measurement that produced it, and the review is explicit that nothing should decide a
role until these are measured (`effector_review.md` §11.3).

## Evidence available for the measurements

- Plant track positives: the Pezizomycotina effector set, **151 proteins over 33 species** (611 interactions).
- Animal track positives: the mammalian-host Pezizomycotina slice, **372 interactions over 258 distinct
  proteins** in 13 species, **182** with `reduced virulence` or `loss of pathogenicity`.
- Negatives, both tracks: `unaffected pathogenicity` — **2,602 interactions** within Pezizomycotina; for
  *A. fumigatus* specifically, **84 interactions over 67 distinct proteins**.
- *A. fumigatus* total slice: **301 interactions over 208 distinct proteins**.
- The genome budget is 3–6 genomes (the project's recorded calibration budget).

## Task

1. **Measurement 1 — PHI-base transfer thresholds.** Identity, coverage and bitscore floors at which a
   `phi_hit` earns E2 versus E3, measured **separately** for plant-track and animal-track references and
   **separately** for within-genus and cross-genus transfer. This is the backbone of both tracks and the only
   defensible machinery on the animal track, so it is the first measurement and the one the others depend on.
2. **Measurement 2 — EffectorP 3.0 precision at fixed recall on held-out species.** Positives: the PHI-base
   effector-labelled Pezizomycotina proteins. Negatives: `unaffected pathogenicity` proteins. Report **MCC and
   PR-AUC, never accuracy**, and declare per protein whether it is in EffectorP's training set.
3. **Measurement 3 — FunVFPred on *A. fumigatus***, against the 208 distinct proteins as positives and the 67
   tested negatives, before it may emit anything above E5 (T683 item 4).
4. **Measurement 4 — the secretome recall penalty on the project's own data**: how many PHI-base reference
   proteins in the benchmark genomes fail FunSuite's secretome gate. The literature value is 8–16 %; FunSuite
   records its own.
5. **Measurement 5 — the false-positive load at the chosen thresholds**, as candidates per megabase, so a user
   can see the cost of the setting.

   *(The Foldseek reference-set coverage measurement is deferred to the later 3D-resources package with T684.)*
6. **Leakage control**, as for the existing gold set (§5 rule 5): benchmark accessions and their ≥ 95 %
   identity neighbours (a DIAMOND self-search) are removed from the searched reference partitions, so no gene
   is scored against itself. For the classifiers, training overlap cannot be removed and is therefore
   **declared per protein** and reported as a separate stratum.
7. Each result is written into `TOOL_DEFAULTS` or `annotation_policies.yaml` as a named constant carrying the
   measurement that produced it and the date, and into a benchmark report under `docs/benchmarks/`.

## Release gate

The annotators may emit evidence rows from first release. **`association: supported` may not be set, and no
classifier may rise above its starting cap, until measurements 1 and 2 exist** (plant track) and **1 and 3
exist** (animal track). Measurement 4 must exist before the secretion gate is allowed to lower any level.

## Files

`tests/benchmark/` (the harness), `docs/benchmarks/virulence_calibration.md`,
`src/funsuite_bgc_np/defaults.py`, `src/funsuite_bgc_np/resources/annotation_policies.yaml`,
`docs/bgc_annotate.md`.

## Acceptance

The five measurements are run and recorded with their dates; every threshold the E-track uses traces to one of
them; the release gate is enforced by a test that fails if `association: supported` can be set while the
required constants are still at their starting values.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T678 is board **T688**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

**Decision 79, T677 D3 = B (the user, against the recommendation: "Allow > E4 once calibrated").** A classifier row starts at its cap (EffectorP 3.0 E4, FunVFPred E5) and reconciliation raises it, with no further decision, to the level T688's measured constants give for that classifier and host track once they exist; until they exist the starting cap holds, and T688's release-gate test enforces that. A classifier still never sets a role (P3), and nothing on the virulence axis touches the role (D1). This card is where those constants come from: record, for each classifier and host track, the level the measurement supports and the rule that maps a measurement to a level.

Measurements 1 to 4 run on PHI-base's own proteins and need no genome. Measurement 5 (candidates per megabase) needs the 3 to 6 genomes of the calibration budget: share them with T441's held-out benchmark and ask the user before running it (compute).

## Decided

Nothing was asked of the user. The choices below were taken in the build, within the card and the board import; each is a place the orchestrator or the user can overturn, and **T716** holds the three that are the user's.

* **The unit of measurement 1** is a query protein of PHI-base (Pezizomycotina, positive when one interaction on the track's host kingdom shows a virulence phenotype, negative when all are tested negatives), the hit's claims on the same host kingdom, and the strata (host track x phenotype class x relation of the pathogens, with the near-identical hits measured apart).
* **The rule searches the identity floor only** (coverage 0.50 and no bit score floor are the search's own; they are measured, not searched), after the first run showed that a search of the three floors picks the point where noise passes the bar.
* **The targets are E3 0.75 and E2 0.85 on the Wilson lower bound, with the track's prior as a floor on the bar** (T716: the first run's 0.80 / 0.90 and the prior term).
* **A classifier whose measurement confirms the cap gets a constant at the cap** (`{level: E4}`), so that "measured, and the cap stands" is a recorded state the gate can require.
* **The default mode of EffectorP** is the one measured and kept (the fungal mode is in the record for comparison, T710 item 2).

## Outcome

**Built.** `bgc_annotate/virulence_calibration.py` (statistics, the rules, the layout of the records, the release-gate checks), `tests/benchmark/virulence_calibration.py` (`m1` to `m5`), the records
`resources/virulence/phibase_transfer_calibration.json` and `effectorp_calibration.json`, the constants (`TOOL_DEFAULTS["bgc_annotate"]["phibase"]["floors"]` replaces the five flat floors; `PhibaseRules` and `level_hint`
read it; the rows carry `level_stratum`; policies 1.38.0 record measurements 1 and 2 with the sha256 of their records and EffectorP's constant), `docs/benchmarks/virulence_calibration.md`, `docs/bgc_annotate.md` §32.13,
`docs/data_dictionary.md` §17, `tests/test_virulence_calibration.py` (57 tests) and the updates to the tests of T679, T686 and the two tests that copy the defaults.

**Measured (2026-11-05, DIAMOND 2.2.8 at 3 CPUs, EffectorP 3.0 at 1 CPU a chunk).** Measurement 1 in 24 s, measurement 2 in 54 s (both EffectorP modes). Plant track: E3 from identity 0.30 for a strong phenotype
(precision 0.83 to 0.86 against a prior of 0.64), E2 only for a copy of the query (0.95 on 129 queries) and a reference outside Pezizomycotina; a tested negative is never reliable (it predicts a tested negative for
19 to 60 % of the queries); animal track: no stratum reaches the bar (0.805 prior). EffectorP 3.0: PR-AUC 0.22 against 0.06 on the 91 held-out effectors, MCC 0.25 at its own threshold; 62 of the 153 effectors are
identical or near to its training data and carry a PR-AUC of 0.94; no threshold reaches the bar, **the cap stands (E4)**. Its continuous score is recoverable from what it prints (checked against its table at threshold
0.0 on 250 proteins: largest difference 0.001), so T710 item 1 is not needed for ranking; the fungal mode was run on the same proteins, is slightly better (held-out PR-AUC 0.25 against 0.22) and the cap stands in both (T710 item 2); the training sets come from the public
`EffectorP-3.0-Data` repository and the tool's source tree, declared per protein and not redistributed (T710 item 3).

**The gate.** `supported` can be set under `host_context` plant (1 and 2) and under no other host until measurement 3 exists; a test derives that from the records (supported iff every measurement the host needs has a valid
record), and six mutants of the gate are each caught. Checked on the planted PHI-base tree (13 proteins, real DIAMOND, previous commit against this branch): under `plant` 6 genes were `candidate` and are `supported`; every
gene's role and level are identical in all six runs.

**Corrections to the card's numbers.** A. fumigatus mammalian-host gold: 206 proteins, 159 positive and 47 tested negative (208 and 84 are interactions); plant effectors 153 (the pack's 151); the Pezizomycotina counts are T678's.

**Not done.** Measurement 3 (needs T683's annotator and the gold proteins `m3 --list-gold` writes), 4 and 5 (need genomes: the user's compute decision); the web (T687, nothing in `web/` changed); the second T686 live tree
(Step 0 SSB000003.1) was not re-run because its tables were trimmed. Decisions: T716.

**Commands.** `docs/benchmarks/virulence_calibration.md` §1.


## Outcome of measurement 3 (2026-11-07, branch t688-m3-funvfpred-calibration)

**Run.** `tests/benchmark/virulence_calibration.py m3 --list-gold` wrote the 206 PHI-base *A. fumigatus* proteins with a mammalian-host phenotype (159 positive, 47 tested negative; the card's 208 and 67/84 count interactions, report §5); `funsuite funvfpred --fasta --training-overlap all --cpus 3`
(the retrained forest `55624b288a90...`, MIT) scored them in 522 s and declared each protein's overlap with the authors' 1,232 *Candida* proteins (0 identical or near, 41 homologous, 165 none); `m3 --scores --overlap --run --write-record` wrote `resources/virulence/funvfpred_calibration.json`
(sha256 `b48e2d4f...`). No other download; the sequences are the installed PHI-base asset's.

**Policies version.** The policies are now 1.44.0: 1.43.0 is T736's (branch t527-t436-t730-t736-small-follow-ups, a sibling off the same base), so this branch skips it to integrate without a clash; the notes of 1.43.0 are in that branch's header comment.

**Found.** PR-AUC 0.797 against a baseline of 0.772, **ROC-AUC 0.54**, MCC 0.07 at the forest's own call (P(virulent) > 0.5), precision 0.797 [0.717, 0.858] at recall 0.62, false-positive rate 0.53 (25 of the 47 tested negatives called virulent). The rule of measurement 2
(cap E5, E3 from the score that calls the most true positives among thresholds that call >= 30 proteins with a Wilson lower bound >= `max(0.75, prevalence 0.772)`) finds none: the best lower bound is 0.734 at score 0.52 (118 proteins), under 0.75 as well, so the prior term does not decide it.
**The cap stands**; `policies.P19.classifier_calibration.virulence_prediction.animal` is `{level: E5, min_score: null, measured: 2026-11-07}` (the card's convention: a measurement that confirms the cap is recorded as a constant at the cap, so "measured, and the cap stands" is a state the gate can require).
The paper's own *A. fumigatus* figures (ROC-AUC 0.81, MCC 0.38 on a 73 + 73 set) do not transfer to PHI-base's tested negatives and are not explained here. The realistic-negative evaluation of 1b was not run for this classifier (the card does not ask for it; it could only lower the precision).

**The gate.** With 1, 1b, 2 and 3 recorded (policies 1.43.0) every host's `supported_requires` is met: **`supported` is reachable under `animal`, `both` and `unknown` (the default) as well as `plant`**. It still needs a non-classifier E1-E3 row, which FunVFPred's row never is; on the animal partition of PHI-base no `phi_hit` reaches E3,
so under `--host-context animal` only a curated `virulence_family` can make a gene `supported`, and under `both`/`unknown` a near-identical plant-partition hit can too. No classifier rises, no gene's role, level, class or EC changes. The lever to keep the default closed is `supported_requires.unknown` (the PI's call).

**Not done.** Measurements 4 and 5 (they need the 3 to 6 genomes of the calibration budget: the user's compute decision).

**The user's decision on the gate (2026-11-07, board decision 83).** Asked whether the default `unknown` host context should open with measurement 3 recorded (the alternative kept it at `candidate` through `supported_requires.unknown`), the user answered "Open for every host": the gate opens as designed, and the convention of measurements 1 and 2 (a confirmed cap recorded as a constant at the cap) stands.
