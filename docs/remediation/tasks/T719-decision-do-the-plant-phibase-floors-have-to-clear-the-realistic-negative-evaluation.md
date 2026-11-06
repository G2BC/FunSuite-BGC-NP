# T719 · Decision: do the plant PHI-base floors have to clear the realistic-negative evaluation too (T716's finding)

**Status:** done (vr-pack-wave11; decided by the user on 2026-11-05, option B, board decision 82; `m1b` re-run 2026-11-06 with `decides` [animal, plant], record sha256 `21cbe081...`, the plant homologue floors removed from `TOOL_DEFAULTS`, tests and docs updated; not run on a real genome: the before/after of a `--host-context plant` run is derived from the rule and checked on the unit fixture)

**Feature:** BGC Annotate (Step 2) · virulence submodule · calibration (T688, T716)

T716's measurement 1b (`docs/benchmarks/virulence_calibration.md` §2b) read measurement 1's strata against 13,402 reviewed Swiss-Prot Fungi proteins outside PHI-base at a positive rate of 0.05. **Measurement 1's plant E3 floors do not hold
there**: precision 0.10 to 0.59 (lower bounds 0.09 to 0.47), and 3,725 of the 13,402 ordinary proteins (27.8 %) reach E3 or better (22 reach E2) under them, so `--host-context plant` would set about a quarter of a proteome
`supported`. They clear measurement 1's bar only against the 0.64 prior of its gold set (a hit to a weak-phenotype reference is right 0.79 of the time against a prior of 0.64). Read against PHI-base's own tested negatives the precision is as low
(0.10 to 0.27), so this does not depend on the negative set. The card T716 was told to keep measurement 1's floors, so nothing was changed.

Options. **A**, keep as is (and word `supported` under `plant` as "a homologue of a PHI-base gene with a virulence phenotype", not as a probability). **B**, let 1b decide the plant track too (`judgement_calls.realistic_evaluation.decides: [animal, plant]`, then
update `TOOL_DEFAULTS["bgc_annotate"]["phibase"]["floors"]` to `adopted_floors_table`): plant keeps only the near-identical floors (strong E2 and E3 at 0.95, weak E3 at 0.95; the genome's own gene or a copy of it), every homologue is E4 and a
`candidate`. **C**, B at a higher rate (0.10 earns plant strong x outside Pezizomycotina E3 at 0.70; 0.20 a few more: the rate is the PI's, 0.05 is the generous end of what PHI-base curates). **D**, keep measurement 1's floors for E3 but cap a homologue's
association at `candidate` unless it is near-identical. Recommendation: B (or A with the wording, if the PI wants homology evidence to count). Decide with measurement 5 (candidates per megabase on a genome) if the budget allows.

## Decided

The user, 2026-11-05 (board decision 82): **option B.** The realistic-negative evaluation (measurement 1b) decides the plant track as well as the animal one: `policies.P19.release_gate.judgement_calls.realistic_evaluation.decides` is `[animal, plant]` (with `decides_set_by` naming the user), `TOOL_DEFAULTS["bgc_annotate"]["phibase"]["floors"]` equals `adopted_floors_table`, and plant keeps only the near-identical floors (strong: E2 and E3 at identity 0.95; weak: E3 at 0.95). Every other PHI-base homologue is E4 and the gene a `candidate`.

## Outcome

`m1` and `m1b` were run again on 2026-11-06 (3 CPUs, DIAMOND 2.2.8, the asset of T678 and the main checkout's refhits and taxdump, read only; 22 s and 189 s). `m1` reproduced every number (only `measured_on` differed, so its record, sha256 `ccab62a7...`, was kept); `m1b` differs from the 2026-11-05 record in `measured_on` and `criterion.decides` alone (new sha256 `21cbe081...`, in the policies and in `docs/benchmarks/virulence_calibration.md`). The six plant strata 1b evaluates lost their floors; the near-identical ones and the tested negatives are measurement 1's. `tests/test_annotation_phibase.py` was rewritten to the new levels (a homologue E4, a copy E2 or E3) and `tests/test_virulence_calibration.py` pins the adopted table.

**What a `--host-context plant` run reports for a gene with a PHI-base hit.** Before: a homologue of a strong-phenotype gene (identity 0.30 to 0.94) was a `phi_hit` at E3 (E2 outside Pezizomycotina from 0.65) and the gene `supported`; a homologue of a weak-phenotype gene likewise from its relation's floor (0.35 to 0.70). After: such a hit is E4 and the gene a **`candidate`** ("Virulence candidate"); only a near-identical hit (identity >= 0.95: the genome's own gene or a copy) is E2/E3 and `supported`. Under `animal`, `both` and `unknown` nothing changes. The share of ordinary Swiss-Prot Pezizomycotina proteins that reach E3 or better under `plant` goes from 27.8 % to 0 for homologues. No role, level, class or EC moves.
