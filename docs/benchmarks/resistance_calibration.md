# Resistance calibration

The six measurements a resistance call needs before it counts, made on **the eleven genomes of the panel (four fungal classes, reviewed), antiSMASH as the only detector**. They were first made on 2026-11-05 on
three of the eleven genomes (all Eurotiomycetes) and made again on 2026-12-02 on the whole panel; this report gives both, side by side. The records are
`src/funsuite_bgc_np/resources/resistance/*.json`; the statistics, rules and layout are `src/funsuite_bgc_np/bgc_annotate/resistance_calibration.py` (the statistics of the virulence calibration
reused); the script is `tests/benchmark/resistance_calibration.py`; the test is `tests/test_resistance_calibration.py`; the specification is `docs/bgc_annotate.md` §33.12. Sections 7 and 8 are not measurements of the six and write no record: section 7 counts which references could bound the error rate of measurement 1, and section 8 measures whether excluding the cluster's own enzymes would improve the candidates, without changing any rule.

## 1. What was run, and what was not

* **Panel (reviewed, `resources/resistance/calibration_panel.yaml`, with `calibration_panel_review.yaml`).** The panel file is kept byte for byte, because the six measurement records name its sha256 and the
  release gate's approval names those records: its own header still reads as it did when the panel was proposed, and the review file, bound to the same sha256, holds the current status. The review (2026-12-08)
  keeps the panel: the held-out list the benchmarks share now exists, and all five of its used genomes are genomes of this panel, so it replaces nothing; the panel's six other genomes bring the Dothideomycetes
  and the documented producers of the target panel. A genome shared with the held-out truth sets leaks nothing into them: no resistance rule or constant was set from a truth-set row. Eleven genomes were chosen by the rules in
  the file (never Af293; each Pezizomycotina class of the lean BUSCO install; the documented producers of the target panel where an annotated assembly exists; reference-quality assemblies with gene models;
  28 to 43 Mb), all downloaded by pinned accession and checked against NCBI's md5 and the pinned sha256 (sizes, md5 and sha256 in the file). **All eleven were mined and annotated** (the file marks each
  genome as run): Eurotiomycetes *A. nidulans* FGSC A4, *A. terreus* NIH2624, *A. fumigatus* A1163 (not Af293), *P. rubens*, *P. brevicompactum*, *P. paradoxum*, *A. nomiae*; Sordariomycetes
  *F. graminearum* PH-1; Dothideomycetes *Z. tritici* IPO323 and *C. cladosporioides*; Leotiomycetes *B. cinerea* B05.10. The first three are the genomes of the 2026-11-05 measurement; they were run again
  with the same two commands and give the **same 66 candidate genes, field for field**.
* **Documented pairs not measurable.** Five of the fourteen documented pairs of the day have no annotated assembly in the panel, so none can be measured (and none is counted as a miss): four producers have no gene
  annotation at NCBI (*P. radicicola*, *A. pseudoterreus*, *T. inflatum*, *A. sclerotiorum*: they would need a Gene Prediction run first, which is a different measurement), and the lanomycin producer
  (*P. dematioidea*) has no assembly in the panel (its CYP51 is checked at the protein level only).
* **A case the record does not hold.** The panel gained the chlorflavonin case (acetolactate synthase, *Aspergillus candidus*) after this measurement, and the six records are one dated
  measurement that is made together, so the record still holds the fourteen pairs of its own day. The producer is not among the eleven genomes, so a re-run can only record the case as not
  measurable and the recall is unchanged (checked by replaying measurement 2 on the kept trees: 2 of 6, the same stages).
* **Tool set.** `funsuite bgc-mining <genome> --tools antismash --antismash-annotation-profile minimal --skip-bigscape --skip-mibig-blast --skip-corefinder --cpus 3`, then `funsuite bgc-annotate
  --annotators self_resistance --cpus 3`. **Every yield below is for that tool set**: antiSMASH 8.0.4 regions at `--hmmdetection-strictness relaxed` are wide (a region around a 7.8 kb PKS core is 41 kb), so
  the spans are the envelope, not the core, and a BGC the antiSMASH region splits into several cores is several BGCs. Another detector set gives other yields. With `self_resistance` as the only annotator the
  documented-target panel is **not read** (it needs InterProScan's rows: the run records `status: not_read`, "not a finding of no match"), so no gene takes the role `resistance_immunity` in these runs
  (every one of the 12,655 genes the eleven reports hold has the role `unknown`); the documented pairs are measured by measurement 2 instead.
* **Two assemblies were given to antiSMASH as a derived copy.** antiSMASH refuses the RefSeq GenBank file of *B. cinerea* B05.10 ("Multiple CDS features have the same location": 555 locations are shared by
  CDS features of alternative transcripts, 706 repeated features) and that of *P. rubens* ("translation longer than location allows": 84 CDS whose stated translation is longer than their location, annotated
  with the exception "reasons given in citation"). Their run took a copy of the file with the repeated CDS features (and, for *P. rubens*, those 84 CDS) left out: the proteome of *B. cinerea* is unchanged
  (the same location gives the same protein, the kept feature keeps its locus tag) and *P. rubens* loses 84 of 12,791 genes (0.7 %). The unmodified files are the ones the panel pins and the script
  reads for the assembly's own labels. Both runs read the derived copy; their results are in the records. `tests/benchmark/derive_antismash_input.py` makes that copy (the first CDS feature of
  each location is kept; a CDS whose translation does not fit its location is left out) and writes a record of every feature it leaves out with the sha256 of both files: the records of
  the two assemblies are committed beside their truth sets (`tests/benchmark/truth_sets/<assembly>/antismash_input_dropped.tsv.gz`), and its copies have the same CDS features as the
  ones these runs read. `calibration_campaign.md` section 4 says what each copy loses.
* **Compute.** One genome at a time at 3 CPUs, on a laptop shared with other jobs (so slower than the first run: annotation 3.2 to 5.5 min here against 2.4 to 2.8 min on 2026-11-05):

| Genome | Class | Mb | BGCs (antiSMASH regions) | Candidate genes | Mining, min | Annotation, min |
|---|---|---|---|---|---|---|
| *A. nidulans* FGSC A4 (`GCF_000011425.1`) | Eurotiomycetes | 29.8 | 74 (61) | 20 | 3.6 | 4.7 |
| *A. terreus* NIH2624 (`GCF_000149615.1`) | Eurotiomycetes | 29.4 | 94 (73) | 28 | 4.1 | 3.5 |
| *A. fumigatus* A1163 (`GCA_000150145.1`) | Eurotiomycetes | 29.2 | 53 (43) | 18 | 2.0 | 3.2 |
| *P. rubens* Wisconsin 54-1255 (`GCF_000226395.1`) | Eurotiomycetes | 32.2 | 64 (53) | 24 | 3.6 | 3.9 |
| *P. brevicompactum* (`GCF_028827555.1`) | Eurotiomycetes | 34.8 | 73 (63) | 39 | 3.6 | 5.4 |
| *P. paradoxum* (`GCF_028828445.1`) | Eurotiomycetes | 29.0 | 49 (43) | 11 | 4.3 | 5.3 |
| *A. nomiae* NRRL 13137 (`GCF_001204775.2`) | Eurotiomycetes | 36.1 | 119 (109) | 33 | 16.3 | 5.5 |
| *F. graminearum* PH-1 (`GCF_000240135.3`) | Sordariomycetes | 36.5 | 59 (47) | 14 | 2.4 | 4.3 |
| *Z. tritici* IPO323 (`GCF_000219625.1`) | Dothideomycetes | 39.7 | 41 (39) | 12 | 2.2 | 3.6 |
| *C. cladosporioides* (`GCA_056320455.1`) | Dothideomycetes | 32.5 | 31 (29) | 15 | 3.8 | 5.5 |
| *B. cinerea* B05.10 (`GCF_000143535.2`) | Leotiomycetes | 42.6 | 62 (54) | 6 | 3.8 | 5.5 |
| **Eleven genomes** | four classes | 371.8 | 719 (614) | 220 | 49.7 | 50.4 |

  The six measurements then took 35 min (measurement 6, one more search of every proteome, 31 min; measurement 1, 3 min; the others under a minute). Downloads 11 genomes, 217 MB. Nothing in a checkout.

## 2. Results

Three genomes (2026-11-05) against eleven (2026-12-02):

