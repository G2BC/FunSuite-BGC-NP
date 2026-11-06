# T718 · Resistance calibration: the rest of the panel, and two decisions for the user

**Status:** todo (split from T696, 2026-11-05; the runs need no decision, items 2 and 3 are decisions for the user; no board row)

**Feature:** BGC Annotate (Step 2) · resistance submodule · calibration (T696)

T696 ran the six measurements under the economy limit of 2026-11-05: three Eurotiomycetes genomes, antiSMASH alone (`docs/benchmarks/resistance_calibration.md`). This card holds what was left.

## 1. Run the rest of the proposed panel (about 8 minutes of 3 CPUs a genome, no decision)

Fetched and waiting (`resources/resistance/calibration_panel.yaml`, `run_in_t696: false`): *F. graminearum* PH-1 (`GCF_000240135.3`), *Z. tritici* IPO323 (`GCF_000219625.1`), *B. cinerea* B05.10 (`GCF_000143535.2`),
*P. rubens* (`GCF_000226395.1`), *P. brevicompactum* (`GCF_028827555.1`), *P. paradoxum* (`GCF_028828445.1`), *A. nomiae* (`GCF_001204775.2`), *C. cladosporioides* (`GCA_056320455.1`). They give the three classes not measured
(Sordariomycetes, Dothideomycetes, Leotiomycetes) and four more documented pairs (mycophenolic acid, ligustrone A, restricticin, cladosporin). Per genome: `funsuite bgc-mining <dir> --tools antismash --antismash-annotation-profile
minimal --skip-bigscape --skip-mibig-blast --skip-corefinder --cpus 3 --output-dir <work>/runs`, then `funsuite bgc-annotate <work>/runs/<acc> --annotators self_resistance --cpus 3`; then
`python tests/benchmark/resistance_calibration.py panel|m1|m2|m3|m4|m5|m6 --work <work> --write-record` (`m6 --genome <acc>` for one genome, none for every one), then the sha256 of each record into `policies.P6.release_gate.recorded`
(the test lists the mismatch). Four producers have no annotated assembly at NCBI and need a Step 0 run first (*P. radicicola*, *A. pseudoterreus*, *T. inflatum*, *A. sclerotiorum*).

## 2. Decision: approve an error rate to print, or not (opens the release gate)

The gate (`policies.P6.release_gate.error_rate.approved`) opens the cluster-level block in the web only when the user approves the statement `resistance_calibration.error_statement` writes from measurement 1. Measured: 10 genes flagged in
curated clusters, none with a curated function (floor 0 %, interval to 27.8 %); of the 191 marker-matching genes of the 426 Ascomycota entries, 5 carry a curated function and all 5 are biosynthesis genes. **Recommendation: do not approve**:
MIBiG cannot bound the rate, and measurements 3 and 4 say the candidates are mostly flank genes. To approve: put `{by, date, record_sha256, statement_sha256}` into `approved` (the test refuses a stale one).

## 3. Decision: restrict the two-allele test to the core extent, or flag the position

Measurement 4: 65 of the 66 candidates lie outside the BGC's core extent (the antiSMASH relaxed region is wide: median 12.4 kb from the boundary to the candidate), and the one clinical marker flagged (beta-tubulin BenA of *A. fumigatus*)
is such a flank gene. Options: A, leave the test on the envelope (today); B, count a gene as a candidate only inside the core extent (65 of 66 would go, **and both documented positives with them**: fellutamide `inpE` (`ANIA_03493`) lies 26.4 kb and lovastatin's HMG-CoA reductase (`ATEG_09965`) 44.5 kb from the nearer boundary of the region, outside the core extent); C, keep the envelope and write the position (`in_core_extent`) as a field the block and the web show. A change of the rule moves `TOOL_DEFAULTS["self_resistance"]["rule_version"]`
and every measurement is re-run.
