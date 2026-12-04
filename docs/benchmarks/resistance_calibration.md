# Resistance calibration

The six measurements a resistance call needs before it counts, made on **the eleven genomes of the proposed panel (four fungal classes), antiSMASH as the only detector**. They were first made on 2026-11-05 on
three of the eleven genomes (all Eurotiomycetes) and made again on 2026-12-02 on the whole panel; this report gives both, side by side. The records are
`src/funsuite_bgc_np/resources/resistance/*.json`; the statistics, rules and layout are `src/funsuite_bgc_np/bgc_annotate/resistance_calibration.py` (the statistics of the virulence calibration
reused); the script is `tests/benchmark/resistance_calibration.py`; the test is `tests/test_resistance_calibration.py`; the specification is `docs/bgc_annotate.md` §33.12. Section 7 is not a measurement and writes no record: it counts which references could bound the error rate of measurement 1.

## 1. What was run, and what was not

* **Panel (proposed, `resources/resistance/calibration_panel.yaml`).** The maintainers owe the held-out list that the held-out benchmarks share and may replace it. Eleven genomes were chosen by the rules in
  the file (never Af293; each Pezizomycotina class of the lean BUSCO install; the documented producers of the target panel where an annotated assembly exists; reference-quality assemblies with gene models;
  28 to 43 Mb), all downloaded by pinned accession and checked against NCBI's md5 and the pinned sha256 (sizes, md5 and sha256 in the file). **All eleven were mined and annotated** (the file marks each
  genome as run): Eurotiomycetes *A. nidulans* FGSC A4, *A. terreus* NIH2624, *A. fumigatus* A1163 (not Af293), *P. rubens*, *P. brevicompactum*, *P. paradoxum*, *A. nomiae*; Sordariomycetes
  *F. graminearum* PH-1; Dothideomycetes *Z. tritici* IPO323 and *C. cladosporioides*; Leotiomycetes *B. cinerea* B05.10. The first three are the genomes of the 2026-11-05 measurement; they were run again
  with the same two commands and give the **same 66 candidate genes, field for field**.
* **Documented pairs not measurable.** Five of the fourteen documented pairs have no annotated assembly in the panel, so none can be measured (and none is counted as a miss): four producers have no gene
  annotation at NCBI (*P. radicicola*, *A. pseudoterreus*, *T. inflatum*, *A. sclerotiorum*: they would need a Gene Prediction run first, which is a different measurement), and the lanomycin producer
  (*P. dematioidea*) has no assembly in the panel (its CYP51 is checked at the protein level only).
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

* The panel is the proposal's: it is not the held-out list. A held-out panel replaces it by making the records again (`tests/benchmark/resistance_calibration.py`).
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

* **Error:** it states, for this very gene, that the gene is a step of the compound's biosynthesis (MIBiG's Scaffold biosynthesis, Tailoring or Precursor biosynthesis; a MITE entry; a Swiss-Prot entry that says the gene is
  an enzyme of a biosynthetic gene cluster), or that the gene lies outside the extent of the cluster the reference curates (MIBiG only: not measured here, see 7.3).
* **Confirmation:** it states, for this very gene, that it protects the producer from the cluster's compound or is that compound's target (MIBiG's Resistance/immunity; a Swiss-Prot sentence about the gene that names
  self-resistance or immunity, or resistance in the context of a gene cluster; an experiment of the primary literature of a documented pair).
