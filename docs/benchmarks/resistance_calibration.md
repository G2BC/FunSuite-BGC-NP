# Resistance calibration (T696, board decision 79)

The six measurements the resistance review asked for before a resistance call counts (`resistance_review.md` §10.3), run on 2026-11-05 under the economy limit of that day: **three
Eurotiomycetes genomes, antiSMASH as the only detector.** The records are `src/funsuite_bgc_np/resources/resistance/*.json`; the statistics, rules and layout are
`src/funsuite_bgc_np/bgc_annotate/resistance_calibration.py` (T688's statistics reused); the script is `tests/benchmark/resistance_calibration.py`; the test is
`tests/test_resistance_calibration.py`; the specification is `docs/bgc_annotate.md` §33.12.

## 1. What was run, and what was not

* **Panel (proposed, `resources/resistance/calibration_panel.yaml`).** The PI owes the held-out list that T441 and T619 share and may replace it. Eleven genomes were chosen by the rules in
  the file (never Af293; each Pezizomycotina class of the lean BUSCO install; the documented producers of T693 where an annotated assembly exists; reference-quality assemblies with gene models;
  28 to 43 Mb), all downloaded by pinned accession and checked against NCBI's md5 (sizes, md5 and sha256 in the file). **Run: *A. nidulans* FGSC A4 (`GCF_000011425.1`), *A. terreus* NIH2624
  (`GCF_000149615.1`), *A. fumigatus* A1163 (`GCA_000150145.1`, not Af293).** The other eight (*F. graminearum* PH-1, *Z. tritici* IPO323, *B. cinerea* B05.10, *P. rubens*, *P. brevicompactum*,
  *P. paradoxum*, *A. nomiae*, *C. cladosporioides*) are fetched and wait: so **Sordariomycetes, Dothideomycetes and Leotiomycetes are not measured**, and nine of the fourteen documented pairs are
  not measurable here. Four producers have no annotated assembly at NCBI (*P. radicicola*, *A. pseudoterreus*, *T. inflatum*, *A. sclerotiorum*) and cannot be measured without a Gene Prediction run.
* **Tool set.** `funsuite bgc-mining <genome> --tools antismash --antismash-annotation-profile minimal --skip-bigscape --skip-mibig-blast --skip-corefinder`, then `funsuite bgc-annotate
  --annotators self_resistance`. **Every yield below is for that tool set**: antiSMASH 8.0.4 regions at `--hmmdetection-strictness relaxed` are wide (a region around a 7.8 kb PKS core is 41 kb), so
  the spans are the envelope, not the core. Another detector set gives other yields.
* **Compute.** One genome at a time at 3 CPUs: mining 2.5 to 5 min, annotation 2.4 to 2.8 min (search 139 to 163 s, peak 3.5 GB resident), about 8 min a genome; the six measurements then 4 min.
  Downloads 11 genomes, 195 MB. Nothing in a checkout.

## 2. Results

| | Measurement | Result |
|---|---|---|
| **1** | Precision on the fungal decoy set | **No error rate can be stated from MIBiG.** Whole criterion on the curated clusters mapped into the three genomes (56 of 59 entries found, `LOCUS_MIN_FRACTION` 0.60): **10 genes flagged, 0 curated as scaffold, tailoring or precursor (floor 0 %, 95 % interval 0-27.8 %), all 10 uncurated**. Marker-match half over the 426 Ascomycota entries (the card's 427 less one with no protein in refhits): 191 genes match a conserved single-copy marker; MIBiG curates a function for only **152 of 3,934** proteins, so **5** of the 191 carry one and **all 5 are biosynthesis genes**. The decoy set is too thinly labelled to estimate precision. |
| **2** | Recall on the documented pairs | **Strict recall 2 of 5 measurable cases (40 %, 95 % interval 12-77 %)** against FunARTS's 2 of 13 (15 %): fellutamide B (proteasome subunit `ANIA_03493`) and lovastatin (HMG-CoA reductase `ATEG_09965`) are candidates. Aspterric acid (DHAD) and fumagillin (MetAP-2) are **not BUSCO markers** (the criterion cannot reach them); citreoviridin's F1-ATPase beta is a marker whose copy is *fragmented* (counted only with `count_fragmented_matches`: then 3 of 5). Nine cases not measured (§1), none counted as a miss. |
| **3** | Background yield | **66 candidate genes in 88.4 Mb: 0.75 a megabase, 18 to 28 a genome, in 24 % of the BGCs.** Families: transporters 15 (23 %), HMG-CoA reductase 1, tubulin 2, proteasome 1, **CYP51 0, SDH 0**, other 47 (71 %). The review's four families are **24 %, not a majority: no family-level suppression is built.** The commonest markers are an ABC transporter (8), a beta-1,3-glucanase (4) and an AMP-binding enzyme (3). |
| **4** | Boundary sensitivity | **65 of the 66 candidates lie outside the BGC's core extent (98.5 %).** Median distance to the region boundary 12.4 kb; 11 (17 %) touch the edge, 28 (42 %) are within 10 kb, 45 (68 %) within 20 kb. With the edge-touching ones excluded 55 remain; within 10 kb excluded, 38. The criterion, applied to the antiSMASH envelope, flags the flanks; **but the two documented positives are flank genes too** (`inpE` 26.4 kb, lovastatin's HMGCR 44.5 kb from the boundary, neither in the core extent), so restricting the test to the core would lose them (T718 item 3). |
| **5** | Clinical markers (*A. fumigatus* A1163) | **One of the card's eight is flagged: beta-tubulin `AFUB_086810` (BenA, 100 % identical to `AFUA_7G00250`)**, in `BGC_006b`, 12.7 kb inside the region edge, outside the core extent, three further copies (score fractions 0.39, 0.40, 1.0). Inspected by hand: a flank gene of a region, not part of a biosynthetic cluster; the wording a reader sees ("duplicated conserved gene in this cluster") is exactly the one a clinician would misread. Hmg1, Hmg2, Fks1 and SdhB are marker matches **outside** every region; Cyp51A and Cyp51B are no marker; cytochrome b is mitochondrial and not in the proteome. |
| **6** | Lineage set (one genome, *A. nidulans*) | Class set 20 candidates, `ascomycota_odb12.2` 19, **but only 5 genes in common** (Jaccard 0.15): the set is a material choice. Recall of the one documented target is the same (1 of 1). One genome: **the class set stands (T691), the evidence is not enough to change it.** |

### Rule variants (no new search: the kept hits are re-read)

| Variant | Candidates (3 genomes) | Documented positives that stay candidates |
|---|---|---|
| T692's rule (kept) | 66 | 2 of 5 |
| two further copies required | 30 | 0 of 5 |
| fragmented matches counted | 75 | 3 of 5 |
| BUSCO's 85 % filter applied | 10 | 0 of 5 |

## 3. Constants

`TOOL_DEFAULTS["self_resistance"]["calibration"]` records, for each constant, the measurement and the finding: `min_outside_copies` 1 and `count_fragmented_matches` False **measured and kept**
(raising either loses or adds one documented positive on n = 5), BUSCO's 85 % filter **not applied** (it removes both positives), the class-level lineage set **kept**, family-level suppression **not
built**. The cases are too few to move a constant; they confirm the starting values rather than set new ones.

## 4. The release gate

`policies.P6.release_gate` (policies 1.40.0) holds the six records with their sha256 and, as data, `surface_requires: [1, 2, 3]` and `error_rate.approved: null`. `tests/test_resistance_calibration.py`
keeps it equal to the records and refuses a policies file that weakens it.

* A resistance call never contributes to role reconciliation, **open or closed** (T689; T694's contract tests; the run record says so).
* **Measurements 1, 2 and 3 exist. The gate is nevertheless CLOSED**, because the second condition, *an error rate of measurement 1 that the project will state in print*, is a decision this card cannot take:
  the measured statement is "Of 10 genes the two-allele criterion flagged in curated fungal BGCs, 0 (0.0 %; 95 % interval 0.0-27.8 %) are curated by MIBiG as scaffold biosynthesis, tailoring or precursor
  biosynthesis genes, which is an error by construction, and 10 have no curated function, so MIBiG cannot say whether they are errors and the rate is a floor. None of the flagged genes carries a curated
  function. Of the 191 genes of 426 Ascomycota MIBiG entries that match a conserved single-copy marker, 5 carry a curated function and 5 of those are biosynthesis genes." **The recommendation is not to
  approve it:** it is a floor with an interval to 28 %, and measurements 3 and 4 say the flagged genes are mostly flank genes. Approval is `error_rate.approved: {by, date, record_sha256, statement_sha256}`;
  a re-measurement closes the gate again. **Decided by the user on 2026-11-05 (board decision 82, T718 item 2): the error rate is NOT approved**, for exactly that reason; `error_rate.approved` stays `null`, the gate stays closed and
  `error_rate.declined` records the decline.
* **Where a candidate lies (T718 item 3, the user's answer of 2026-11-05: option C).** Measurement 4's 65 of 66 flank candidates include both documented positives (fellutamide `inpE` 26.4 kb and lovastatin's HMG-CoA reductase 44.5 kb from
  the nearer boundary of the region), so the two-allele test is NOT restricted to the core extent (no rule change, `rule_version` unchanged) and the position is written instead: `in_core_extent` on the cluster's candidate and on the
  gene's `self_resistance` block, worded in the web as "Inside / Outside the core extent"; a gene outside the core is the same candidate at E3.
* **What a user sees.** Closed (this release, and a dataset written before it): the genes' own Resistance cell and drawer rows (evidence rows) are drawn as before; the cluster's "Resistance candidates"
  block, the step page's "Resistance candidates" value and the overview table's column are **not drawn**. Open: all of them. The About page states the gate.

## 5. Unverified and waiting

Three classes, nine documented pairs and the 8 genomes of §1; M6 on more than one genome; the PI's panel. To run them, fetch is done; per genome:
`funsuite bgc-mining <dir> --tools antismash --antismash-annotation-profile minimal --skip-bigscape --skip-mibig-blast --skip-corefinder --cpus 3 --output-dir <work>/runs` then
`funsuite bgc-annotate <work>/runs/<acc> --annotators self_resistance --cpus 3`, then `python tests/benchmark/resistance_calibration.py m1|m2|m3|m4|m5|m6 --work <work> --write-record`
(`--genome <acc>` restricts M6). A new record changes its sha256 in `policies.P6.release_gate` and closes the gate until the error rate is approved again.
