# T696 · Resistance calibration: six measurements, the fungal evaluation set, and the release gate

**Status:** done with gaps (branch t696-resistance-calibration; the six measurements run and recorded on 2026-11-05 on THREE of the eleven proposed genomes, Eurotiomycetes only, antiSMASH as the only detector, under the economy limit; the release gate built and enforced by a test and CLOSED; the web reads it; verified: ruff 0, unit tier 12,345 passed and 3 failed (one real, a T692 test that pinned the defaults, fixed and passing; the two ctrl-c tests of test_starbase_batch.py that pass alone, as on the base), web tests 2,865 run / 2,847 passed / 0 failed / 18 skipped, `npm run build` green; not verified: a browser render, Sordariomycetes / Dothideomycetes / Leotiomycetes, nine of the fourteen documented pairs, the Linux host; remainder and two decisions for the user: T718)

**Feature:** BGC Annotate (Step 2) · resistance submodule · benchmark (the T282 pattern)

The R-track has no benchmark to inherit, so this card builds the first one. Its first measurement would be the
first precision estimate the field has for this criterion in fungi.

## Why this card exists

MIBiG 4.0 and 5.0rc1 each carry 43 `Resistance/immunity` annotations across 25 active BGCs and **every one of
the 25 producers is bacterial** — zero overlap with the 427 Ascomycota entries. The only fungal evaluation data
are FunARTS's 13 positive controls (strict recall 2/13) and FRIGG's 72 families, and **no tool in the lineage
reports a precision figure or uses a negative set**. MIBiG must not be used as a fungal resistance reference.

## Task

1. **Measurement 1 — precision on a fungal decoy set.** Run the two-allele criterion over the **427 Ascomycota
   MIBiG entries** and count flagged genes that MIBiG curates as `Scaffold biosynthesis`, `Tailoring` or
   `Precursor biosynthesis`. Those are **errors by construction**. Report the error rate.
2. **Measurement 2 — recall on the fungal positive set.** The documented fungal target–resistance pairs from
   T693's panel, each run from its genome assembly, reporting which criterion fired. **The number to beat is
   FunARTS's strict 2/13.**
3. **Measurement 3 — background yield per genome.** Candidates per genome across a Pezizomycotina panel, with
   the distribution **by gene family**. If CYP51, SDH, HMG-CoA reductase and the transporter families dominate,
   the criterion is reporting paralogy and needs family-level suppression — and the card must then add it.
4. **Measurement 4 — boundary sensitivity.** The fraction of candidates lying within a small distance of an
   antiSMASH region edge, and how the count changes when those are excluded. ARTS named undefined cluster
   boundaries as a principal false-positive source; T692 records the boundary distance on every row so this is
   computable from the output.
5. **Measurement 5 — separation from clinical markers.** On an *A. fumigatus* genome, the overlap between
   flagged genes and the known clinical marker list for that species (Cyp51A, Cyp51B, Hmg1, Hmg2, Fks1, SdhB,
   β-tubulin, cytochrome *b*). **Any overlap is inspected by hand before release**, because those are precisely
   the genes a clinician-facing reader will misinterpret.
6. **Measurement 6 — effect of lineage-set choice.** Candidate counts and recall under `ascomycota_odb12.2`
   versus the class-level set, so T691's choice rests on evidence rather than convenience.
7. Each result goes into `TOOL_DEFAULTS` or `annotation_policies.yaml` as a named constant with the measurement
   and date behind it, and into `docs/benchmarks/resistance_calibration.md`.

## Release gate

The annotators may emit evidence rows from first release. **No resistance call may contribute to role
reconciliation at all** (T689 D1/D3 make that permanent), and **the BGC-level `resistance_candidates` block may
not be surfaced as a prioritisation signal in the web until measurements 1, 2 and 3 exist and measurement 1
shows an error rate the project is willing to state in print.**

## Files