* **Undetermined:** everything else: a generic function; a regulation, transport or other function (neither a pathway step nor protection); a hedged sentence ("possibly plays a role of self-protection"); a pathway of
  primary metabolism (a "part of the ergosterol biosynthesis pathway" cannot be told from the cluster's own); a reference that contradicts itself; a homologue. An undetermined gene is in no denominator.

The rate a reference can bound is `errors / (errors + confirmations)` over the genes it returns a verdict for (Wilson 95 % interval), and it describes those genes only: a gene has a verdict because someone studied it, and
only a documented positive can be confirmed, so the genes with a verdict are not a sample of the flagged ones.

### 7.2 The entry of this very gene

A reference sequence is the entry of a candidate when it belongs to the same species as the genome (NCBI species; the binomial of the organism name when an entry carries no taxon id), the DIAMOND alignment has at least
95 % identity and 90 % coverage of both sequences (the thresholds measurement 1 uses to say a curated protein is present in an assembly), and no other protein of the genome's proteome matches the candidate at those thresholds
(no candidate has one here). A hit below those thresholds, an E-value of 1e-5 and 50 % coverage of both, is a homologue and returns no verdict; a near-identical hit of another species (four gene and reference pairs) is reported apart and never counted.
A Swiss-Prot entry is read from what the installed table carries: the FUNCTION text, the EC numbers, the gene names and the claim categories with experimental evidence (no keywords, no PATHWAY or MISCELLANEOUS comment, no
locus tag). A cluster entry repeats the cluster's narrative, so a sentence counts for a gene only when it names the gene's own symbol or no gene symbol; an error needs the gene to be an enzyme (an EC number) of a biosynthetic gene
cluster. All 16 same-gene Swiss-Prot entries were read by hand and the rule gives the verdict of the reading in every case.

### 7.3 The table

Entries are the genes with an entry of this very gene; the verdicts are counted over those entries. The 16 flagged genes of measurement 1 include two (`ATEG_07332`, `Pc16g10690`) that lie outside every antiSMASH region
(measurement 1 counts a curated cluster as a BGC), so they are searched too and are not among the 220.

| Reference | Verdicts it can return at all | 220: entries | error | confirmation | undetermined | 16: entries | error | confirmation | undetermined |
|---|---|---|---|---|---|---|---|---|---|
| MIBiG (installed, 5.0rc1) | error, confirmation | 15 | 0 | 0 | 15 | 16 | 0 | 0 | 16 |
| **Swiss-Prot Fungi (installed, 2026_03)** | error, confirmation | **16** | **7** | **2** | 7 | **10** | **7** | **1** | 2 |
| MITE (installed, 1.32) | error | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| FunBGCs (installed) | none: membership of a characterised cluster and a curated name, and no name of its 6,425 proteins mentions resistance | 15 | 0 | 0 | 15 | 11 | 0 | 0 | 11 |
| PHI-base (installed, 4.19) | none: its chemistry-target phenotypes name no chemical (none of the 3 entries carries one) | 3 | 0 | 0 | 3 | 1 | 0 | 0 | 1 |
| TCDB (installed) | none: a family and its substrates | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Primary literature of the 14 documented pairs | confirmation only (a list of positives) | 3 | 0 | 2 | 1 | 2 | 0 | 1 | 1 |
| Bacterial resistance proteins (NCBI AMRFinderPlus 2026-10-29.1, 10,160 proteins, by path) | none: no sequence of another kingdom is the entry of a fungal gene | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Orthogonal in-silico test (the gene's family and its paralogue outside the cluster) | none: it measures agreement of two rules of this pipeline, not truth | not computed | | | | | | | |
| CARD, ResFinder, MEGARes | none for the same reason | not measured: CARD's terms prohibit use by commercial organisations without written permission (read 2026-12-04), so nothing was downloaded; ResFinder and MEGARes were not fetched | | | | | | | |
| FungAMR (fungal resistance mutations, hosted by CARD) | none for most of the 220: it lists drug-target mutations of pathogens (the candidates hold no CYP51 or SDH gene, one HMG-CoA reductase and three tubulins) | not measured: no protein FASTA was found, and it is hosted under CARD's terms | | | | | | | |
| MIBiG, outside the curated extent | error | not measured: it needs the curated entries' proteins searched against every proteome, and the kept mapping of the record was overwritten by a later run | | | | | | | |

Other counts: 157 of the 220 have a Swiss-Prot homologue only, 47 none; MIBiG lists 16 of 16 flagged genes in a curated cluster, so measurement 1's mapping and this one agree; the AMRFinderPlus proteins align to 30 of the 220
candidates as homologues (22 of them to one ABC-transporter family) and to 1 of the 16.

**What Swiss-Prot Fungi says about the 16 flagged genes.** Seven are enzymes of the cluster's own pathway: the esterase `inpF` of fellutamide B (`ANIA_03494`), the fatty acid synthase beta subunit, the thioesterase and the
branched-chain aminotransferase of the aspercryptin cluster (`ANIA_07873`, `ANIA_07874`, `ANIA_07878`), the two fatty acid synthase subunits of the gramillin cluster (`FGSG_00036`, `FGSG_11656`) and the gamma-glutamyl
cyclotransferase `gliK` of gliotoxin (`AFUB_075750`). One is the documented resistance gene, the proteasome subunit `inpE` (`ANIA_03493`; the entry says it confers resistance to the fellutamides). Two have an entry that settles
nothing (HMG-CoA reductase `ATEG_09965`, whose entry describes the primary ergosterol pathway; the aurofusarin cluster transcription factor `FGSG_02323`). Six have no entry of their own (`ATEG_03562`, `FGSG_02400`,
`FGSG_03966`, `AFUB_086070`, `ATEG_07332`, `Pc16g10690`: homologues only). So over the 16 the error rate is at least 7 of 16 (43.8 %, Wilson 95 % interval 23.1 to 66.8 %), and 7 of the 8 genes with a verdict (87.5 %, 52.9 to
97.8 %); over the 220, 7 of the 9 genes with a verdict. **The genes are not independent:** the seven errors lie in four clusters, and the 206 candidates outside the flagged set have one verdict between them (the mycophenolic acid
IMP dehydrogenase `mpaF`, a confirmation): the genes any reference can judge are the genes of well-studied clusters.

### 7.4 What it would cost to reach more genes

The 220 candidates come from 371.8 Mb of eleven genomes; one genome costs on average 9.1 minutes at 3 CPUs (mining 4.5, annotation 4.6), 20 MB to download and 203 MB of results. Swiss-Prot Fungi returned 9 verdicts in
11 genomes (0.8 a genome; none in 7 of them; 5 in *A. nidulans* FGSC A4, the best-curated species of the panel). A genome of a species already run adds none (the same entries). An interval of plus or minus 10 points
around a rate near 0.8 needs about 60 genes with a verdict: about 75 new species at the mean yield (11 hours, 15 GB of results), or 12 at the best yield measured (under 2 hours), and the unit that matters is the cluster (seven errors, four
clusters), so these are minima. What a species yields is not known before it is run.

### 7.5 What would open the gate and what would not

The gate asks for an error rate that the project will state in print. Swiss-Prot Fungi is the only installed reference that returns verdicts for the flagged genes, and it gives a floor over the genes of characterised
clusters (above), not a rate over the 220 candidates, 211 of which no installed reference can judge. **Would not open it:** more panel genomes of species MIBiG and Swiss-Prot do not curate; MIBiG alone (its function categories are empty for the
flagged genes); MITE, FunBGCs, PHI-base and TCDB (no entry, or no verdict to return); the literature of the documented pairs (a confirmation for 2 of the 220 and no negative); the bacterial resistance databases; the
orthogonal in-silico test, which agrees with the criterion by construction. A new record, if one is warranted, needs its own measurement and a new answer for the gate (a re-measurement makes the answer on record stale).

### 7.6 The command

Read-only on the kept work directory (the `--work` of the eleven-genome measurement) and on the installed references; it needs DIAMOND from the `funsuite-mibig-blast` environment, at most 2 CPUs, a few MB of scratch:

```
FUNSUITE_BUSCO_LINEAGES_DIR=<busco_lineages> FUNSUITE_TAXDUMP_DIR=<taxdump> FUNSUITE_CURATED_BGC_DIR=<curated_bgc> FUNSUITE_REFHITS_DIR=<refhits> \
FUNSUITE_PHIBASE_DIR=<phibase> FUNSUITE_TCDB_DIR=<tcdb> FUNSUITE_MIBIG_BLAST_ENV=<funsuite-mibig-blast env> \
    python tests/benchmark/resistance_calibration.py survey --work <work> --threads 2 --json <survey.json> [--external amrfinderplus=<AMRProt.fa>]
```

It prints the table above and writes it, with one row per gene and reference, to `--json` (never under the package's resources or the work directory). It stops with the command to run when the work directory, a kept
run, an installed reference or the aligner is missing. `--external NAME=FASTA` (repeatable) searches a protein FASTA from outside the installation for homologues; the AMRFinderPlus file is
`https://ftp.ncbi.nlm.nih.gov/pathogen/Antimicrobial_resistance/AMRFinderPlus/database/latest/AMRProt.fa` (NCBI places no restriction on the use of its data), and it is not kept. The rules are in
`tests/benchmark/resistance_reference_survey.py`; the test is `tests/test_resistance_reference_survey.py`.