| | Measurement | Three genomes | Eleven genomes |
|---|---|---|---|
| **1** | Precision on the fungal decoy set | **No error rate can be stated from MIBiG.** The whole criterion on the curated clusters mapped into the genomes (56 of 59 entries found, `LOCUS_MIN_FRACTION` 0.60): **10 genes flagged, 0 curated as scaffold, tailoring or precursor (floor 0 %, 95 % interval 0-27.8 %), all 10 uncurated**. | **Still none.** 73 of 77 entries found: **16 genes flagged, 0 curated as scaffold, tailoring or precursor (floor 0 %, 95 % interval 0-19.4 %), all 16 uncurated.** |
| | marker-match half | Over the 426 Ascomycota entries (427 less one with no protein in refhits): 191 genes match a conserved single-copy marker; MIBiG curates a function for only **152 of 3,934** proteins, so **5** of the 191 carry one and **all 5 are biosynthesis genes**. | The same (no genome is involved): the decoy set is too thinly labelled to estimate precision. |
| **2** | Recall on the documented pairs | **Strict recall 2 of 5 measurable cases (40 %, 95 % interval 12-77 %)** against FunARTS's 2 of 13 (15 %): fellutamide B (proteasome subunit `ANIA_03493`) and lovastatin (HMG-CoA reductase `ATEG_09965`) are candidates. Nine cases not measurable. | **Strict recall 2 of 6 measurable cases (33 %, 95 % interval 10-70 %)**: the same two. Five cases not measurable. The four new cases add one measured case with no hit (restricticin's CYP51 of *A. nomiae* is no BUSCO marker) and three that stop before the criterion (§3). |
| **3** | Background yield | **66 candidate genes in 88.4 Mb: 0.75 a megabase, 18 to 28 a genome, in 24 % of the BGCs.** Transporters 15 (23 %), HMG-CoA reductase 1, tubulin 2, proteasome 1, **CYP51 0, SDH 0**, other 47 (71 %). The review's four families are **24 %**. | **220 candidate genes in 371.8 Mb: 0.59 a megabase, 6 to 39 a genome (median 18), in 25 % of the BGCs.** Transporters 44 (20 %), tubulin 3, tRNA synthetase 2, HMG-CoA reductase 1, proteasome 1, ribosomal protein 1, **CYP51 0, SDH 0**, other 168 (76 %). The review's four families are **20 %, not a majority: no family-level suppression is built.** By genome: 0.14 a megabase (*B. cinerea*) to 1.12 (*P. brevicompactum*). The commonest markers are an ABC transporter (21), HMG-CoA lyase (6) and the transmembrane ABC domain (5). |
| **4** | Boundary sensitivity | **65 of the 66 candidates lie outside the BGC's core extent (98.5 %).** Median distance to the region boundary 12.4 kb; 11 (17 %) touch the edge, 28 (42 %) are within 10 kb, 45 (68 %) within 20 kb. | **212 of the 220 candidates lie outside the core extent (96.4 %); 8 are inside.** Median distance 10.3 kb; 20 (9 %) touch the edge, 106 (48 %) are within 10 kb, 168 (76 %) within 20 kb. With the edge-touching ones excluded 200 remain; within 10 kb excluded, 114. The criterion, applied to the antiSMASH envelope, flags the flanks; **but the documented positives are flank genes too** (§3), so restricting the test to the core would lose them. |
| **5** | Clinical markers (*A. fumigatus* A1163) | **One of the eight is flagged: beta-tubulin `AFUB_086810` (BenA, 100 % identical to `AFUA_7G00250`)**, in `BGC_006b`, 12.7 kb inside the region edge, outside the core extent, three further copies. A flank gene of a region, not part of a biosynthetic cluster; the wording a reader sees ("duplicated conserved gene in this cluster") is exactly the one a clinician would misread. Hmg1, Hmg2, Fks1 and SdhB are marker matches **outside** every region; Cyp51A and Cyp51B are no marker; cytochrome b is mitochondrial and not in the proteome. | **The same, reproduced** (the genome is one of the three). |
| **6** | Lineage set (the class set the annotator picks, against `ascomycota_odb12.2` for every genome) | One genome, *A. nidulans*: class set 20 candidates, `ascomycota_odb12.2` 19, **but only 5 genes in common** (Jaccard 0.15): the set is a material choice. Recall of the one documented target is the same (1 of 1). One genome: **the class set stands, the evidence is not enough to change it.** | **Class sets 220 candidates, `ascomycota_odb12.2` 174 (0.79 times), 42 genes in common: mean Jaccard 0.12 (0.04 to 0.24 by genome).** The phylum set flags 2 genes of *Z. tritici* where the class set flags 12, and it **loses lovastatin's HMG-CoA reductase** (documented genes that are candidates: 3 of 6 cases under the class set, 2 of 6 under the phylum set; the record lists 4 and 3 target rows because the mycophenolic acid gene is named by two curated entries). **The class set stands, and now on all four classes.** |

### Rule variants (no new search: the kept hits are re-read)

| Variant | Candidates, three genomes | Candidates, eleven genomes | Documented positives that stay candidates, three | eleven |
|---|---|---|---|---|
| the two-allele rule (kept) | 66 | 220 | 2 of 5 | 2 of 6 |
| two further copies required | 30 | 94 | 0 of 5 | 0 of 6 |
| fragmented matches counted | 75 | 243 | 3 of 5 | 3 of 6 |
| BUSCO's 85 % filter applied | 10 | 31 | 0 of 5 | 0 of 6 |

These four vary the two-allele test itself. A different kind of variant, one that leaves the test alone and excludes a candidate that is the cluster's own enzyme (by a detector's label, by the final role, by an enzyme class), is measured in section 8: none is worth adopting.

## 3. The documented pairs (measurement 2)

The curated MIBiG cluster, mapped into the producer's assembly (>= 95 % identity, both coverages >= 90 %, at least 60 % of the entry's proteins), gives the extent; the documented gene is then looked up and the
criterion applied to it. **Where the gene lies** is given for a candidate as the distance from the gene to the nearer boundary of the antiSMASH region that lists it.

| Pair | Producer (assembly) | Result | Where the gene lies |
|---|---|---|---|
| fellutamide B, proteasome subunit (`inpE`, `ANIA_03493`) | *A. nidulans* | **candidate** | in `BGC_016_NC_066258.1`; 26.4 kb from the boundary, outside the core extent |
| lovastatin, HMG-CoA reductase (`ATEG_09965`) | *A. terreus* | **candidate** | in `BGC_002_NT_165939.1`; 44.5 kb from the boundary, outside the core extent |
| mycophenolic acid, IMP dehydrogenase (`mpaF`, `N7506_004685`) | *P. brevicompactum* | **locus not found** by the strict rule, **but the pipeline flags it**: an IMPDH marker match (988 bits, complete) with a second copy outside every BGC, `self_resistance_candidate` | in `BGC_030_NW_026623206.1`; 21.6 kb from the boundary, outside the core extent. The curated clusters map at 4 of 8 and 6 of 11 proteins (< 60 %): the assembly is another strain than MIBiG's |
| citreoviridin, F1-ATPase beta (`ATEG_09616`) | *A. terreus* | not a marker match: the protein is a marker whose copy is *fragmented* (counted only with `count_fragmented_matches`: then a candidate) | inside an antiSMASH region |
| aspterric acid, DHAD (`ATEG_04415`) | *A. terreus* | not a marker match (DHAD is no BUSCO marker) | inside an antiSMASH region |
| fumagillin, MetAP-2 (`AFUB_086160`) | *A. fumigatus* A1163 | not a marker match | inside an antiSMASH region |
| restricticin, CYP51 (`ANOM_001443`) | *A. nomiae* | not a marker match (CYP51 is no BUSCO marker of the class set) | inside an antiSMASH region |
| ligustrone A, RPL10 (`ligH`) | *P. paradoxum* | target not found: no gene of an antiSMASH region of the assembly carries a ribosomal-protein-L10 label | n/a |
| cladosporin, lysyl-tRNA synthetase | *C. cladosporioides* | target not found: no gene of an antiSMASH region carries a lysyl-tRNA synthetase label | n/a |
| echinocandin (sporiofungin) FKS1, pterrespiramide A ALS, cyclosporin A cyclophilin, restricticin CYP51 (*A. sclerotiorum*), lanomycin CYP51 | five producers | not measurable (no annotated assembly in the panel) | n/a |

So **two of six measured cases are candidates, both flank genes**; the mycophenolic acid gene is a third pair the pipeline flags but the strict rule does not count (the curated extent could not be mapped); no
documented pair is flagged inside a core extent.

## 4. Constants

`TOOL_DEFAULTS["self_resistance"]["calibration"]` records, for each constant, the measurement and the finding: `min_outside_copies` 1 and `count_fragmented_matches` False **measured and kept**
(raising either loses or adds one documented positive on n = 6), BUSCO's 85 % filter **not applied** (it removes both positives), the class-level lineage set **kept**, family-level suppression **not
built**. The cases are too few to move a constant; they confirm the starting values rather than set new ones. `rule_version` does not move: the rule is unchanged.

## 5. The release gate

`policies.P6.release_gate` (policies 1.61.0) holds the six records with their sha256 and, as data, `surface_requires: [1, 2, 3]` and `error_rate.approved: null`. `tests/test_resistance_calibration.py`
keeps it equal to the records and refuses a policies file that weakens it.