`tests/benchmark/` (the harness), `docs/benchmarks/resistance_calibration.md`,
`src/funsuite_bgc_np/defaults.py`, `src/funsuite_bgc_np/resources/annotation_policies.yaml`,
`docs/bgc_annotate.md`.

## Acceptance

The six measurements are run and recorded with their dates and the assemblies used; every R-track threshold
traces to one of them; measurement 1 reports an explicit error rate against the MIBiG Ascomycota decoy set;
the release gate is enforced by a test.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T686 is board **T696**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

Measurements 2, 3, 5 and 6 need genome assemblies (the fungal positives, a Pezizomycotina panel, *A. fumigatus*): share the panel with T441's held-out benchmark and ask the user before running them (compute). Measurement 1 runs on the 427 MIBiG Ascomycota entries' proteins, which `refhits` already holds.

## Decided

The user asked on 2026-11-05 to run the card and to choose the calibration genomes (the orchestrator's panel, verified; every accession checked against NCBI Datasets and md5-checked, none substituted). Nothing else was decided by the user:

* **The panel is proposed** (11 genomes; the PI owes the held-out list T441 and T619 share); under the economy limit of the day three were run (*A. nidulans* FGSC A4, *A. terreus* NIH2624, *A. fumigatus* A1163) and the rest waits (T718 item 1).
* **The gate has a second condition the code cannot decide**: the error rate of measurement 1 must be approved to be stated in print. It is `null`, so the gate is closed; T718 item 2 asks the user (recommendation: do not approve).
* **"Dominate" is read as a majority** of the pooled candidates (`DOMINANCE_SHARE` 0.5), a named constant; the four review families are 24 %, so no family-level suppression is built.
* **Measurement 1 is two measurements**: the marker-match half over the 426 Ascomycota entries (no genome) and the whole criterion on the curated clusters mapped into the panel genomes (the headline): the second allele cannot be read from MIBiG's cluster proteins alone.

## Outcome

See `docs/benchmarks/resistance_calibration.md` (results, constants, gate, what waits) and `docs/bgc_annotate.md` §33.12.

* **Built.** `bgc_annotate/resistance_calibration.py` (statistics of T688 reused; stages, recall, families and dominance, boundary grid, error statement, `gate_state`, `gate_problems`), `tests/benchmark/resistance_calibration.py` and `resistance_genomes.py` (`fetch`, `panel`, `m1` ... `m6`),
  the six records and the panel in `resources/resistance/`, policies **1.40.0** (`P6.release_gate`; the loader refuses a weakened gate), `resistance_block.run_summary` writes `release_gate`, `TOOL_DEFAULTS["self_resistance"]["calibration"]`, `tests/test_resistance_calibration.py`, the web
  (`resistanceGate` in `utils/annotationRecord.ts`, `surfaced` on the run view, three components, pins and tests), `docs/`, `README.md`, `CLAUDE.md`.
* **Measured** (three Eurotiomycetes genomes, 88.4 Mb, antiSMASH alone): M1 no error rate can be stated (10 flagged in curated clusters, none curated; MIBiG curates 152 of 3,934 proteins); M2 strict recall 2 of 5 measurable vs FunARTS 2 of 13; M3 66 candidates, 0.75 a megabase, review families 24 % (no suppression);
  M4 65 of 66 outside the core extent; M5 beta-tubulin BenA flagged (a flank gene); M6 same count, 5 of 20 genes shared (one genome). Constants kept: `min_outside_copies` 1, `count_fragmented_matches` False; BUSCO's 85 % filter not applied (it removes both documented positives).
* **The gate is closed.** Measurements 1, 2, 3 are recorded; the approval of the error rate is `null`. Closed: the cluster's Resistance candidates, the step page's value and the overview column are not drawn; the genes' own cell and drawer rows are. A role never depends on it.
* **Policies version 1.40.0** (T688 left 1.38.0; T716 may take 1.39.0 in parallel).
* **Follow-up:** T718.
