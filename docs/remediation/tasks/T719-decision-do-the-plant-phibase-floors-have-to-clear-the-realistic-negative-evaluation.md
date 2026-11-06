# T719 · Decision: do the plant PHI-base floors have to clear the realistic-negative evaluation too (T716's finding)

**Status:** todo (split from T716, 2026-11-05; a decision for the user; no board row)

**Feature:** BGC Annotate (Step 2) · virulence submodule · calibration (T688, T716)

T716's measurement 1b (`docs/benchmarks/virulence_calibration.md` §2b) read measurement 1's strata against 13,402 reviewed Swiss-Prot Fungi proteins outside PHI-base at a positive rate of 0.05. **Measurement 1's plant E3 floors do not hold
there**: precision 0.10 to 0.59 (lower bounds 0.09 to 0.47), and 3,725 of the 13,402 ordinary proteins (27.8 %) reach E3 or better (22 reach E2) under them, so `--host-context plant` would set about a quarter of a proteome
`supported`. They clear measurement 1's bar only against the 0.64 prior of its gold set (a hit to a weak-phenotype reference is right 0.79 of the time against a prior of 0.64). Read against PHI-base's own tested negatives the precision is as low
(0.10 to 0.27), so this does not depend on the negative set. The card T716 was told to keep measurement 1's floors, so nothing was changed.

Options. **A**, keep as is (and word `supported` under `plant` as "a homologue of a PHI-base gene with a virulence phenotype", not as a probability). **B**, let 1b decide the plant track too (`judgement_calls.realistic_evaluation.decides: [animal, plant]`, then
update `TOOL_DEFAULTS["bgc_annotate"]["phibase"]["floors"]` to `adopted_floors_table`): plant keeps only the near-identical floors (strong E2 and E3 at 0.95, weak E3 at 0.95; the genome's own gene or a copy of it), every homologue is E4 and a
`candidate`. **C**, B at a higher rate (0.10 earns plant strong x outside Pezizomycotina E3 at 0.70; 0.20 a few more: the rate is the PI's, 0.05 is the generous end of what PHI-base curates). **D**, keep measurement 1's floors for E3 but cap a homologue's
association at `candidate` unless it is near-identical. Recommendation: B (or A with the wording, if the PI wants homology evidence to count). Decide with measurement 5 (candidates per megabase on a genome) if the budget allows.