* A resistance call never contributes to role reconciliation, **open or closed** (the contract tests; the run record says so).
* **Measurements 1, 2 and 3 exist. The gate is nevertheless CLOSED**, because the second condition, *an error rate of measurement 1 that the project will state in print*, has no approved answer. The measured
  statement on the eleven genomes is "Of 16 genes the two-allele criterion flagged in curated fungal BGCs, 0 (0.0 %; 95 % interval 0.0-19.4 %) are curated by MIBiG as scaffold biosynthesis, tailoring or
  precursor biosynthesis genes, which is an error by construction, and 16 have no curated function, so MIBiG cannot say whether they are errors and the rate is a floor. None of the flagged genes carries a
  curated function. Of the 191 genes of 426 Ascomycota MIBiG entries that match a conserved single-copy marker, 5 carry a curated function and 5 of those are biosynthesis genes." It is a floor with an
  interval to 19 %, and measurements 3 and 4 say the flagged genes are mostly flank genes. Approval is `error_rate.approved: {by, date, record_sha256, statement_sha256}`; a re-measurement closes the gate
  again, and `gate_problems` refuses a decline or an approval that names another record. **The error rate of this record is not approved either** (policies 1.64.0; the answer of the earlier record named that record, so it was not carried to this one):
  `error_rate.approved` is `null`, the gate is closed and `error_rate.declined` records the answer with the sha256 of the record it answers. **The reason is that the measurement bounds the error
  rate in neither direction.** All 16 flagged genes are uncurated, so none can be shown to be an error and none can be shown to be right: over the flagged genes the rate is a floor of 0 of 16
  (interval to 19.4 %), and over the genes that carry a curated function it is 0 of 0, undefined. The limit is the reference, not the number of genomes — MIBiG curates a function for 152 of 3,934
  Ascomycota proteins, about 4 %, and 212 of the 220 candidates lie outside the core extent, where curation is sparsest — so more panel genomes would not open this gate. A printed "0 %" would be
  read as a measured accuracy. What would open it is a reference that can bound the rate: section 7 lists the references, what each can return and how many of the 220 candidates and the 16 flagged genes each reaches (the record above is unchanged by it: it rests on MIBiG alone).
* **Where a candidate lies.** Measurement 4's 212 of 220 flank candidates include the documented positives (fellutamide `inpE` 26.4 kb, lovastatin's HMG-CoA reductase 44.5 kb and the mycophenolic
  acid IMP dehydrogenase 21.6 kb from the nearer boundary of the region), so the two-allele test is NOT restricted to the core extent (no rule change, `rule_version` unchanged) and the position is written
  instead: `in_core_extent` on the cluster's candidate and on the gene's `self_resistance` block, worded in the web as "Inside / Outside the core extent"; a gene outside the core is the same candidate at E3.
* **What a user sees.** Closed (this release, and a dataset written before it): the genes' own Resistance cell and drawer rows (evidence rows) are drawn as before; the cluster's "Resistance candidates"
  block, the step page's "Resistance candidates" value and the overview table's column are **not drawn**. Open: all of them. The About page states the gate.

## 6. Unverified and waiting

* Five documented pairs wait for annotated assemblies of their producers (a Gene Prediction run, or a new assembly); *B. cinerea* and *P. rubens* wait for an input antiSMASH accepts as it stands.
* The documented-target panel needs InterProScan's rows (the default run of BGC Annotate): no gene was given the role `resistance_immunity` here, and the role is not measured.
* Detectors other than antiSMASH give other BGC spans and other yields.
* Section 7's counts are not measured for what its table marks "not measured" (MIBiG's outside-the-cluster verdict, CARD, FungAMR, the primary literature beyond the documented pairs).

To make the records again, per genome:
`funsuite bgc-mining <dir> --tools antismash --antismash-annotation-profile minimal --skip-bigscape --skip-mibig-blast --skip-corefinder --cpus 3 --output-dir <work>/runs` then
`funsuite bgc-annotate <work>/runs/<acc> --annotators self_resistance --cpus 3`; then `python tests/benchmark/resistance_calibration.py panel|m1|m2|m3|m4|m5|m6 --work <work> --write-record`
(`--genome <acc>` restricts measurement 6; `<work>/genomes/<acc>/<acc>.gbff` is the pinned download, unpacked). A new record changes its sha256 in `policies.P6.release_gate` and closes the gate until the
error rate is approved again.

## 7. Which reference can bound the error rate

Measurement 1 asks whether the genes the two-allele criterion flags are wrong, and MIBiG, its only reference, curates a function for none of the 16 flagged genes. This section asks which other reference could
say. It counts; it does not measure an error rate, writes no record under `resources/` and changes no rule, constant or gate. Counted on 2026-12-04 over the 220 candidates of the eleven-genome runs and the 16 genes of
measurement 1, with the installed Swiss-Prot Fungi 2026_03, MIBiG 5.0rc1, MITE 1.32, FunBGCs 2026-10-02, PHI-base 4.19 and TCDB (snapshot 2026-11-04).

### 7.1 The claim and the three verdicts

