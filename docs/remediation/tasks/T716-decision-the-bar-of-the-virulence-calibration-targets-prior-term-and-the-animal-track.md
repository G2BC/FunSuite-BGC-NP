# T716 · Decision: the bar of T688's measurement 1 (the E2 and E3 targets, the prior term, and the animal track)

**Status:** todo (split from T688, 2026-11-05; a decision for the user; no board row)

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
