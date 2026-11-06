# T718 · Resistance calibration: the rest of the panel, and two decisions for the user

**Status:** partly done (items 2 and 3 decided by the user on 2026-11-05, board decision 82, and applied in vr-pack-wave11: the error rate is NOT approved and the gate stays closed; the two-allele test keeps the whole region and a candidate's core position is a field; **item 1, the rest of the genome panel, stays `todo`**)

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

## Decided

The user, 2026-11-05 (board decision 82):

* **Item 2 = decline.** The error rate of measurement 1 is NOT approved for print. `policies.P6.release_gate.error_rate.approved` stays `null` and the gate stays CLOSED; `error_rate.declined` records who, when, which record (its sha256) and why: MIBiG curates a function for about 4 % of its Ascomycota genes, so the floor's interval reaches 28 % (10 genes flagged in curated clusters, none with a curated function: 0 %, Wilson 95 % up to 27.8 %), and measurements 3 and 4 say the candidates are mostly flank genes. The web behaviour T696 built stays as it is (the cluster-level block is not drawn while the gate is closed; the genes' own cells and drawer rows are). A re-measurement needs a new answer (`gate_problems` refuses a decline that names another record, and an approval beside it).
* **Item 3 = option C.** The two-allele test stays on the whole region (no rule change: `TOOL_DEFAULTS["self_resistance"]["rule_version"]` does not move) and the candidate's position is written as a field. The cluster's candidate record already carried `in_core_extent` (T694: lifted from the row's `contexts`, which T692 filled from the core extent and the boundary distance; `null` = the report records no core); what was missing is the gene's own `self_resistance` block and the drawer: `SelfResistanceAnnotation.in_core_extent` is added (nullable, absent from an older report; `models.py` -> `bgc.ts` -> `docs/data_dictionary.md` §8.B4 -> `dataIngestion.test.mjs`), lifted from the same context, and the one reader `utils/annotationRecord.ts` words it "Inside the core extent" / "Outside the core extent" on the candidate card and in the drawer's "Core extent" line. A gene outside the core is the same candidate at E3, never a weaker one. Both documented positives are flank genes (fellutamide `inpE` 26.4 kb and lovastatin's HMG-CoA reductase 44.5 kb from the boundary), which is why the test keeps the whole region (`docs/bgc_annotate.md` §33.12).