A flagged gene is a conserved single-copy gene with a second copy outside every BGC, and the output says it may protect the producer from the cluster's product. A gene can sit in a cluster for three reasons: it protects
the producer (a resistant copy of the product's target, or a protective enzyme or pump), the product's own pathway uses it (scaffold, tailoring or precursor supply: a recruited copy of a primary-metabolism enzyme), or it is a
bystander of the span. The claim is wrong in the last two cases. Every candidate is a conserved essential gene by construction, so a generic housekeeping function ("phosphofructokinase", "tubulin") says nothing:
a resistant target copy and a bystander have exactly that function. What decides is what a reference says about the relation between the gene and the compound. A reference returns one of three verdicts for one gene:

* **Error:** it states, for this very gene, that the gene is a step of the compound's biosynthesis (MIBiG's Scaffold biosynthesis, Tailoring or Precursor biosynthesis; a MITE entry; a Swiss-Prot sentence that names the
  gene and gives it a step of the cluster's pathway), or that the gene lies outside the extent of the cluster the reference curates (MIBiG only: not measured here, see 7.3).
* **Confirmation:** it states, for this very gene, that it protects the producer from the cluster's compound or is that compound's target (MIBiG's Resistance/immunity; a Swiss-Prot sentence about the gene that names
  self-resistance or immunity, or resistance in the context of a gene cluster; an experiment of the primary literature of a documented pair).
* **Undetermined:** everything else: a generic function; a regulation, transport or other function (neither a pathway step nor protection); a pathway of primary metabolism (a "part of the ergosterol biosynthesis
  pathway" cannot be told from the cluster's own); a reference that contradicts itself; a homologue; and the two weaker readings of a Swiss-Prot entry below. An undetermined gene is in no denominator.

**Three grades of a Swiss-Prot statement.** `stated`: an unhedged sentence that names the gene (its own symbol or locus tag; a sentence of resistance may also name no gene at all) and gives it a step or protection. Only a
`stated` sentence is a verdict. `hedged`: such a sentence exists only with a hedge word of the claim reader's list ("might", "could", "possibly") or with Swiss-Prot's "(Probable)" or "(Potential)" qualifier. `membership_only`:
an enzyme that is part of the cluster, with no sentence that gives the gene a step. Swiss-Prot prints the membership sentence ("part of the gene cluster that mediates the biosynthesis of X") for every gene of a cluster, the resistance gene
included, and the EC number of a cluster enzyme is a curator's inference or a transfer by similarity (ECO:0000305, 0000250 or 0000255 on every one of them), so neither says what the gene does. A `hedged` or `membership_only` gene
is undetermined and counted apart (`+hyp`, `+mem` below), so the table can say "3 stated, up to 7 if hypotheses and bare membership were counted".

The rate a reference can bound is `errors / (errors + confirmations)` over the genes it returns a verdict for (Wilson 95 % interval), and it describes those genes only: a gene has a verdict because someone studied it, and
only a documented positive can be confirmed, so the genes with a verdict are not a sample of the flagged ones.

### 7.2 The entry of this very gene

A reference sequence is the entry of a candidate when it belongs to the same species as the genome (NCBI species; the binomial of the organism name when an entry carries no taxon id), the DIAMOND alignment has at least
95 % identity and 90 % coverage of both sequences (the thresholds measurement 1 uses to say a curated protein is present in an assembly), and no other protein of the genome's proteome matches the candidate at those thresholds
(no candidate has one here). A hit below those thresholds, an E-value of 1e-5 and 50 % coverage of both, is a homologue and returns no verdict; a near-identical hit of another species (four gene and reference pairs) is reported
apart and never counted. A Swiss-Prot entry is read from what the installed table carries: the FUNCTION text, the EC numbers, the gene names and the claim categories with experimental evidence (no keywords, no PATHWAY or
MISCELLANEOUS comment, no locus tag: the candidate's own locus tag is added to the names a sentence may call the gene by). The sentences, the hedge words and the negations are those of the claim reader that built the table
(`refhits_claims`, `function_sentence_patterns.yaml`); a step is a sentence that names the gene and says something is made or transformed (the reader's catalysis verbs and transformation nouns, or "biosynthesis", "generation",
"synthesis", "production", "formation", "assembly"), and it is no denial and no statement of resistance. A cluster entry repeats the cluster's narrative, so a sentence counts for a gene only when it is about that gene.

**How the rule was made, and by whom.** The text rule was fixed after the sixteen same-gene Swiss-Prot entries had been read, and the sixteen were read by one reader; the grade of each entry was checked against a reading of the
full text made before the rule was written, and agrees with it. An enzyme that is part of a cluster is not called an error for that alone (it is the `membership_only` grade): an error is a sentence that gives the gene a step.

### 7.3 The table

Entries are the genes with an entry of this very gene; `err` and `conf` are the verdicts (stated) counted over those entries; `+hyp` and `+mem` are the undetermined genes that lean to an error. The 16 flagged genes of measurement 1
include two (`ATEG_07332`, `Pc16g10690`) that lie outside every antiSMASH region (measurement 1 counts a curated cluster as a BGC), so they are searched too and are not among the 220.

| Reference | Verdicts it can return at all | 220: entries | err | +hyp | +mem | conf | undet | 16: entries | err | +hyp | +mem | conf | undet |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MIBiG (installed, 5.0rc1) | error, confirmation | 15 | 0 | 0 | 0 | 0 | 15 | 16 | 0 | 0 | 0 | 0 | 16 |
| **Swiss-Prot Fungi (installed, 2026_03)** | error, confirmation | **16** | **3** | 3 | 1 | **2** | 11 | **10** | **3** | 3 | 1 | **1** | 6 |
| MITE (installed, 1.32) | error | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| FunBGCs (installed) | none: membership of a characterised cluster and a curated name, and no name of its 6,425 proteins mentions resistance | 15 | 0 | 0 | 0 | 0 | 15 | 11 | 0 | 0 | 0 | 0 | 11 |
| PHI-base (installed, 4.19) | none: its chemistry-target phenotypes name no chemical (none of the 3 entries carries one) | 3 | 0 | 0 | 0 | 0 | 3 | 1 | 0 | 0 | 0 | 0 | 1 |
| TCDB (installed) | none: a family and its substrates | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Primary literature of the 14 documented pairs | confirmation only (a list of positives) | 3 | 0 | 0 | 0 | 2 | 1 | 2 | 0 | 0 | 0 | 1 | 1 |
| Bacterial resistance proteins (NCBI AMRFinderPlus 2026-10-29.1, 10,160 proteins, by path) | none: no sequence of another kingdom is the entry of a fungal gene | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Orthogonal in-silico test (the gene's family and its paralogue outside the cluster) | none: it measures agreement of two rules of this pipeline, not truth | not computed | | | | | | | | | | | |
| CARD, ResFinder, MEGARes | none for the same reason | not measured: CARD's terms prohibit use by commercial organisations without written permission (read 2026-12-04), so nothing was downloaded; ResFinder and MEGARes were not fetched | | | | | | | | | | | |
| FungAMR (fungal resistance mutations, hosted by CARD) | none for most of the 220: it lists drug-target mutations of pathogens (the candidates hold no CYP51 or SDH gene, one HMG-CoA reductase and three tubulins) | not measured: no protein FASTA was found, and it is hosted under CARD's terms | | | | | | | | | | | |
| MIBiG, outside the curated extent | error | not measured: it needs the curated entries' proteins searched against every proteome, and the kept mapping of the record was overwritten by a later run | | | | | | | | | | | |

Other counts: 157 of the 220 have a Swiss-Prot homologue only, 47 none; MIBiG lists 16 of 16 flagged genes in a curated cluster, so measurement 1's mapping and this one agree; the AMRFinderPlus proteins align to 30 of the 220
candidates as homologues (22 of them to one ABC-transporter family) and to 1 of the 16.

**What Swiss-Prot Fungi says about each of the 16 same-gene entries** (a gene with two entries is read from both). Stated errors, three: the fatty acid synthase beta subunit `atnM` (`ANIA_07873`: "The first step of aspercryptin
biosynthesis is the generation of the fatty acid precursors ... by the FAS subunits atnF and atnM"), the aminotransferase `atnH` (`ANIA_07878`: "converted to the alpha-amino fatty acids by the PLP-dependent aminotransferases atnH or
atnJ"; the sentence before it says the precursors are "likely transformed ... in three steps") and the gamma-glutamyl cyclotransferase `gliK` (`AFUB_075750`: "processed by the gamma-glutamyl cyclotransferase gliK to remove both
gamma-glutamyl moieties"). Hypotheses, three: the esterase `inpF` (`ANIA_03494`: "InpF might be involved in the release and transfer ...") and the two fatty acid synthase subunits of the gramillin cluster, which the entry names by
their locus tags (`FGSG_00036`, `FGSG_11656`: "could be initiated by a fatty acid synthase composed of the alpha and beta subunits ... (Probable)"). Bare membership, one: the thioesterase `atnL` (`ANIA_07874`: the membership sentence and the
protein name "Probable thioesterase" only). Confirmations, two, both stated: the proteasome subunit `inpE` (`ANIA_03493`: "The inp cluster-encoded proteasome subunit inpE confers resistance to internally produced fellutamides") and the
mycophenolic acid IMP dehydrogenase `mpaF` (`N7506_004685`, not among the 16: "Does not play a role in the biosynthesis of MPA, but is involved in self resistance to MPA", a sentence that names no symbol and no other gene). Nothing
settled: `ATEG_09965` (HMG-CoA reductase: the entry describes the ergosterol pathway), `FGSG_02323` (a cluster transcription factor), `AFUB_016580` (sidI: "part of the siderophore biosynthetic pathway", no gene-cluster wording, so
its stated step is not read as the cluster's), `AFUB_086280` (ftmI: denied a biosynthetic role), `AFUB_086810` (tubulin), `AFUB_094720` (a beta-glucosidase), `AFUB_094820` (fsqE, an ABC transporter whose self-protection is hedged).
Six flagged genes have no entry of their own (homologues only): `ATEG_03562`, `FGSG_02400`, `FGSG_03966`, `AFUB_086070`, `ATEG_07332`, `Pc16g10690`. The table's claim reader finds no experimentally evidenced activity
claim for any of the three stated errors (their literature is filed as pathway membership).

**What this gives, called what it is.** Over the 16 flagged genes of curated clusters the survey gives a floor on the error: at least 3 of 16 (18.8 %, Wilson 95 % interval 6.6 to 43.0 %) are enzymes the entry says do a step of
the cluster's own pathway, and 1 is the documented resistance gene; up to 7 of 16 (43.8 %, 23.1 to 66.8 %) if the three hypotheses and the bare membership were counted. Among the 4 flagged genes with a verdict, 3 are errors (75 %, 30.1 to 95.4 %);
over the 220 candidates, 3 of the 5 genes with a verdict (60 %, 23.1 to 88.2 %). **This is not an error rate of the candidates:** 215 of the 220 candidates have no verdict from any installed reference, the one verdict
outside the flagged set is the mycophenolic acid gene, and the genes any reference can judge are the genes of a few well-studied clusters. **The intervals overstate the precision:** they treat genes as independent, and the three stated
errors lie in two clusters (aspercryptin, gliotoxin), the five genes with a verdict in four (adding fellutamide B and mycophenolic acid), the seven of the looser count in four (adding gramillin and fellutamide B).

### 7.4 What it would cost to reach more genes

The 220 candidates come from 371.8 Mb of eleven genomes; one genome costs on average 9.1 minutes at 3 CPUs (mining 4.5, annotation 4.6), 20 MB to download and 203 MB of results. Swiss-Prot Fungi returned 5 stated
verdicts in 11 genomes (0.45 a genome; any in 3 of them: 3 in *A. nidulans* FGSC A4, 1 in *A. fumigatus* A1163, 1 in *P. brevicompactum*). A genome of a species already run adds none (the same entries). An interval of plus or
minus 10 points around the rates seen (0.6 to 0.75) needs 72 to 92 genes with a verdict: 158 to 202 new species at the mean yield (24 to 31 hours, 32 to 41 GB of results), or 24 to 31 at the best yield measured (3 a genome;
3.6 to 4.7 hours, 5 to 6 GB). The unit that matters is the cluster (the stated errors lie in two), so these are minima, and what a species yields is not known before it is run.

### 7.5 What would open the gate and what would not

The gate asks for an error rate that the project will state in print. Swiss-Prot Fungi is the only installed reference that returns verdicts for the flagged genes, and it gives a floor over the genes of characterised
clusters (above), not a rate over the 220 candidates, 215 of which no installed reference can judge. **Would not open it:** more panel genomes of species MIBiG and Swiss-Prot do not curate; MIBiG alone (its function categories are empty for the
flagged genes); MITE, FunBGCs, PHI-base and TCDB (no entry, or no verdict to return); the literature of the documented pairs (a confirmation for 2 of the 220 and no negative); the bacterial resistance databases; the
orthogonal in-silico test, which agrees with the criterion by construction. A new record, if one is warranted, needs its own measurement and a new answer for the gate (a re-measurement makes the answer on record stale).

### 7.6 The command

Read-only on the kept work directory (the `--work` of the eleven-genome measurement) and on the installed references; it needs DIAMOND from the `funsuite-mibig-blast` environment, at most 2 CPUs, a few MB of scratch.
The installed references (refhits, PHI-base, TCDB), the BUSCO sets and the taxonomy are found the way the package finds them (`FUNSUITE_<TOOL>_DIR`, else `third_party/<tool>` of the checkout), so in a checkout with an
installed `third_party/` the one variable to name is the aligner's environment:

```
FUNSUITE_MIBIG_BLAST_ENV=<funsuite-mibig-blast env> \
    python tests/benchmark/resistance_calibration.py survey --work <work> --threads 2 --json <survey.json> [--external amrfinderplus=<AMRProt.fa>]
```

It prints the table above and writes it, with one row per gene and reference (the grade and the sentence's reason on every Swiss-Prot verdict), to `--json` (never under the package's resources or the work directory). It stops
with the command to run when the work directory, a kept run, an installed reference or the aligner is missing. `--refhits-dir`, `--phibase-dir` and `--tcdb-dir` name another installation. `--external NAME=FASTA` (repeatable)
searches a protein FASTA from outside the installation for homologues; the AMRFinderPlus file is
`https://ftp.ncbi.nlm.nih.gov/pathogen/Antimicrobial_resistance/AMRFinderPlus/database/latest/AMRProt.fa` (NCBI places no restriction on the use of its data), and it is not kept. DIAMOND runs through the script's own `blastp`,
as in every other command of the script. The rules are in `tests/benchmark/resistance_reference_survey.py`; the test is `tests/test_resistance_reference_survey.py`.

## 8. Would excluding the cluster's own enzymes improve the candidates?

Section 7 found that some genes the two-allele criterion flags in curated clusters are enzymes the cluster's own pathway uses (3 stated by Swiss-Prot Fungi among the 16 flagged genes). This section measures whether a signal the pipeline
already holds would remove such genes without removing the documented resistance genes. **It is a measurement and a prepared decision: it changes no rule, threshold, policy, gate or record, and adopting a variant is a separate
change.** Every variant below was conceived after the three errors were known, so "removes 3 of 3" would describe a fit and never a validation, and five verdicts cannot validate a rule. What the counts can show is a variant's
cost (documented genes lost, candidates removed) and whether an independent signal exists at all. **The tables of this section were measured under annotation policies 1.64.0 and stay as measured.** One of the roles
they report, `mpaF`'s, was a defect of the role rule that this measurement found and that policies 1.65.0 corrected (section 8.3 names it, section 8.8 gives the rows again).

### 8.1 The variants

Each is one sentence a policy could carry, with the fields it reads. The population is the 220 candidates of the kept eleven-genome runs (the candidate calls are those of the full runs; no variant changes which genes the
two-allele test calls). A biosynthetic role is `scaffold_biosynthesis`, `tailoring` or `precursor_biosynthesis`.

| Variant | A candidate is excluded when | Fields read |
|---|---|---|
| `D`, detector label | a BGC Mining detector labels its gene biosynthetic | `bgc_mining.json` `bgcs[].genes[]`: `function` is `biosynthetic` or `biosynthetic-additional`, or `is_core`, or `is_tailoring` |
| `D-core`, core call only (*added after the labels of the eight known genes were read*) | its gene carries a core call | `function == "biosynthetic"` or `is_core` |
| `R-independent`, final role without the genome's own references | its final role is biosynthetic when every reference hit of the genome's own strain or species is left out | `GeneAnnotation.role` of a reconciliation that leaves out the resistance track's rows and the `ref_hit` rows with `qualifiers.non_independent` (taxon relations R0 to R2: the rule that gives `level_independent`) |
| `R-reference`, the role that exists only through such a reference | its role is biosynthetic and stops being so once those rows are left out | the same two reconciliations; it also says whether `characterized_references` lists a same-gene entry |
| `E`, control | its protein class is an enzyme class, or its accepted EC is not empty | `GeneAnnotation.protein_class` (class map `enzyme: true`), `GeneAnnotation.ec` |
| `+P`, panel guard (each variant again) | (it stays a candidate when) its documented-target panel matched | `target_panel_status == "matched"` of the candidate's row |

`R-independent` and `R-reference` are two parts of one question and are **never added together**. `R-reference` is circular against section 7's verdicts (the same entries decide both) and does nothing in a genome nobody has studied:
it may be a sound production rule, but these numbers cannot validate it. A variant is decided for a gene only when the fields it reads were recorded; a gene it cannot decide is counted apart (`undec.`), never as kept or removed. The
kept runs hold detector labels and nothing else: no role, class, EC or InterProScan row, and every kept panel status is `not_read` (the run annotated with `self_resistance` alone). So the kept runs decide `D` and `D-core` and cannot decide `+P`,
`R`, or `E`; the clusters annotated for this section (8.3) decide those on a few clusters.

### 8.2 Tier A: the kept trees, all 220 candidates (no new run)

`left` is what the variant keeps; `flagged left` counts the 14 of the 16 flagged genes of measurement 1 that are candidates (the other two lie outside every antiSMASH region, are no candidate of these runs, and no
variant touches them); `strict kept` is the strict recalls of measurement 2 that stay (of 2) and `documented kept` the documented pairs the pipeline flags that stay (of 3: `inpE`, lovastatin's HMG-CoA reductase `ATEG_09965`,
the mycophenolic acid IMP dehydrogenase `mpaF`); the last columns are the genes the variant removes, by what section 7 says of them (`err` stated errors, of 3; `hyp` hypotheses, of 3; `mem` bare membership, of 1; `conf`
confirmations, of 2; `other` a Swiss-Prot entry no sentence grades; `none` no entry of the gene).

| Variant | Candidates left (of 220) | Flagged left (of 14) | Strict kept (of 2) | Documented kept (of 3) | Removes: err | hyp | mem | conf | other | none |
|---|---|---|---|---|---|---|---|---|---|---|
| `D` | 176 (44 removed, 20 %) | 10 | 1 | 2 | **0** | 1 | 1 | 0 | 2 | 40 |
| `D-core` (added) | 212 (8 removed, 3.6 %) | 14 | 2 | 3 | **0** | 0 | 0 | 0 | 0 | 8 |
| `D` + `+P`, `D-core` + `+P` | cannot be decided: every kept panel status is `not_read` (44 and 8 genes would be removed) | | | | | | | | | |

What the rows behind the numbers say. `D` removes 36 genes labelled `biosynthetic-additional` and 8 with a core call, none by the tailoring label (no candidate carries it), across the eleven genomes (1 to 8 a genome). **It removes none of the three
stated errors:** `atnM`, `atnH` and `gliK` are labelled `other` (`atnM` is listed by no detector at all: it lies inside the BGC's envelope without being in any detector's prediction). The two flagged genes it removes with a graded entry are `atnL`
(bare membership) and `FGSG_11656` (a hypothesis), and a third flagged gene, `AFUB_086070` (an acyl-CoA synthetase with no entry). **It removes a documented positive:** lovastatin's HMG-CoA reductase is labelled `biosynthetic-additional`
(strict recall 1 of 2, documented 2 of 3), and the other `other`-entry gene is `AFUB_016580` (sidI, a siderophore step the entry does not tie to a cluster). `inpE` and `mpaF` are labelled `other` and stay. The 40 genes with no entry
are mostly a few families: HMG-CoA lyase (7), a thioesterase-like superfamily protein (5), AMP-binding enzymes (3), fatty acid synthase beta subunits (4), glutamyl-tRNA amidotransferase, urease and acyl-CoA synthetase (2 each). `D-core` costs
less and removes nothing section 7 grades: six of its 8 genes are HMG-CoA lyase, whose conserved copy antiSMASH's rule calls a core gene, one an ABC transporter and one a gluconokinase. Neither variant uses a role.

### 8.3 Tier B: the final role, on the smallest real input

**What was looked for first.** A kept tree that already holds a default-annotator run of one of these strains or species: none was found. The kept eleven-genome runs hold `self_resistance` rows alone; the 368 kept Starship runs and the kept
*F. avenaceum* replays hold no gene of these genomes (the locus tags that matched a search are names of reference hits). An *A. fumigatus* Af293 tree would not have replaced the A1163
assembly unless the gene were shown to be the same protein.

**What was run.** BGC Annotate (`funsuite bgc-annotate`, the step's own code) on `reduce`'s copy of the kept BGC Mining reports, which holds only the clusters of the graded and documented genes and nothing else of the genome: aspercryptin and
fellutamide B (*A. nidulans* FGSC A4, 47 proteins), gliotoxin (*A. fumigatus* A1163, 26), lovastatin (*A. terreus* NIH2624, 33), mycophenolic acid (*P. brevicompactum*, 24) and gramillin (*F. graminearum* PH-1, 24): 154 proteins. The candidate calls are
the kept full runs' (cutting the BGC set changes what "outside every BGC" means, so `self_resistance` was not run); only the roles, with the evidence behind each, come from this run. Replaying reconciliation on the kept rows
(`roles`) reproduces the run's role for every gene before any variant is read from it. Limits: 3 CPUs and 60 minutes of wall time in all, on a machine whose load average was 25 to 50 (another run was using it); an Apple-silicon laptop under emulation.

| Annotator | *A. nidulans* | the four other assemblies | Why it was left out where it was |
|---|---|---|---|
| `antismash_harvest`, `context_ingest`, `reference_homology` (DIAMOND against MIBiG 5.0rc1, MITE, Swiss-Prot Fungi, FunBGCs), `eggnog_mapper`, `dbcan`, `merops`, `tcdb`, `phibase`, `curated_match` | ran | ran | |
| `interproscan_ingest` (InterProScan 6.0.3.0, 20 members with SignalP-Euk and Phobius, SMIPS), `transcription_factors`, `catalytic_integrity`, `p450` | **ran** (InterProScan 1,816 s at 2 CPUs for 47 proteins) | **not run** | InterProScan has a start-up of 20 to 25 minutes a genome that does not shrink with the protein count: it fitted once. Its rows are read here only for *A. nidulans*, and **they change roles** (below), so the other four assemblies' roles are provisional |
| `kofamscan` | not run | ran for *A. fumigatus* only (914 s for 26 proteins on one CPU), not run for the other four | 35 s a protein on one CPU. A KO can lower a biosynthetic role only through the eight KOs of the arsenic, chromate and formaldehyde classes of the class map (they rank above the tailoring enzyme classes); none of the graded genes is an enzyme of those classes |
| `virulence_families` | not run | not run | needs `merops` and `interproscan_ingest` in one run; it gives the role `virulence` only |
| `localization` (DeepLoc), `ec_predictor_hitec`, `contp`, `effector_predict`, `host_localization`, `funvfpred` | not run | not run | localization rows never set a role; HIT-EC and ConTP are machine-learning rows that never set a role alone (policy P3); the last three are host-gated and ask for a declared host, so they record themselves `not_requested` |
| DeepTMHMM2 (an InterProScan member) | left out (`--no-deeptmhmm2`) | | its topology reaches the transport reading only |
| `self_resistance` | not run | not run | see above |

`R-independent` and `R-reference` need the pipeline's own taxon relations (the genome's NCBI taxon is recorded for all five assemblies; no reference hit had an unassessed relation). The `E` control reads the accepted ECs, which
the missing `hitec` and `kofamscan` voters could have raised (fewer ECs are accepted here than in a full run); its class arm is not affected.

**What InterProScan adds, measured on *A. nidulans* (the same 47 proteins with and without its rows, reconciliation replayed).** It changes the role of 15 of the 47 genes and the biosynthetic status of 5 (four non-candidates take a class role;
the candidate `inpF` takes `tailoring` through its own entry once it counts as an enzyme), and it gives `atnM` an independent biosynthetic role (below). So the roles measured without it are lower bounds on the biosynthetic share.

**The final role of the genes section 7 graded or a documented pair names, and of the other candidates of these clusters** (`variants`, the second table of each arm; "detector" is `bgc_mining.json`'s label of the gene; "basis" is what gave the role;
"independent" is the role once every reference hit of the genome's own strain or species is left out; the *A. nidulans* rows are the run with InterProScan, the others without it):

| Gene (section 7's class) | Detector label | Final role, and what gave it | Independent role | Panel |
|---|---|---|---|---|
| `gliK` `AFUB_075750` (stated error) | other | `tailoring`: its own Swiss-Prot entry (E9R9Y3, "part of the gene cluster that mediates the biosynthesis") on an enzyme with no class | `other_enzymatic` (EC 4.3.2.- accepted) | not read |
| `atnM` `ANIA_07873` (stated error) | other | `scaffold_biosynthesis`: SMIPS's core call `trans-AT` (without InterProScan: `tailoring` from its own entry Q5AV07) | `scaffold_biosynthesis`: the SMIPS call needs no reference | no match |
| `atnH` `ANIA_07878` (stated error) | other | `tailoring`: its own entry (Q5AV02) | `other_enzymatic` (EC 2.6.1.-) | no match |
| `FGSG_00036`, `FGSG_11656` (hypotheses) | other, biosynthetic-additional | `tailoring`: their own entries | `unknown_conserved` | not read |
| `inpF` `ANIA_03494` (hypothesis) | other | `tailoring`: its own entry (Q5B7I6) once InterProScan has run (`other_cellular` without) | `other_enzymatic` | no match |
| `atnL` `ANIA_07874` (bare membership) | biosynthetic-additional | `other_cellular`: its own entry, an enzyme with no sign of being one | `unknown_conserved` | no match |
| `inpE` `ANIA_03493` (**documented**, confirmation) | other | `other_enzymatic`: the class `peptidase` (EC 3.4.25.1) | `other_enzymatic` | **matched** |
| lovastatin's `ATEG_09965` (**documented**) | biosynthetic-additional | `other_enzymatic`: enzyme evidence with no role-giving class (EC 1.1.1.34) | `other_enzymatic` | not read |
| `mpaF` `N7506_004685` (**documented**, confirmation) | other | `tailoring`: its own entry (F1DBB2) | **`tailoring`**: the entry of the *P. roqueforti* ortholog `W6QIT2` (92 % identity, a congeneric species, no donor) says the same | not read |
| `ATEG_09957`, `N7506_004692` (no entry) | other | `unknown_conserved`: family or orthology evidence only | `unknown_conserved` | not read |

**Two things in this table were read in the rows before they were written.** (1) `mpaF` keeps a biosynthetic role without any reference of the genome's own species: Swiss-Prot's *P. roqueforti* entry `W6QIT2` is a confirmed reference at 92 % identity (taxon relation R3, not a donor),
and reconciliation's cluster-membership route gives `tailoring` to a gene with no class whose confirmed reference says it is "part of the gene cluster that mediates the biosynthesis". **Both entries (`F1DBB2` and `W6QIT2`) also say "Does not play a role in the biosynthesis of MPA, but is involved in self resistance to MPA":**
the route reads the membership sentence and not the denial that the survey's rule reads (section 7.2), so a documented resistance gene is given the biosynthetic role. That was a defect of the role rule, outside this section and unchanged in these tables, which were measured under policies 1.64.0: policies 1.65.0 reads the denial, and section 8.8 gives `mpaF`'s role and the counts that depend on it again. (2) `atnM`'s independent role is a
SMIPS call, which a rule-based miner makes from the protein's domains; it is independent of the genome's references and of any entry of the gene, and it exists only once InterProScan has run. No other graded gene has an independent biosynthetic role in either arm.

### 8.4 The variants on the annotated clusters

`variants --roles` decides `R` and `E` on the 12 candidates of the five clusters (9 of the 14 flagged genes that are candidates, 3 documented genes, 3 stated errors). Each variant is shown for the arm without InterProScan (the same annotators for every assembly) and, where it differs, for the arm that adds InterProScan's rows for *A. nidulans* (`roles --interproscan-from`; `atnM` and `inpF` change). `Excludes` is what the variant removes from the 12.

| Variant | Arm | Excludes (of 12) | Stated errors removed (of 3) | Hypotheses (of 3) | Bare membership (of 1) | Documented kept (of 3) | Strict kept (of 2) |
|---|---|---|---|---|---|---|---|
| `D` | either | 3 (`atnL`, `FGSG_11656`, lovastatin's `ATEG_09965`) | 0 | 1 | 1 | 2 | 1 |
| `D-core` | either | 0 | 0 | 0 | 0 | 3 | 2 |
| `R-independent` | without InterProScan | 1 (`mpaF`) | **0** | 0 | 0 | 2 (loses `mpaF`) | 2 |
| `R-independent` | with InterProScan for *A. nidulans* | 2 (`atnM`, `mpaF`) | 1 (`atnM`) | 0 | 0 | 2 (loses `mpaF`) | 2 |
| `R-reference` (circular) | without | 5 (`gliK`, `atnM`, `atnH`, `FGSG_00036`, `FGSG_11656`) | 3 | 2 | 0 | 3 | 2 |
| `R-reference` (circular) | with | 5 (`gliK`, `atnH`, `inpF`, `FGSG_00036`, `FGSG_11656`) | 2 | 3 | 0 | 3 | 2 |
| `E` (control) | without | 7 | 3 | 2 | 0 | **1** (loses `inpE` and lovastatin's) | 0 |
| `E` (control) | with | 7 | 3 | 2 | 0 | 1 | 0 |
| `+P` on any of them | with | see below | | | | | |

Every row is `variants`' own count (the tables are in its output), as measured under policies 1.64.0: the two `R-independent` rows that lose `mpaF` do so through the role rule's defect (section 8.3), and section 8.8 gives them again under 1.65.0. `D` and `D-core` remove the same genes in both arms. **`+P`** changes a count only for a gene whose panel was read: with InterProScan for *A. nidulans* the panel matched `inpE` alone (the family of the proteasome subunit), so `E +P` keeps it (documented 2 of 3) and `R-independent +P` still removes `atnM`; for the four other assemblies the panel was not read, so a gene a variant would exclude is *undecided* under `+P` (1 to 7 genes a variant, the `undec.` column), never kept and never removed. The guard keeps the documented genes by construction (the panel lists the documented configurations), so it cannot be validated by them.
**These are 12 candidates in five clusters chosen because they hold the graded genes: the counts show what each variant does to those genes, never a rate over the 220.** `R-reference` removes the three stated errors without InterProScan and two with it, and none of the three documented genes, but
by construction (the entries that grade a gene as an error are the entries that give it the role): it is the survey's verdict read a second time, not a second source. One more fact the rows show: the in-BGC copy of each flagged gene scores 37 % (`gliK`) to 89 % (`inpF`) of its marker's best copy (`atnM` 55 %, `atnH` 71 %, `inpE` 64 %, lovastatin's 65 %, `mpaF` 96 %), so the
copy's score fraction does not separate errors from documented genes either (measurement 3's 85 % filter already costs all of them; this reading was made after the outcomes were seen).

**Timings (this laptop, under load).** `reference_homology` 36 to 41 s a tree (the databases load), `eggnog_mapper` 69 to 100 s (601 s once, under memory pressure), `dbcan` 94 to 126 s, `merops`, `tcdb`, `phibase` and `curated_match` seconds, `kofamscan` 914 s for 26 proteins,
InterProScan 1,816 s for 47 proteins, `transcription_factors`, `catalytic_integrity` and `p450` 10 s together on the cached run, reconciliation under a second.

### 8.5 Tier C: what the whole panel would cost (not run)

Deciding `R` and `E` for every candidate needs the default annotators on the BGC genes of the eleven genomes: 12,655 genes in 719 BGCs (947 *A. fumigatus* A1163, 626 *C. cladosporioides*, 1,310 *A. nidulans*, 867 *B. cinerea*, 1,707
*A. terreus*, 704 *Z. tritici*, 1,308 *P. rubens*, 1,078 *F. graminearum*, 1,525 *A. nomiae*, 1,603 *P. brevicompactum*, 980 *P. paradoxum*). The candidate calls are not remade (they come from the kept runs), so the
`self_resistance` annotator is not run. `funsuite bgc-annotate` writes into the sample directory it is given, so the run is made on the copy `reduce --all-bgcs` writes (a clone of the kept BGC Mining reports, no new
disk until a file is rewritten); the kept runs are never written.

```
python tests/benchmark/resistance_calibration.py reduce --work <work> --out <annotated> --all-bgcs
for a in $(ls <annotated>); do
  funsuite bgc-annotate <annotated>/$a --annotators antismash_harvest,interproscan_ingest,context_ingest,reference_homology,eggnog_mapper,dbcan,merops,tcdb,transcription_factors,catalytic_integrity,p450,phibase,curated_match \
      --no-deeptmhmm2 --cpus <n> --timeout-min 10080 --log-dir <logs>
done
python tests/benchmark/resistance_calibration.py roles --reduced <annotated> --json <roles.json>
python tests/benchmark/resistance_calibration.py variants --work <work> --survey <survey.json> --roles <roles.json> --json <variants.json>
```

(`<survey.json>` is section 7's `--json`; the annotator list is the one run here for *A. nidulans* (without `localization`, `ec_predictor_hitec`, `contp`, `virulence_families`, `kofamscan` and the host-gated annotators, and with DeepTMHMM2 left out of the InterProScan run, as it ran here; drop `--no-deeptmhmm2` and add the others for the full default set). `--timeout-min`
stops a step at that many minutes. A step that is stopped caches what finished, so the same command resumes.) **Cost.** InterProScan is the part that matters. Measured here: 1,816 s for 47 proteins at 2 CPUs under load (the 37-protein gliotoxin slice of an earlier measurement took 27 minutes without the deep-learning
members), and, from the earlier genome-wide measurement (1,248 proteins, 8.0 hours with all members of which TMbed 181 and DeepTMHMM2 132 minutes; the executor runs one task at a time in 8 GB), about 8 s a protein for the other members plus a start-up of 20 to 25 minutes a genome that does not shrink with the protein count:
about 28 hours for 12,655 proteins and 4 hours of start-up for 11 genomes on that laptop, DeepTMHMM2 left out. The annotators that need no InterProScan are cheap beside it: `reference_homology` (36 to 41 s a tree), `eggnog_mapper` (69 to 100 s for 24 to 47 proteins), `dbcan`
(94 to 126 s), `merops`, `tcdb`, `phibase` (seconds). `kofamscan` (35 s a protein on one CPU, 123 CPU-hours for the panel) is the one left out for cost. The Linux host runs it natively and with more CPUs; no timing of it is claimed here. The disk need is small (a tree's evidence tables and InterProScan's JSON, about 380 MB for 1,248 proteins).

### 8.6 The decision, prepared and not taken

What each variant removes, what it costs, whether its signal is independent of the reference, and a recommendation. **The variants were conceived after the three stated errors were known, so "removes 3 of 3" is a fit and never a validation; five verdicts (three errors, two confirmations) cannot validate a rule, and no variant is called validated here.**
What the numbers can show is a variant's cost and whether a signal exists at all. The costs are over the 220 candidates for `D` and `D-core` (Tier A) and over 12 candidates of five clusters for the rest (Tier B): the whole-panel cost of `R` and `E` is Tier C and was not measured.

| Variant | Removes | Costs | Independent of the references? | Recommendation |
|---|---|---|---|---|
| `D` | 44 of 220 (20 %): none of the 3 stated errors, 1 of 3 hypotheses, the bare membership | lovastatin's HMG-CoA reductase, a documented gene (strict recall 1 of 2, documented 2 of 3), and 40 genes nobody graded | yes (the detectors read the genome) | **Do not adopt.** It misses what it is meant for (the three errors are labelled `other`) and removes a documented gene |
| `D-core` (added) | 8 of 220 (3.6 %): nothing section 7 grades; six are a conserved HMG-CoA lyase that antiSMASH's rule calls a core gene | none among the documented genes | yes | **Do not adopt for this purpose** (it removes no cluster enzyme anyone graded); the HMG-CoA lyase calls are a detector matter of their own |
| `R-independent` | without InterProScan: nothing graded wrong (0 of 3 errors); with it, `atnM` (1 of 3), through a SMIPS call | **`mpaF`, a documented gene** (documented 2 of 3; strict 2 of 2 stay), because the cluster-membership route gives it `tailoring` from a congeneric ortholog's entry (policies 1.64.0: section 8.8 gives the cost under 1.65.0); and an unknown number of the 220 | yes (no reference of the genome's own species) | **Do not adopt.** It removes one of three errors and a documented gene, on 12 candidates; a rule that costs a documented resistance gene needs the Tier C count and the role route fixed first (8.3; the role route is fixed since policies 1.65.0, and the cost to `mpaF` with it: 8.8) |
| `R-reference` | the other stated errors and the hypotheses whose own entries say pathway member: 3 of 3 errors without InterProScan, 2 with it, and 2 to 3 hypotheses | none of the documented genes here, **by coincidence of their entries** (`inpE` has a class, lovastatin's gene has no cluster wording in its entry, and `mpaF`'s role also comes from a congeneric ortholog's entry, which is what `R-independent` removes it for; under policies 1.65.0 neither entry gives it a role, section 8.8) | **no: it reads the entry of the gene itself, the same entry that grades it in section 7** | **Do not adopt as an exclusion.** It repeats the survey's verdict, works only where someone has curated the gene, and does nothing in a genome nobody has studied. As a note on a candidate ("the genome's own reference lists this gene as a pathway step") it would be honest and informative: a separate decision |
| `E` (control) | 7 of 12: the 3 errors, 2 hypotheses, one with no entry | `inpE` and lovastatin's gene (documented 1 of 3) | no | **Do not adopt**, as expected: "an enzyme in a cluster" is not the criterion (a proteasome subunit and HMG-CoA reductase are enzymes) |
| `+P` | nothing alone | nothing | the panel is a list of documented configurations, so it keeps them by construction | **No decision**: its effect cannot be measured except where InterProScan has run (here only `inpE` matched); it is neutral and cannot be validated by the genes it protects |

**No variant is worth adopting: there is no independent signal in what the pipeline holds that separates the cluster's own enzymes from the documented resistance genes.** The independent roles of the three stated errors are `unknown_conserved` or `other_enzymatic`
(the class map has no class for a fatty acid synthase beta subunit, a branched-chain aminotransferase or a gamma-glutamyl cyclotransferase), except `atnM` once InterProScan's SMIPS call is read; the roles that remove them come from their own Swiss-Prot entries. A different signal (a curated list of the pathway
enzymes of known clusters, or an annotation of the candidate with what its own reference says) is a separate question.

**What adopting would change, and nothing of it is built.** A role-based exclusion belongs with the candidate block, not with the annotator: `self_resistance` runs before reconciliation and the role exists only after it, so the block (`bgc_annotate/resistance_block.py`, policy P6's `candidate_block`) would carry the rule and `policies.P6`'s version and the
resistance rule's version would move. The six calibration records would be measured again from the kept hits (the candidate set would change, so measurements 1 to 3 and the background yield); the answer on record for the gate (a decline of the error rate) would be stale by design and a fresh answer asked; the web's "Resistance candidates" block and the documentation
(section 33 of `docs/bgc_annotate.md`, the data dictionary) would follow. Nothing here has changed any of them.

**Limits stated plainly.** Twelve candidates in five clusters chosen for the graded genes; four of the five assemblies annotated without InterProScan, whose rows change the roles of 15 of 47 genes in the one assembly where both were run; `kofamscan`, `hitec` and `contp` not run; one reader of the rows; no variant tuned after the rows were read, but `D-core`
was added after the labels of the eight genes were known, and the score-fraction remark in 8.4 after the outcomes. A re-run of Tier C with the full annotator set may move the `R` counts.

### 8.7 The commands

Read-only on the kept eleven-genome work directory (`<work>`) and on the installed references; no variant writes a record or changes a rule. Tier A is the first two commands (about a minute); Tier B is `reduce`, `funsuite bgc-annotate` and `roles`. The first `funsuite bgc-annotate` line is run once for each assembly other than `GCF_000011425.1`, which the second line annotates with InterProScan:

```
FUNSUITE_MIBIG_BLAST_ENV=<funsuite-mibig-blast env> python tests/benchmark/resistance_calibration.py survey --work <work> --threads 2 --json <survey.json>
python tests/benchmark/resistance_calibration.py variants --work <work> --survey <survey.json> --json <variants.json>
python tests/benchmark/resistance_calibration.py reduce --work <work> --out <annotated>
funsuite bgc-annotate <annotated>/<assembly> --annotators antismash_harvest,context_ingest,reference_homology,eggnog_mapper,dbcan,merops,tcdb,phibase,curated_match --cpus 1
funsuite bgc-annotate <annotated>/GCF_000011425.1 --annotators antismash_harvest,interproscan_ingest,context_ingest,reference_homology,eggnog_mapper,dbcan,merops,tcdb,transcription_factors,catalytic_integrity,p450,phibase,curated_match --no-deeptmhmm2 --cpus 2
python tests/benchmark/resistance_calibration.py roles --reduced <annotated> --json <roles.json>
python tests/benchmark/resistance_calibration.py variants --work <work> --survey <survey.json> --roles <roles.json> --json <variants.json>
```

The `funsuite-bgc-np` environment's stored tool variables (`FUNSUITE_<TOOL>_ENV`) must be set (a fresh activation sets them). `reduce` needs the kept BGC Mining reports and makes clones (no disk until a file is rewritten); it refuses an output that overlaps `<work>`. `roles` refuses to
continue when its replay of reconciliation does not reproduce the run's role for every gene. To read InterProScan's rows from a second run of the same proteins, `roles --interproscan-from <folder>`. `--json` is refused under the package's resources or the kept work directory. The rules are in `tests/benchmark/resistance_candidate_variants.py`; the test is `tests/test_resistance_candidate_variants.py`.

### 8.8 After the measurement: the cluster-membership route reads the entry's denial (policies 1.65.0)

Section 8.3 found that the route that gives `tailoring` to a gene with no class (the reference "part of the gene cluster that mediates the biosynthesis of ...") read that sentence and not the denial the same entry holds of its own protein, so `mpaF`, a documented self-resistance gene, took a biosynthetic role from the entries `F1DBB2` and `W6QIT2`. Policies 1.65.0 read the denial (`P1.cluster_membership.denial`, `docs/bgc_annotate.md` §6.2): a reference that states the membership and says, of its own protein, that it plays no role in the biosynthesis gives the gene no membership. Of the 3,472 Swiss-Prot Fungi entries of release 2026_03 that state membership, 11 do (both IMP dehydrogenases of the mycophenolic acid clusters; RDO1, VdtX, pks5, vniD, vniE, cfoL, crmB, crmC and crmD of other clusters); a denial about another protein of the pathway, a subject nobody can tell and the wordings "not essential", "not required" and "does not seem to be involved" leave the membership as it was ("not directly involved" is a denial).

**The real cluster.** `reduce` kept the mycophenolic acid cluster of *P. brevicompactum* (24 proteins) and `funsuite bgc-annotate` annotated it with `antismash_harvest`, `context_ingest`, `reference_homology` and `curated_match` under policies 1.64.0 and again under 1.65.0 (the same copy of the input, the same annotators, 31 s each). Of the 24 genes, `mpaF` (`N7506_004685`) is the only one whose role, level, protein class, reaction class, EC number or summary differs:

| | policies 1.64.0 | policies 1.65.0 |
|---|---|---|
| role, level | `tailoring`, E1 | `other_enzymatic`, E1 |
| what gave the role | "the characterized reference F1DBB2 ... whose entry states experimentally that the protein is part of a biosynthetic gene cluster, on an enzyme with no role-giving class (P1, P20)" | "enzyme evidence with no role-giving class (P20)", and "F1DBB2 states that the protein is part of a biosynthetic gene cluster ("Part of the gene cluster that mediates the biosynthesis") and also, of the protein itself, that it plays no role in the biosynthesis ("Does not play a role in the biosynthesis"), so its cluster membership is not read (P1)" |
| role without the genome's own strain and species references (`roles`, `role_independent`) | `tailoring` (the *P. roqueforti* entry `W6QIT2`, 92 % identity, taxon relation R3) | `other_enzymatic` (`W6QIT2` denies it too) |

The gene's role is the enzyme rule's (the confirmed reference `P50094`, a *S. cerevisiae* IMP dehydrogenase at 63 % identity, shows the reaction class EC 1.1.1.-); no route to a resistance role was added.

**The counts that depended on it.** Of the 154 genes annotated for 8.3, `mpaF` is the only one whose recorded references and summary name one of the eleven entries. `variants --roles` was run again on the kept rows of 8.3 with `mpaF`'s `role` and `role_independent` replaced by those of the replay above and nothing else changed (the other 153 genes' independent references are not recorded in the kept rows, so their roles were not replayed). The rows that change are those of `R-independent` (with `+P` as well: its panel guard changes nothing for these two genes, and `mpaF` is no longer undecided without InterProScan); every other row of 8.2 and 8.4 is identical:

| Variant | Arm | Excludes (of 12) | Stated errors removed (of 3) | Documented kept (of 3) | Strict kept (of 2) |
|---|---|---|---|---|---|
| `R-independent` | without InterProScan | 0 (was 1, `mpaF`) | 0 | **3** (was 2) | 2 |
| `R-independent` | with InterProScan for *A. nidulans* | 1 (`atnM`; was 2, with `mpaF`) | 1 (`atnM`) | **3** (was 2) | 2 |

**What a reader should take from it.** `R-independent` lost `mpaF` only through the role rule's defect: on these 12 candidates it loses no documented gene, and it removes at most one of the three stated errors, `atnM`, and only once InterProScan has run, through SMIPS's call from the protein's domains, not through a reference. So the cost recorded against it in 8.6 is gone and its gain is 0 of 3 errors without InterProScan and 1 of 3 with it. The conclusion of 8.6 (no variant is validated and none is adopted) stands on what is left: five verdicts cannot validate a rule, the variant removes none of the errors where InterProScan did not run, and its cost over the 220 candidates (Tier C) was not measured.

```
python tests/benchmark/resistance_calibration.py reduce --work <work> --out <annotated> --cluster GCF_028827555.1=BGC_030_NW_026623206.1
funsuite bgc-annotate <annotated>/GCF_028827555.1 --annotators antismash_harvest,context_ingest,reference_homology,curated_match --cpus 1
python tests/benchmark/resistance_calibration.py roles --reduced <annotated> --json <roles.json>
```
