# T716 · Decision: the bar of T688's measurement 1 (the E2 and E3 targets, the prior term, and the animal track)

**Status:** done (t716-calibration-targets; the orchestrator's recommendation applied at the user's instruction to proceed, not a user or PI decision; measurement 1b run and recorded; the plant-floors finding is the decision card T719; unit tier run once)

**Feature:** BGC Annotate (Step 2) · virulence submodule · calibration (T688)

T688 measured the PHI-base transfer floors with a bar that is a judgement, not a derivation. The record (`resources/virulence/phibase_transfer_calibration.json`) and the report
(`docs/benchmarks/virulence_calibration.md` §2, table 3) keep the answer at every alternative, so each choice below is a one-constant change followed by `python tests/benchmark/virulence_calibration.py m1 --write-record`,
the sha256 in `policies.P19.release_gate.measurements` and the table of `TOOL_DEFAULTS["bgc_annotate"]["phibase"]["floors"]` (the tests fail until the three agree).

## 1. The targets: E3 0.75 and E2 0.85, or 0.80 and 0.90

The bar is the lower end of the Wilson 95 % interval of the precision of the call. The first run used 0.80 and 0.90; at those a strong phenotype in the genome's genus has **no** E3 floor on the plant track (lower
bound 0.79 on 194 queries, point precision 0.85) while the same precision on 730 queries in another genus passes, i.e. the stratum with fewer queries was excluded by its sample size and not by a lower precision.
T688 set 0.75 and 0.85. Options: **A**, keep 0.75 / 0.85 (E3 = at least three called genes in four with 95 % confidence); **B**, 0.80 / 0.90 (E3 only where the evidence is large, E2 nowhere); **C**, E3 on the
point estimate (>= 0.80) with the lower bound only above the prior. Recommendation: A.

## 2. The prior term: `max(target, prevalence of the track's gold set)`

It stops a hit that does not beat the prior from being evidence. On the plant track the prevalence of the positive class is 0.64 and binds nothing. On the animal track it is **0.805** (470 of 584 queries are
positive after a literature that publishes the genes that matter; 114 tested negatives, 47 on a mammal) and it is the only reason **no animal stratum reaches the bar**: the best lower bounds are 0.75 to 0.79 and
without the term several strata pass at 0.75 (weak phenotype in another genus: 150 queries, 0.87; in the same genus: 114, 0.83; a near-identical copy: 40, 0.90; strong in another genus: 32, 0.91). Options: **A**,
keep it (every animal-host `phi_hit` is E4); **B**, drop it for the animal track (those strata get E3 floors, identity 0.30 to 0.65, and `supported` on the animal track then needs only measurement 3);
**C**, replace the prior by the precision of the same hit class to a TESTED NEGATIVE reference (the contrast: on the plant track 85 % of the queries with a strong-phenotype hit in the same genus are positive, against 40 % of those with a tested-negative hit). The user's scope note puts humans in
the animal track, so this is the choice that decides whether PHI-base homology can support a call for a human pathogen at all. Recommendation: B, with the limit stated in the report (the 255 mammalian-host queries
are the only human-relevant evidence).

## 3. `unknown` and `both` need measurements 1, 2 and 3 (T686's choice)

The default host context is `unknown`, so until measurement 3 exists no run with the default context can set `supported`. T686 chose this because the evidence may come from either track; the PI may relax
`policies.P19.release_gate.supported_requires.unknown` to the plant pair (1 and 2) or to 1 alone. Decide with 1 and 2.


## Decided

On 2026-11-05 the user said only "continue with T716" and answered none of the questions above. **This is the orchestrator's call, applied at the user's instruction to proceed, and the PI may overturn each part.** All four parts are data with a reason in `policies.P19.release_gate.judgement_calls` (policies 1.39.0), read by `virulence_calibration.judgement_calls()`; to move one, edit the block and re-run `m1` and `m1b`:

1. **Targets kept as measured** (E3 0.75, E2 0.85): nothing measured argues for moving them.
2. **The gold-set prior kept binding on both tracks.** Not relaxed so that the animal track passes (that would weaken the rule to obtain a result). The animal track is decided by the evaluation set instead.
3. **Measurement 1b added** (`m1b`, `phibase_realistic_calibration.json`): measurement 1's positives against 13,402 reviewed Swiss-Prot Fungi Pezizomycotina proteins outside PHI-base (PHI-base's proteins and their >= 95 % neighbours removed), weighted to a positive rate of 0.05; it decides the animal track (`decides: [animal]`); nothing is fitted.
4. **`supported_requires.unknown` unchanged** (1, 2, 3 = the union of the other hosts; a test keeps it so).

## Outcome

* **Measurement 1b found no floor on either track at 0.05.** Best lower bounds: plant 0.28 to 0.62, animal 0.21 to 0.28. So the animal track stays without PHI-base floors (a human or animal pathogen gene never gets E2/E3 from a PHI-base hit), `supported` cannot come from PHI-base homology under `animal`, and no floors table entry, `supported_requires` or run output changed (`--host-context plant` and `animal` report for a gene with a PHI-base hit exactly what they did; the floors table is byte for byte the same).
* **The finding the card did not ask for:** measurement 1's plant floors do not hold at that rate either. Read at 0.05 they give a precision of 0.10 to 0.59 (against PHI-base's own tested negatives 0.10 to 0.27), and under them 3,725 of the 13,402 ordinary proteins (27.8 %) reach E3 or better. They clear the bar only against the 0.64 prior of the gold set. This is **not applied** (the recommendation was to keep measurement 1's floors); it is the decision card **T719**.
* 1b is a lower bound (the unlabeled proteins include true virulence genes) but it does not rest on the negatives: against tested negatives the precision is as low or lower. At the gold prevalence the two negative sets differ by up to 0.20.
* Verified: `m1` re-run (numbers identical; only `prior_term_tracks` and `prior_term_binds` added), `m1b` run once for real (225 s, 3 CPUs, DIAMOND 2.2.8), unit tests of the rule and the records. Not verified: a second `m1b` run for byte-identity (economy mode), a live `bgc-annotate` run before/after (the floors table did not change, so the output cannot).
