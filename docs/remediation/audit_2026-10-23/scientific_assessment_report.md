# FunSuite-BGC-NP — Scientific and methodological assessment (development-stage review)

**Run audited:** *Aspergillus fumigatus* Af293, RefSeq GCF_000002655.1 (gbff), web job of 2026-10-22; repository HEAD `d869e892`.
**Date:** 2026-10-23. **Framing (user instruction):** FunSuite is under active development; this report prioritises improvements during development, not a final validity verdict. Single-genome results are sanity checks, not performance estimates.

## 0. Scope, evidence standard and what was NOT assessed

* Four parallel audits were completed: BGC Mining and consolidation, BGC Annotate, Reproducibility/engineering, and the design of curated-knowledge retrieval (your added request).
* **Steps 3 and 4 were audited in a follow-up pass (§4.3, added 2026-10-23); Step 5 (Bioactivity & Properties) remains NOT assessed.** Originally none of Steps 3–5 were covered: The sub-agent assigned to them was stopped twice by the model's content-safety filter, once at full scope and once at a narrowed scope that excluded toxicity/ADMET. I did not route around this. Findings below that touch Steps 3–5 come only from the Mining, Annotate and Reproducibility tracks, where those steps consume upstream outputs (C01, C04, C08, C19). They are not an audit of the chemistry methods. Ratings are now given for the Step 3–4 components in §4.3; MASPR, NPClassifier, ClassyFire, CHAMOIS, PIKAChU, ADMET-AI and Deep-PK remain unrated.
* Every number below was computed from the run files or code by a sub-agent and recorded with file paths in [funsuite_audit_findings_prioritized.csv]({{artifact:624ec1b4-3b4f-4836-b222-8fabc6c13c55}}). Four load-bearing claims were re-checked independently during synthesis: C01, C02, C07, and C05 together with the absence of taxon fields in `mibig_blast.py`.
* References: 91 DOIs, all resolved against Crossref or doi.org ([funsuite_audit_bibliography.csv]({{artifact:b12f2473-3586-4488-99f0-788776232203}})), plus 8 documentation URLs ([funsuite_audit_bibliography_urls.csv]({{artifact:8406c2fd-ad60-44f9-a66b-b9788a6ada18}})). DOI resolution shows only that a paper exists. Whether each paper supports the claim it is cited for was checked by the citing track against the abstract or full text. During synthesis, one DOI had been corrupted by my own parsing and was corrected (Devos & Valencia 2000).
* Labels: **confirmed bug** = reproduced from code and data. **Methodological concern** = evidence-based, but it depends on intended use. **Inherent limitation** = a property of the method or data. **Improvement** = an opportunity. Expert judgement is marked as such.

### Limits declared by the tracks (they apply to all numbers below)
* **Mining:** the ground truth has 21 clusters, 2 of them backbone-only. Boundaries are literature gene sets, not experimentally mapped borders. The f-BGM threshold sensitivity and the boundary-policy comparison are in-sample proxies on Af293. Product-name concordance is expert judgement.
* **Annotate:** the gene-role spot-check covers 89 genes in 7 clusters and uses Swiss-Prot/MIBiG curated names as a proxy for re-reading the primary papers.
* **Curated:** the leave-own-species-out (LOSO) numbers reuse existing DIAMOND hit lists, capped at 25 targets per database, without a new search. Current releases of NPAtlas, COCONUT, LOTUS, FungiDB and MycoCosm were not verified live (hosts not allowlisted).
* **Reproducibility:** the unit tests were run on a partial copy of the repository with Python 3.11, giving 5,288 passed, 183 failed and 204 errors. Part of the failures are caused by that environment. The integration tier was not run.

## 1. Executive summary

The architecture is scientifically well motivated for fungi. It combines a rule/HMM miner (antiSMASH 8, fungal mode with CASSIS), a curated-reference miner (FunBGCeX/FunBGCs), a fungal deep-learning miner (f-BGM) and anchor-specific miners (ICS-BGC). Provenance labelling (wrapped / heuristic / not computed) is unusually explicit. Detection is not the weak point: antiSMASH, CASSIS and FunBGCeX hit the backbone of all 21 characterised Af293 clusters (figure below).

The main scientific risks are in **how evidence is combined and interpreted**:

1. **Boundaries (C02).** The consensus takes the union of all overlapping predictions, so its gene-level Jaccard against curated clusters equals antiSMASH's: median 0.259, versus 0.700 for FunBGCeX alone. One consensus BGC (BGC_050) merges the fumagillin, pseurotin and fumitremorgin clusters. Every downstream step works on gene sets about 3–4× too large.
2. **Circular evidence (C03, C05).** On Af293 most "experimental" (E1) annotations and many MIBiG "known" calls are the genome's own database entries. Swiss-Prot "experimental" is also granted at entry level, not claim level. Annotation quality on Af293 therefore overstates what a novel genome would get, and the outputs do not flag this.
3. **Reference-database artefacts (C04).** The gliotoxin entry is retired in MIBiG 4.0, so the gliotoxin region gets a 2-gene sesterfisherol (terpene) top hit at "100% similarity", and that class propagates downstream.
4. **Gating logic (C06, C09).** Characterised enzymes, gliP among them, are held at E3 for lack of a catalytic rule, while full EC numbers are transferred at 50% identity.
5. **One confirmed coordinate bug (C01)** affects 16/43 antiSMASH region files and 8 of the ground-truth clusters, including gliotoxin.
6. **Reproducibility is good in places but incomplete (C13–C17).** Databases are sha256-pinned, but there are no input checksums, no commit in the outputs, no lock files, a stale-cache risk, and no end-to-end scientific regression test.

Your requested curated-retrieval features are well justified by the data. Same-species experimental donors cover many Af293 genes, but known product structures are never attached (C08). The leave-own-species-out analysis shows why the taxonomy and similarity rules must be strict: exact product agreement of the best non-species hit was at most 13% below 0.70 identity, versus 13/15 above 0.80 (provisional, capped hit lists). Two specifications and five cards (T437–T441) were produced; eleven further cards (T442–T452) cover the other essential fixes.

![Gene-level Jaccard between each tool's best prediction and the curated Af293 cluster (n = 21). The consensus reproduces antiSMASH's wide boundaries; FunBGCeX and CASSIS are tighter.]({{artifact:85f557b8-7785-4215-a57a-033e7b0ba668}})

## 2. Pipeline overview and underlying assumptions

FunSuite runs five steps per genome: (1) BGC Mining, with five miners, a MIBiG DIAMOND search using a port of antiSMASH 8.0.4's KnownClusterBlast scoring, BiG-SCAPE 2, an optional CoreFinder and a consensus-sweep merger; (2) BGC Annotate, which gives every gene of a consolidated BGC an evidence level E1–E5 and one role from InterProScan 6/SMIPS, DIAMOND against Swiss-Prot Fungi/MIBiG/MITE/FunBGCs, eggNOG-mapper 3, dbCAN, MEROPS, TCDB, the TF list, catalytic-residue rules and P450 grouping; (3) Chemical Structure; (4) Chemical Classification; (5) Bioactivity & Properties.

Key implicit assumptions tested here:
* (a) overlapping predictions from different tools describe the same cluster;
* (b) more tools agreeing means higher confidence;
* (c) a hit to an experimentally characterised reference is independent evidence;
* (d) one identity threshold suits all enzyme families;
* (e) single-genome GCF assignment is informative.

Assumptions (a), (b), (c) and (e) do not hold as implemented (C02, C11, C03, C12). Assumption (d) is a documented starting value awaiting calibration (C09).

## 3. Critical issues (high severity)

### C01. antiSMASH fuzzy `Orig. start/end` markers (`<`,`>`) unparsed outside consolidation: 16/43 Af293 region files read with file-relative coordinates
* **Stage:** Chemical Structure / routing evidence (input from Mining). **Type:** confirmed bug. **Confidence:** high. **Priority:** essential. **Card:** T442. **Source findings:** MIN-01, RPR-01.
* **Evidence:** 16 files carry '<'/'>' markers, and that set equals the 16 files warned in logs/pipeline_execution.log (set equality computed). 8/21 ground-truth clusters are in affected regions: gliotoxin (NC_007199.1.region004), helvolic acid, trypacidin, hexadehydroastechrome, neosartoricin, fumigaclavine, fumigermin, sartorypyrone. The two 'RiPP precursor search not run' BGCs (BGC_039, BGC_053) overlap no antiSMASH region even with the correct coordinates, so those two skips are genuine. In this run, domain coordinates in AntiSmashHarvester are overwritten by the record-level GBK, which is read last (chemical_structure.py:522-528).
* **Code:** `src/funsuite_bgc_np/chemical_structure.py:2665-2671 (_antismash_orig_bounds); callers chemical_structure.py:543, 2692-2700 (antismash_region_span), 2812-2819 (region selection by overlap), 3203; routing_evidence.py:235; fixed variant: consolidation/parsers/antismash.py:672-681`
* **Consequence:** Routing-evidence CDS and domain coordinates read from these 16 region files are file-relative (origin 0). The overlap-based choice of a region file cannot select them. A BGC without named antiSMASH evidence that overlaps such a region would lose RiPP search and region-level evidence. Correctness depends on whether a record-level GBK is present.
* **Recommendation:** Use one shared parser for antiSMASH structured-comment coordinates that strips '<'/'>' (as parsers/antismash.py:681 does) and records the fuzzy flag (partial gene at the edge). Call it from chemical_structure, routing_evidence and bigscape. Add a regression test with the Af293 region NC_007199.1.region004 header ('<2273972'). Turn the warning into an error when a region file has an unparseable comment.

### C02. Consensus boundaries = union of all ≥1-bp-overlapping predictions (transitive), so BGCs inherit antiSMASH's widest span and neighbouring clusters merge (fumagillin + pseurotin + fumitremorgin in BGC_050)
* **Stage:** BGC Mining – consolidation. **Type:** methodological concern. **Confidence:** high. **Priority:** essential. **Card:** T443. **Source findings:** MIN-02, CR-06, MIN-10, MIN-12.
* **Evidence:** Gene-level Jaccard against the 19 boundary-defined Af293 clusters (medians): consensus 0.259 = antiSMASH 0.259, versus FunBGCeX 0.700, f-BGM 0.603 (n=14) and CASSIS 0.444. The consensus adds a median of 22 genes and misses 0. BGC_050_NC_007201.1 (58 genes) merges fumagillin, pseurotin and fumitremorgin. Exploratory alternative: genes supported by at least 2 detectors, median Jaccard 0.600, recall 1.0 (post hoc on the test genome; not validated). Files: af293_mining_benchmark.csv, af293_boundary_policy_comparison.csv.
* **Code:** `src/funsuite_bgc_np/consolidation/consolidator.py:52-129 (sweep_consensus_windows), 132-153 (calculate_boundary_span); defaults.py:62 (min_overlap_bp 1, min_overlap_fraction 0.0)`
* **Consequence:** BGC Annotate, Chemical Structure and classification run on gene sets that are about 3-4x too large. Neighbouring clusters are merged (supercluster) and get one class and one MIBiG hit. Non-BGC genes, such as a Starship captain, are annotated as BGC members.
* **Recommendation:** Report two nested extents per consensus BGC: a 'core' extent (gene membership supported by at least k independent detectors, or the core genes plus the FunBGCeX/CASSIS extent) and an 'envelope' (the current union). Split a component when it has more than one core-gene anchor separated by genes that no common prediction supports (keep antiSMASH protoclusters). Calibrate k and the split rule on held-out characterized fungal genomes (not Af293) and report Jaccard and split/merge rates.

### C03. Self-reference circularity: Af293 query hits Af293's own MIBiG/Swiss-Prot/FunBGCs entries; no taxon relation is recorded; 43/72 E1 genes would lose E1 without A. fumigatus references
* **Stage:** Mining (MIBiG search) + BGC Annotate. **Type:** methodological concern. **Confidence:** high. **Priority:** essential. **Card:** T437, T444. **Source findings:** MIN-05, ANN-01, CR-02, CR-08, CR-10.
* **Evidence:** 8/27 consolidated BGCs with a MIBiG top hit match Af293's own entries (BGC0000811, BGC0000372, BGC0001118, BGC0001403, BGC0000686, BGC0000355, BGC0000129, BGC0001067). 16/42 raw-candidate hits (f-BGM/FunBGCeX) are Af293 self-entries. No taxon check was found in mibig_blast.py (grep for taxid, ncbiTaxId and self-hit returned no matches).
* **Code:** `src/funsuite_bgc_np/mibig_blast.py (scoring port, whole module; no taxon comparison)`
* **Consequence:** A known/novel call and the downstream E-levels can rest on circular evidence. A benchmark on Af293 overstates how well the pipeline annotates unseen genomes.
* **Recommendation:** Add self_match (same NCBI taxid or same assembly/BioSample) and conspecific_match (same species taxid) flags to every MIBiG/FunBGCs hit, using MIBiG taxonomy.ncbiTaxId and the assembly taxid. Keep the hit, but mark it non-independent in E-level rules. For validation, run leave-self-out (exclude reference entries from the query taxon).

### C04. MIBiG 4.0 gaps/retired entries (gliotoxin BGC0000361 retired) + KCB %-of-reference-genes scoring lets a 2-gene sesterfisherol entry score 100% on the 37-gene gliotoxin region → terpene class
* **Stage:** Mining (MIBiG search) → Classification. **Type:** methodological concern / inherent limitation. **Confidence:** high. **Priority:** essential. **Card:** T444, T439, T440. **Source findings:** MIN-06, CR-04, CR-07, ANN-05, CR-11.
* **Evidence:** KnownClusterBlast top hit for the gliotoxin region NC_007199.1 region 4 = BGC0002162 sesterfisherol (2 hits); FunBGCs gives FBGC00058 gliotoxin. Product-name concordance on the 21 ground-truth clusters (expert judgement in af293_mining_benchmark.csv): MIBiG/KCB 10 match, 5 wrong, 4 none, 2 unclear; FunBGCs 16 match, 3 wrong, 2 partial/related. MIBiG 5.0rc1 (dl.secondarymetabolites.org, Last-Modified 2026-09-21) contains BGC0003307 'Gliotoxin' (active, Af293).
* **Code:** `src/funsuite_bgc_np/mibig_blast.py:334-411 (reads antiSMASH knownclusterblast clusters.txt/proteins.dmnd; data_version 4.0)`
* **Consequence:** The best-studied A. fumigatus cluster is labelled with an unrelated compound class by the MIBiG route. A missing or retired MIBiG entry can be misread as novelty.
* **Recommendation:** Never interpret 'no or low MIBiG hit' as novel without the FunBGCs or curated-literature check. Record the KCB data_version per hit. Track the MIBiG 5.0 release and the matching antiSMASH KCB data. Consider a curated fungal reference layer (see the curated-retrieval feature spec) that includes retired-but-valid entries, flagged.

### C05. Swiss-Prot 'experimental' flag is entry-level (any ECO:0000269 in FUNCTION) not claim-level; 27/44 such E1s rest on 'part of the gene cluster' sentences
* **Stage:** BGC Annotate – reference_homology. **Type:** methodological concern. **Confidence:** high. **Priority:** essential. **Card:** T445. **Source findings:** ANN-02.
* **Evidence:** third_party/refhits/swissprot_fungi.refs.tsv experimental_basis + function fields; bgc_annotate_e1_reference_provenance.csv columns cited_experimental_basis, function_hedged, function_cluster_membership_only
* **Code:** `src/funsuite_bgc_np/refhits_db.py:644 (function_experimental = any("ECO:0000269" in text for text in functions)); refhits_db.py:583-584 (evidence regexes)`
* **Consequence:** E1 ('characterized reference') is granted for transporters and regulators whose molecular function was never tested; transport (18) and regulation (15) make up 33 of 72 E1 genes.
* **Recommendation:** Parse ECO tags per sentence: keep the sentence-level evidence, classify sentences as activity / pathway-membership / phenotype, and require ECO:0000269 on an activity sentence (or on CATALYTIC ACTIVITY / EC) for E1; keep membership-only evidence as a separate qualifier (E3 support).

### C06. Integrity `not_assessed` (no residue rule) blocks E1 and roles: 169 E1 candidates blocked, incl. gliP at 100% identity
* **Stage:** BGC Annotate – reconcile. **Type:** methodological concern. **Confidence:** high. **Priority:** essential. **Card:** T438. **Source findings:** ANN-03, CR-01.
* **Evidence:** bgc_annotate_af293_spotcheck.csv (13 of 70 curated-role members disagree; 12 are unknown_conserved); counts from exports/fungi_bgc_annotated_genes.tsv summary/integrity columns.
* **Code:** `src/funsuite_bgc_np/bgc_annotate/reconcile.py:1112 (not_assessed when class is None); reconcile.py:877 (_reference_role: MIBiG/MITE only); docs/bgc_annotate.md §5 P16, §6.2 P1`
* **Consequence:** E1 is enriched in non-enzymes and depleted in core/tailoring enzymes; characterized SM tailoring enzymes are reported as 'unknown, conserved', which understates annotation quality and biases downstream structure routing that reads roles.
* **Recommendation:** Separate two axes: (a) transfer reliability (identity/coverage/claim evidence) and (b) catalytic integrity; let not_assessed allow E1 with a flag 'integrity_unchecked' (only degraded/truncated should block); let an E1 Swiss-Prot reference with an activity-level ECO:0000269 give a class/role (via its EC or a curated name->class map) when the class map has none; and use antiSMASH --asf results as integrity for NRPS/PKS domains.

### C07. f-BGM `pred_score_top_ratio=0.01` is a per-genome quantile (≈1% of genes eligible regardless of BGC content); 12/21 backbones detected
* **Stage:** BGC Mining – f-BGM. **Type:** methodological concern. **Confidence:** medium. **Priority:** strongly recommended. **Card:** T446. **Source findings:** MIN-07.
* **Evidence:** Af293: 9,823 genes scored; ratio 0.01 gives threshold 0.9912 and 99 genes. f-BGM detected 12/21 ground-truth backbones. Gene-level sensitivity proxy (fbgm_threshold_sensitivity.csv): ratio 0.02 gives 20/21 clusters with a backbone above threshold; 0.03 gives 21/21 (295 genes); absolute score > 0.5 gives 254 genes, 148/156 GT genes and 21/21. The score distribution is strongly bimodal (the threshold drops from 0.99 to 0.39 between the 1% and 3% quantiles).
* **Code:** `defaults.py:33-37; fbgm.py:637-655 and 741-744; third_party/fbgm/source/src/model/fbgm/bgc_prediction.py:52-53; f-bgm.py:21-24`
* **Consequence:** f-BGM under-reports in BGC-rich genomes (Aspergillus) and over-reports in BGC-poor ones. Its gene membership is truncated (median 4 GT genes missed), so its votes in the consensus are biased.
* **Recommendation:** Replace the per-genome quantile with an absolute pred_score_threshold calibrated on held-out fungal genomes (not Af293, which is likely in-distribution for f-BGM). Or expose both and report the selected-gene fraction. Document the choice as a FunSuite decision with its sensitivity analysis.

### C08. No curated known-structure retrieval: analog hits are names only; 9 BGCs at 100% same-strain/species MIBiG similarity, 7 without a structure
* **Stage:** Chemical Structure (design gap). **Type:** improvement. **Confidence:** high. **Priority:** essential (user feature). **Card:** T439, T440. **Source findings:** CR-05, CR-09.
* **Evidence:** analog_hit structure null for 53/53 BGCs; structure_source none 49/53; 9 BGCs at 100% same-strain/species MIBiG similarity, 7 without structure; 19 known-product candidate BGCs (af293_bgc_curated_coverage.csv).
* **Code:** `src/funsuite_bgc_np/chemical_structure.py:56-60, 4214, 4357, 4483`
* **Consequence:** Known compounds of characterised clusters are not delivered to classification/bioactivity steps.
* **Recommendation:** known_structures field with S1–S4 labels (T439, T440, spec B).

## 4. Stage-by-stage assessment

### 4.1 BGC Mining and consolidation
**Detection (Af293, n = 21 characterised clusters):** backbone recall was antiSMASH 21/21, CASSIS 21/21, FunBGCeX 21/21, f-BGM 12/21, ICS-BGC 2/21 (it is anchor-specific by design) and consensus 21/21. Median gene-level Jaccard (19 boundary-defined clusters) was FunBGCeX 0.700, f-BGM 0.603 (n = 14), CASSIS 0.444, antiSMASH 0.259 and consensus 0.259. The consensus adds a median of 22 genes and misses none.

Of the 53 consensus BGCs, 13 are single-tool (Low tier) and none of those contains a ground-truth backbone. That is consistent with them being false positives or uncharacterised clusters, but Af293 cannot tell the two apart.

**Main points:**
* C02: union boundaries and supercluster merging.
* C07: f-BGM quantile threshold. Raising the ratio to 0.03 would place a backbone above threshold for 21/21 clusters (in-sample proxy).
* C10, C11: tool counting.
* C12: BiG-SCAPE output carries no family information for a single genome.
* C21: CASSIS borders are carried as evidence but never used to refine the consensus.

**Strength:** the KnownClusterBlast port reproduces antiSMASH's own ranking on all 44 Af293 regions (README claim; the track found no contradiction).

**Inherent limitation (C17):** Af293 is in-distribution for MIBiG, FunBGCs, and probably f-BGM and CoreFinder. Recall here is an optimistic upper bound.

### 4.2 BGC Annotate
The E1–E5 framework is principled: levels are tied to evidence type, roles come from reconciliation, and hedged language is preserved. Its implementation has three gating problems:
* **C05:** the Swiss-Prot experimental flag is set per entry, not per claim.
* **C06:** a catalytic-integrity status of `not_assessed` blocks E1, even for gliP at 100% identity.
* **C09:** the full EC number is transferred at 0.50 identity, below the published 60% threshold for 4-digit EC. Grading the EC depth by identity follows Tian & Skolnick 2003 and Addou et al. 2009.

**Circularity (C03):** 51 of the 72 E1 genes cite an *A. fumigatus* reference; 41 of those are Af293 itself. 43 of the 72 would not reach E1 if *A. fumigatus* references were excluded.

**Spot-check:** 13 of 70 curated-role members disagree with the pipeline's role, and 12 of the 13 end as `unknown_conserved` despite 100% hits to curated entries (see {L("bgc_annotate_af293_spotcheck.csv")}).

**Level resolution is coarse (C22):** 89% of genes are E3 and none are E4.

**Resources (C18):** eggNOG-mapper 3 is still a beta, and MEROPS 12.5 sequence tables were not refreshed upstream.

### 4.3 Chemical Structure and Chemical Classification (added 2026-10-23, performed in the main session)

This section replaces the earlier "not assessed" placeholder for Steps 3 and 4. It is a review of method correctness by the lead agent after two delegated attempts were stopped by a content-safety filter. **Step 5 (Bioactivity & Properties) is still not audited** beyond the factual observations below. Full findings: [chemistry_findings.csv]({{artifact:49d2d008-5378-434d-8baf-b00729778314}}); per-cluster class comparison: [af293_chemistry_class_comparison.csv]({{artifact:ab9b08bf-213d-4b30-a38a-aedab5711070}}).

**What the run produced.** 53 BGCs, of which 4 carry an assembled SMILES (route A_ASSEMBLE), 7 partial, 11 homology-analog, 21 class-only, 8 needs-review, 2 skipped. NPClassifier returned a class for the 4 SMILES, ClassyFire for none (C19), CHAMOIS ran on all 53 regions, and BGC-MAC returned a class for 51. ADMET-AI profiled exactly the 4 molecules with a SMILES; the other 49 rows are null. Leaving those null rather than estimating them is correct practice (CHEM-07).

**CHEM-01 — the substrate-selection rule can discard the best call.** Each A domain collects calls from antiSMASH, Stachelhaus-NN, MASPR and (opt-in) PARAS, and the assembly uses `first_drawable_call`, the first call in rank order that RAIChU can draw (`chemical_structure.py:3110`), with PARAS appended last (`:4405`, `:2301-2318`). For FmqA (AFUA_6G12080) in the fumiquinazoline cluster BGC_045, antiSMASH called `4clBza` (4-chlorobenzoate) with confidence 1.0, which RAIChU cannot draw; Stachelhaus-NN called `Ala`, which it can; PARAS called **anthranilic acid at 0.915**. The assembly used Ala, giving a cyclic tetrapeptide, where the published chemistry of FmqA is anthranilate + L-Trp + L-Ala en route to fumiquinazoline F. The correct call survives only in `structure_alternatives` (rank 2), which the pipeline never scores.

This is a selection-rule problem, not a claim that PARAS is always right: across all 18 A domains of the run, PARAS disagreed with the chosen substrate at 10. At 8 of those its confidence was 0.10–0.26, where the present order is defensible. Two disagreements carry a moderate-to-high PARAS confidence: the anthranilate case above (0.915) and BGC_035_NC_007198.1, where PARAS called alanine at 0.653 against the chosen Pro. Both warrant review under a confidence-aware rule. Published evidence supports promoting PARAS specifically for fungal domains: (Terlouw et al. 2026, JACS Au, doi:10.1021/jacsau.5c01636) for fungal domains PARAS reached about 70% and PARASECT about 66% observed accuracy, against about 23% for the next-best algorithm AdenPredictor, with improvements of 20%, 27% and 22% over AdenPredictor, SANDPUMA and NRPSPredictor2 on independent holdout data. The same paper cautions that accuracy drops on a taxonomy-stratified test set, so a fungal call still needs its confidence reported.

**CHEM-02 — incomparable confidences in one field.** antiSMASH calls carry 1.0 at 10 of 18 domains and Stachelhaus-NN carries 1.0 at 5; PARAS reports a vote fraction. A constant and a calibrated probability should not share a column.

**CHEM-03 — wide boundaries suppress structures.** `structure_routes.tsv` shows that for the gliotoxin BGC_044 the cores AFUA_6G09610 and gliP (AFUA_6G09660) are A_ASSEMBLE at core scope, but the locus is demoted to B_CLASS with `mixed_locus=True`, because the union boundary also swept in the terpene synthase AFUA_6G09770. Two of 53 BGCs show this pattern and one is a characterised cluster. This is a direct downstream cost of C02, and the clearest argument for routing on a core extent.

**CHEM-04 — no domain evidence for class-only loci.** BGC_044 harvested 0 A domains although its region file holds gliP and 18 AMP-binding domains. Every B_CLASS BGC has 0, so the route explains it; the same file also carries the C01 fuzzy-coordinate marker, which would independently misplace those domains. The two causes cannot be separated without a rerun.

**CHEM-05 — BGC-MAC class agreement.** Against the 21 characterised clusters, BGC-MAC's class matches the known compound family 6 times (5 of 18 if the three clusters merged into BGC_050 are excluded), under a mapping that credits either member for hybrids. Genome-wide it calls Terpene for 27 of 53 BGCs, in a genome whose characterised chemistry is largely NRPS and PKS. The one-line rule-based class derived from the consensus backbone agrees 18 times out of 20. Two caveats are essential: every BGC-MAC input here was an inflated or merged region (C02), so this measures the pipeline end to end rather than the model; and the rule-based class is derived from the consensus class, so its agreement reflects backbone detection rather than independent prediction. BGC-MAC and BGC-MAP are trained on MIBiG, and a third-party paper notes that (Sci. Rep. 2026, doi:10.1038/s41598-026-49955-5, a competing method's assessment) BGC-MAP learns its SMILES representations from MIBiG 4.0 compounds during training, and that the small number of compounds in MIBiG 4.0 limits what those chemical representations capture. The fair next step is to re-score on core extents before judging the model.

**CHEM-06 — "complete" does not mean complete.** `structure_completeness.py` defines the flag purely as a wildcard-atom count (T113, decision 19), yet it is reported as `status: complete`. `tailoring_modelled` is False for all 53 predictions, so the 4 SMILES are NRPS core scaffolds: BGC_015, for instance, is cyclo(Trp-Ala), the terezine D-type core of the hexadehydroastechrome pathway, without the prenylation the cluster encodes. Those scaffolds are then passed to NPClassifier, BGC-MAP and ADMET-AI as if they were the metabolite. The assembly itself is sound for that one cluster — it is the labelling that overstates what was computed.

**Assumption check: collinearity.** The route reasons record `iterative_risk_unknown` and `tailoring_not_modelled` on every assembled locus, which is the right instinct: fungal NRPSs are frequently iterative or non-linear, and the terminal condensation domain often performs the cyclisation. The pipeline records the risk but does not quantify it, and no fungal benchmark of the assembled output exists.

**Fungal suitability of the Step 3–4 components reviewed here**

| Component | Classification | Basis | Action |
|---|---|---|---|
| PARAS / PARASECT 2.0.2 | FUNGAL-APPLICABLE WITH LIMITATIONS | ~70% / ~66% observed accuracy on fungal A domains, far above alternatives, but lower on taxonomy-stratified splits | Promote above the heuristics for fungal domains; keep its confidence visible (T453) |
| antiSMASH NRPSPredictor A-domain calls | FUNGAL-APPLICABLE WITH LIMITATIONS | Standard in fungal practice, but produced a bacterial-flavoured `4clBza` call at confidence 1.0 on a fungal quinazolinone NRPS | Keep as one vote; never as a constant-confidence winner (T453) |
| Stachelhaus-NN (FunSuite heuristic) | INSUFFICIENTLY VALIDATED FOR FUNGI | Declared heuristic, unbenchmarked; carries constant confidences | Benchmark against PARAS on fungal domains or demote to a tiebreaker |
| Collinear NRPS assembly + RAIChU drawing | FUNGAL-APPLICABLE WITH LIMITATIONS | RAIChU is a validated drawing toolkit; the collinearity assumption is FunSuite's and is flagged but unquantified for fungi | Report the iterative risk per locus; validate assembled cores against characterised fungal products |
| BGC-MAC / BGC-MAP | INSUFFICIENTLY VALIDATED FOR FUNGI | MIBiG-trained; 6/21 agreement here on confounded inputs; no fungal-stratified evaluation found | Re-score on core extents; add abstain; never override the backbone class (T455) |
| Fungal RiPP precursor hunter | INSUFFICIENTLY VALIDATED FOR FUNGI | Declared unbenchmarked heuristic in the README; two BGCs had no overlapping antiSMASH region, which the audit confirmed as genuine | Benchmark or label every output as hypothesis-only |
| NPClassifier, ClassyFire, CHAMOIS, PIKAChU, ADMET-AI, Deep-PK, MASPR | NOT ASSESSED | Outside the scope of this follow-up review | Audit separately |

### 4.4 Reproducibility and engineering
**Strengths:**
* per-rule conda environments;
* databases pinned by sha256 and size;
* explicit method labels;
* a large unit suite (5,288 passing in the partial environment);
* honest MISSING.txt reporting.

**Gaps:** C13–C17, C19 and C20 (see the action plan in §8). Python versions declared as supported fail on a `joinpath` call (C16). Live-web databases are pinned but not archived (RPR-16), so they cannot be re-obtained once upstream changes. See {L("env_pinning_audit.csv")} and {L("pytest_unit_tier_output.txt")}.

## 5. Evidence from the literature (key sources by claim)
* **Annotation-transfer thresholds:** Tian & Skolnick 2003 (doi:10.1016/j.jmb.2003.08.057); Addou et al. 2009 (doi:10.1016/j.jmb.2008.12.045); Rost 2002 (doi:10.1016/S0022-2836(02)00016-5); Devos & Valencia 2000 (Proteins 41:98).
* **Database misannotation:** Schnoes et al. 2009 (doi:10.1371/journal.pcbi.1000605).
* **Evidence codes:** ECO update, Nadendla et al. 2022 (doi:10.1093/nar/gkab1025).
* **Mining tools:** antiSMASH 8, Blin et al. 2025 (doi:10.1093/nar/gkaf334); FunBGCeX, Tang & Matsuda 2024 (doi:10.1038/s41467-024-48771-7); f-BGM preprint, Zhou et al. 2025 (doi:10.1101/2025.07.08.662937); CASSIS/SMIPS, Wolf et al. 2016 (doi:10.1093/bioinformatics/btv713); Fungal ICS-BGCs, Nickles et al. 2023 (doi:10.1093/nar/gkad573); starfish, Gluck-Thaler & Vogan 2024 (doi:10.1093/nar/gkae327); BiG-SCAPE, Navarro-Muñoz et al. 2020 (doi:10.1038/s41589-019-0400-9).
* **Reference data:** MIBiG 4.0, Zdouc et al. 2025 (doi:10.1093/nar/gkae1115); NCBI Taxonomy, Schoch et al. 2020 (doi:10.1093/database/baaa062); PubChem 2025 (doi:10.1093/nar/gkae1059).
* **Within-species and evolutionary cluster variation (relevant to transfer rules):** Lind et al. 2017 (doi:10.1371/journal.pbio.2003583); gliotoxin BGC evolution, Balamurugan et al. 2024 (doi:10.1093/g3journal/jkae063); gliotoxin MIBiG retirement noted by Steffen et al. 2026 (doi:10.1039/d5ob01965f).
* **Gliotoxin cluster:** Gardiner & Howlett 2005 (doi:10.1016/j.femsle.2005.05.046).

The full list, with which track used each source and the claim it supports, is in {L("funsuite_audit_bibliography.csv")}. Per-track BibTeX: [mining_bibliography.bib]({{artifact:98706326-902f-45f1-ad54-48a1d23d5fa9}}), [bgc_annotate_bibliography.bib]({{artifact:bddc6c4d-bad0-4a81-ac3a-acbaee2db43c}}), [reproducibility_bibliography.bib]({{artifact:ea20bada-7c38-453b-b4e2-c8dab79950c0}}), [curated_retrieval_bibliography.bib]({{artifact:30e1c08a-c93c-4d24-a506-1557d590e2bf}}).

## 6. Recommended improvements (with alternatives)

| Issue | Proposed change | Alternatives considered | Trade-offs | Priority |
|---|---|---|---|---|
| C02/C11 | Two nested extents per BGC: **core** (genes supported by ≥ k detector *types*, or the FunBGCeX/CASSIS extent around core genes) and **envelope** (current union). Split components that have more than one independent core anchor. | (i) Keep the union (max recall, poor precision). (ii) Pick one tool's boundary: FunBGCeX had the best median Jaccard (0.700), but it is reference-dependent and in-distribution on Af293. (iii) Majority vote per gene: Jaccard 0.600 and recall 1.0 in-sample, **not validated**. | The core extent may truncate genuine tailoring genes; keeping the envelope preserves recall. k and the split rule must be calibrated on held-out genomes. | essential |
| C03/C04 | Store donor taxon tier and relation (same strain / same species / same genus / …) on every reference and MIBiG hit. Report E-levels with and without same-species donors. Use size- and coverage-aware KnownClusterBlast metrics (reference genes found **and** query fraction covered). | Removing self-hits entirely would lose correct, useful labels for well-studied genomes. Flagging keeps them and makes the circularity visible. | Flagging needs NCBI taxdump pinning and a synonym table (CR-10). | essential |
| C05 | Parse ECO codes per sentence. Require activity-level experimental evidence (FUNCTION activity sentence, CATALYTIC ACTIVITY or EC) for E1. | Keep entry level (simple, over-credits); use only CATALYTIC ACTIVITY (strict, loses transporters and regulators). | Sentence classification is heuristic and needs a reviewed pattern list plus tests. | essential |
| C06/C09 | Separate transfer reliability from catalytic integrity. Only `degraded` or `truncated` blocks E1. EC depth is scaled by identity: 3 digits at ≥0.40–0.50, 4 digits at ≥0.60, or ≥0.70 at domain level. | Family-specific thresholds (Addou 2009) are more accurate but need calibration data (T282/T441). | — | essential |
| C07 | Absolute f-BGM score threshold calibrated on held-out fungal genomes; report the fraction of genes selected. | Keep the quantile (genome-size invariant, but biased by BGC density). Ratio 0.03: in-sample only. | f-BGM is a preprint with no published calibration; record the choice as a decision. | strongly recommended |
| C08 | Curated product and structure retrieval S1–S4 (spec B, T439–T440). | MIBiG compound SMILES only (narrow); PubChem/LOTUS occurrence alone (not BGC evidence: CR-09). | Licensing, and the need to pin snapshots of live databases. | essential (user feature) |
| C12 | For a single genome, run BiG-SCAPE with MIBiG references (`--include-MIBiG`), or do not report `gcf_id`. Reserve GCFs for multi-genome mode. | BiG-SLiCE or cblaster for large-scale family analyses. | Runtime of the MIBiG comparison. | strongly recommended |
| C13–C15 | Content-addressed cache keys; a per-sample run manifest (input sha256, commit, resolved envs); Snakemake `.pin.txt` explicit environment specs. | Containers (Apptainer/Docker) for every rule give stronger isolation, but carry macOS/arm64 constraints. | — | essential / strongly recommended |

## 7. Tool and database updates (as verified by the tracks, 2026-10-23)
| component | version_used | latest_version |
|---|---|---|
| antiSMASH (fungal mode, --taxon fungi, CASSIS on) | 8.0.4 | 8.0.4 (GitHub release 2025-09-05; no newer tag as of 2026-10-23) |
| CASSIS (inside antiSMASH; standalone cassis.pl opt-in) | antiSMASH 8.0.4 CASSIS with MEME 4.11.2; cassis.pl (commit recorded as aacb854 in icsbgc output) | no new release found (published 2016) |
| FunBGCeX + FunBGCs database | 1.0.1 (setup.cfg; upstream argparse prints 1.0.2) | 1.0.1 on PyPI (releases up to 1.0.1) |
| f-BGM | git 1d5430b (= latest commit, 2026-02-04); model figshare 10.6084/m9.figshare.29396423.v1 | no tagged releases; latest commit 1d5430b |
| CoreFinder (BGC-Finder) | third_party/corefinder (source + huggingface model; version not recorded in run) | preprint 10.1101/2025.04.29.651206 (posted title changed); no peer-reviewed version linked in Crossref |
| icsbgc (Fungal_ICSBGCs: PF05141 scan + CASSIS) | pyhmmer 0.12.3 PF05141 E <= 1e-4; cassis.pl | not checked (repository has no release metadata here) |
| starfish | 1.1.0 | 1.1.0 (GitHub release 2024-11-25) |
| MIBiG (via antiSMASH KnownClusterBlast data) + FunSuite KCB scoring port | MIBiG 4.0 (KCB data_version 4.0); scoring port of antiSMASH 8.0.4 | MIBiG 4.0 is the current release; MIBiG 5.0rc1 on dl.secondarymetabolites.org (Last-Modified 2026-09-21) |
| BiG-SCAPE 2 | 2.0.3, --gcf-cutoffs 0.30 (upstream default), --classify category | 2.0.3 (GitHub release 2026-04-01) |
| FunSuite consensus-sweep merger | funsuite-heuristic:consensus-sweep (HEAD d869e892) | n/a (in-house) |
| InterProScan 6 + member DBs | 6.0.3.0; InterPro 110.0; Pfam 38.2, PANTHER 19.0, CDD 3.21, SMART 9.0 ... | 6.0.3.0 (released 2026-10-15; InterProScan 6 paper Bioinform Adv 2026) |
| SMIPS (anchor genes via InterProScan) | commit cfbd7fc | no tagged releases checked (not re-verified) |
| eggNOG-mapper v3 / eggNOG 7 | 3.0.0-beta6 / eggNOG 7.0.0 | 3.0.0-beta6 is the newest tag (beta); eggNOG v7 published NAR 2026 54:D402 |
| run_dbcan / dbCAN | run_dbcan 5.2.9; dbCAN HMMdb V14; dbCAN-sub 2025; db_v5-2-9_5-5-2026 | 5.2.9 per PyPI listing (2026-05-27 per repo doc); not re-verified beyond PyPI page |
| CUPP | 4.0.0 with 2023.1 library | 2023 library (CUPP 2.0 platform, NAR 2023) |
| MEROPS | 12.5 | 12.5 (8 Sept 2023; sequence/code/family tables not updated in that release) |
| TCDB (DIAMOND best-hit family/subfamily transfer) | as served 2026-10-22 | live database (no numbered release) |
| DeepLoc 2.1 | 2.1 (Fast, ESM-1b) | 2.1 (NAR 2024) |
| SignalP 6 | 6.0i (eukaryotic mode) | 6.0 (Nat Biotechnol 2022) |
| TF domain list (Shelest 2017 + PI additions) | 189 accessions (86 dbd, 55 coregulator, 48 conditional) | Shelest 2017 (no update found) |
| Catalytic-site rules (T277) | catalytic_rules b77639c797c69c0e on Pfam 38.2 | project-internal |
| P450 grouping (PANTHER + MMseqs2 40/55% project groups) | PANTHER 19.0; MMseqs2 18.8cc5c | not re-verified |
| Swiss-Prot Fungi reference set | UniProtKB/Swiss-Prot 2026_03 (38,451 entries; 12,724 flagged experimental) | 2026_03 at run time (not re-verified) |
| MIBiG 4.0 / MITE / FunBGCs references | MIBiG 4.0.1 (active only); MITE 1.32; FunBGCs @654b43f | not re-verified |
| KnownClusterBlast similarity (mibig_blast port) | antiSMASH 8.0.4 algorithm | not checked here |
| PubChem (proposed) | not used | live |
| NPAtlas 3.0 (proposed) | not used | 3.0 (verified via literature; host blocked) |
| LOTUS / Wikidata (proposed) | not used | frozen dumps + live Wikidata (not verified here) |
| COCONUT 2.0 (proposed) | not used | 2.0 (literature) |
| NCBI Taxonomy (proposed) | not used (Fungi boolean only) | live/daily |
| FungiDB / AspGD legacy / MycoCosm (proposed opt-in) | not used | not verified (hosts blocked) |

Notable items:
* **MIBiG 5.0rc1** is on dl.secondarymetabolites.org (Last-Modified 2026-09-21) and contains an active Af293 gliotoxin entry, BGC0003307. Adopt it once antiSMASH ships matching KnownClusterBlast data, and record `data_version` per hit.
* **eggNOG-mapper 3** is still a beta.
* **f-BGM and CoreFinder** exist only as preprints.
* **antiSMASH 8.0.4** has no newer tag as of this check.

## 8. Prioritised action plan

The issue IDs below (C01–C24) are used throughout this report; each groups one or more of the 50 track findings.

| issue_id | finding | stage | type | severity | confidence | priority | recommended_action | card |
|---|---|---|---|---|---|---|---|---|
| C01 | antiSMASH fuzzy `Orig. start/end` markers (`<`,`>`) unparsed outside consolidation: 16/43 Af293 region files read with file-relative coordinates | Chemical Structure / routing evidence (input from Mining) | confirmed bug | high | high | essential | One shared coordinate parser (strip marker, keep fuzzy flag); fail instead of origin 0; regression fixture; rerun Af293 and diff routes | T442 |
| C02 | Consensus boundaries = union of all ≥1-bp-overlapping predictions (transitive), so BGCs inherit antiSMASH's widest span and neighbouring clusters merge (fumagillin + pseurotin + fumitremorgin in BGC_050) | BGC Mining – consolidation | methodological concern | high | high | essential | Core/envelope extents; split components with >1 independent core anchor; calibrate on held-out genomes | T443 |
| C03 | Self-reference circularity: Af293 query hits Af293's own MIBiG/Swiss-Prot/FunBGCs entries; no taxon relation is recorded; 43/72 E1 genes would lose E1 without A. fumigatus references | Mining (MIBiG search) + BGC Annotate | methodological concern | high | high | essential | Record donor taxon tier/relation on every hit (refhits: T437; MIBiG/KCB: T444); report E-levels with/without same-species donors | T437, T444 |
| C04 | MIBiG 4.0 gaps/retired entries (gliotoxin BGC0000361 retired) + KCB %-of-reference-genes scoring lets a 2-gene sesterfisherol entry score 100% on the 37-gene gliotoxin region → terpene class | Mining (MIBiG search) → Classification | methodological concern / inherent limitation | high | high | essential | Size/coverage-aware hit metrics; never infer novelty from no-hit; record KCB data_version; track MIBiG 5.0 | T444, T439, T440 |
| C05 | Swiss-Prot 'experimental' flag is entry-level (any ECO:0000269 in FUNCTION) not claim-level; 27/44 such E1s rest on 'part of the gene cluster' sentences | BGC Annotate – reference_homology | methodological concern | high | high | essential | Sentence-level ECO parsing; require activity-level experimental evidence for E1 | T445 |
| C06 | Integrity `not_assessed` (no residue rule) blocks E1 and roles: 169 E1 candidates blocked, incl. gliP at 100% identity | BGC Annotate – reconcile | methodological concern | high | high | essential | Separate transfer reliability from catalytic integrity; only degraded/truncated block | T438 |
| C07 | f-BGM `pred_score_top_ratio=0.01` is a per-genome quantile (≈1% of genes eligible regardless of BGC content); 12/21 backbones detected | BGC Mining – f-BGM | methodological concern | high | medium | strongly recommended | Absolute, externally calibrated score threshold (decision card) with sensitivity report | T446 |
| C08 | No curated known-structure retrieval: analog hits are names only; 9 BGCs at 100% same-strain/species MIBiG similarity, 7 without a structure | Chemical Structure (design gap) | improvement | high | high | essential (user feature) | Curated product/structure retrieval S1–S4 with completeness + taxonomy checks | T439, T440 |
| C09 | E1 transfers full EC at ≥0.50 identity (below 60% for 4-digit EC in Tian & Skolnick 2003; Addou 2009) | BGC Annotate | methodological concern | medium | high | strongly recommended | Identity-scaled EC depth; family-specific calibration | T438 |
| C10 | CoreFinder (post-hoc annotator) counted as a detecting tool: TSV tool_count = JSON tool_count + 1 in 53/53 rows | BGC Mining – ETL | confirmed bug | medium | high | essential | Exclude annotators from detector counts; regression test | T447 |
| C11 | Consensus tiers count tools, not independent evidence; 'High' (≥4 tools) unreachable (High 0, Medium 40, Low 13) | BGC Mining – consolidation | methodological concern | medium | high | strongly recommended | Evidence-type tiers (rule-based / ML / curated-homology / promoter); report per-gene support | T443 |
| C12 | BiG-SCAPE single-genome run yields only self-duplicate edges (25/25 f-BGM↔FunBGCeX same locus); `--classify category` never compares antiSMASH with other tools; gcf_id carries no family information | BGC Mining – BiG-SCAPE | methodological concern | medium | high | strongly recommended | Run with MIBiG references (--include-MIBiG) or drop GCF claims for single genomes; use for multi-genome mode | T451 |
| C13 | Output reuse on completion alone (no parameter/version/input check); annotator cache key static `0.1.0` | Reproducibility – caching | methodological concern | medium | high | strongly recommended | Cache key = hash(input, params, tool+DB versions, FunSuite commit) | T448 |
| C14 | Outputs lack input-genome checksum, FunSuite commit, resolved env specs; absolute user paths embedded | Reproducibility – provenance | improvement | medium | high | essential | Run manifest (RO-Crate-style) per sample | T448 |
| C15 | Mixed pinning (209 specs: 106 exact, 72 range, 31 unpinned); `defaults`/`pytorch` channels; no lock/pin files; 3 rules use a pre-existing named env | Reproducibility – environments | methodological concern | medium | high | strongly recommended | Snakemake `.pin.txt` explicit specs; conda-forge+bioconda strict | T450 |
| C16 | `importlib.resources` multi-arg `joinpath` fails on Python 3.10/3.11 although declared supported | Reproducibility – code | confirmed bug | medium | high | strongly recommended | Chain joinpath; CI matrix on declared minimum | T449 |
| C17 | No end-to-end scientific regression test; unit tier not hermetic (writes ~/.funsuite); Af293 is in-distribution for references and ML tools | Reproducibility / validation | improvement / inherent limitation | medium | high | strongly recommended | Hermetic unit tier + Af293 ground-truth regression; held-out benchmark (T441) | T449, T441 |
| C18 | eggNOG-mapper 3.0.0-beta6 is a pre-release with open defects; MEROPS 12.5 tables not refreshed upstream | BGC Annotate – resources | inherent limitation | medium | medium | optional | Label as pre-release in outputs; pin; optionally compare with v2.1.x on a subset | — |
| C19 | REST services silently degrade (ClassyFire classified 0/4 SMILES yet step logged successful); Deep-PK has no server version | Classification/Bioactivity – reproducibility | methodological concern | medium | high | strongly recommended | Step status levels complete/degraded/failed in log and report | T452 |
| C20 | Rule `time_min` defaults below measured runtimes (antiSMASH 230.6 min vs 240; f-BGM 189.3 vs 120) | Reproducibility – workflow | methodological concern | medium | high | optional | Use standard `runtime` resource; set from measured values | T450 |
| C21 | CASSIS borders never refine consensus; starfish single-genome cannot delimit Starships; dangling starfish symlink explanation inaccurate | Mining | improvement / limitation | low | high | optional | Use CASSIS/FunBGCeX in core extent (T443); document starfish scope | T443 |
| C22 | DMATS always scaffold role even when tailoring; 89% of genes are E3, none E4 (low level resolution) | BGC Annotate | methodological concern | low | medium | optional | Context-dependent DMATS role; review E3/E4 split | — |
| C23 | MIBiG search translation fallback ignores /codon_start and /transl_table | Mining – MIBiG search | improvement | low | medium | optional | Reuse shared genome_io translator | T444 |
| C24 | Outdated or misleading README citations/descriptions | Documentation | improvement | low | high | optional | Fix citations listed in mining notes | — |

Six chemistry issues (C25–C30) were added to the plan on 2026-10-23; see §4.3.

Full table: [funsuite_action_plan.csv]({{artifact:f69f442f-e249-49de-8ff2-f94558bae920}}) (with source findings). All 50 track findings with evidence and code locations: [funsuite_audit_findings_prioritized.csv]({{artifact:624ec1b4-3b4f-4836-b222-8fabc6c13c55}}).

## 9. Proposed improved workflow (outline)
1. **Input validation and manifest:** genome sha256, assembly accession, taxid and lineage from a pinned taxdump, annotation source, and pseudogene/partial-CDS counts; written before Step 1.
2. **Mining:** unchanged miners. Coordinates go through one shared antiSMASH coordinate parser (T442). Each tool's raw output is cached with a content-addressed key (T448).
3. **Consolidation:** evidence-type support per gene, then **core extent** and **envelope** (T443), then supercluster splitting at independent core anchors, then tiers based on evidence types rather than tool counts. Annotators such as CoreFinder are excluded from detector counts (T447).
4. **Known-cluster layer:** MIBiG/KnownClusterBlast plus FunBGCs, with taxon relation, size/coverage-aware metrics and retired-entry awareness (T444, T439). No hit is never read as novelty.
5. **BGC Annotate:** relation-aware references (T437), claim-level ECO (T445), integrity separated from transfer reliability (T438), and E-level summaries reported with and without same-species donors.
6. **Curated product retrieval** (T440) feeds Chemical Structure as `known_structures`. It never overwrites predicted structures.
7. **Chemistry steps:** pending a separate audit.
8. **Step status levels and regression tests:** each step reports complete / degraded / failed (T452); a hermetic unit tier plus an Af293 ground-truth regression run (T449); and the multi-genome hold-out benchmark (T441).

## 10. Fungal-Specific Methodological Suitability Assessment

Scope: the BGC Mining and BGC Annotate tools and databases, and the proposed curated sources. Chemistry tools (Steps 3–5) were **not classified** (see §0).

**Reconciliation:** the Mining track rated MIBiG "NOT FUNGAL-SPECIFIC BUT SUITABLE" and the Curated track rated it "FUNGAL-APPLICABLE WITH LIMITATIONS". In synthesis it is rated **FUNGAL-APPLICABLE WITH LIMITATIONS**, because of the retired or absent *A. fumigatus* entries and the KnownClusterBlast small-reference bias (C04). Duplicate rows for Swiss-Prot, MITE and FunBGCs were merged.

**Flagged components** (anything other than FUNGAL-VALIDATED or NOT FUNGAL-SPECIFIC BUT SUITABLE):
* **antiSMASH (fungal mode, --taxon fungi, CASSIS on)**: FUNGAL-APPLICABLE WITH LIMITATIONS. *Evidence:* Fungal mode explicitly supported (Blin et al. 2025). Here, 21/21 Af293 backbones detected, but region boundaries are wide (median gene Jaccard 0.259; median 22 extra genes) and 3 clusters fall into one region. *Limitations:* Regions add neighbourhood genes; class rules miss domainless or unusual enzymes; no fungal boundary model besides the optional CASSIS. *Action:* Keep as primary detector; do not use its region as the consensus boundary (MIN-02).
* **f-BGM**: INSUFFICIENTLY VALIDATED FOR FUNGI. *Evidence:* Fungus-specific; the preprint reports in- and out-of-distribution benchmarks against DeepBGC, GECCO and others (bioRxiv 2025; no peer-reviewed version linked in Crossref as of 2026-10-23). Here, 12/21 backbones at top_ratio 0.01. *Limitations:* Not peer-reviewed; per-genome quantile threshold (MIN-07); Af293 probably in training data. *Action:* Keep as optional voter; recalibrate threshold on held-out genomes; re-assess after peer review.
* **CoreFinder (BGC-Finder)**: INSUFFICIENTLY VALIDATED FOR FUNGI. *Evidence:* Preprint reports 842/1,025 core genes found across >700 validated fungal BGCs with precision 0.945. Used here only as a post-hoc gene annotator. *Limitations:* Not peer-reviewed; counted as a detector in exports (MIN-03); no confidence output. *Action:* Keep as an annotator only; record version and model hash.
* **starfish**: FUNGAL-APPLICABLE WITH LIMITATIONS. *Evidence:* Built for fungal Starships (Gluck-Thaler & Vogan 2024). Single-genome mode here yields candidate captains only (15). *Limitations:* Element boundaries need comparative genomes; proximity rule is heuristic (MIN-11). *Action:* Report captains as context only; enable multi-genome mode for mobility claims.
* **MIBiG (via antiSMASH KnownClusterBlast data) + FunSuite KCB scoring port**: FUNGAL-APPLICABLE WITH LIMITATIONS. *Evidence:* Not fungal-specific; contains fungal entries. Here, 10/21 correct product names; gliotoxin missing (retired) and given an unrelated hit. *Limitations:* Retired entries absent; bacterial-oriented identity/coverage thresholds (45%/40%) applied unchanged; no self-hit flag (MIN-05, MIN-06). [Synthesis: reclassified from NOT FUNGAL-SPECIFIC BUT SUITABLE to agree with the annotate/curated tracks, given retired/absent A. fumigatus entries and the KCB … *Action:* Add self-hit flag; record version; plan MIBiG 5 update.
* **FunSuite consensus-sweep merger**: POTENTIALLY UNSUITABLE FOR FUNGI. *Evidence:* No external validation. Here, median Jaccard 0.259 (= antiSMASH), with one 3-cluster merge. *Limitations:* Union boundaries; tool-count tiers (MIN-02, MIN-04). *Action:* Redesign the boundary and tier rules and validate on held-out fungal genomes before relying on consensus extents.
* **eggNOG-mapper v3 / eggNOG 7**: FUNGAL-APPLICABLE WITH LIMITATIONS. *Evidence:* eggNOG 7 covers 12,535 species including fungi; benchmark against KEGG OGs (abstract). No fungal-specific evaluation of v3 found. *Limitations:* Pre-release software with open defects (#620 pipe-containing family names, #619 Pfam realign); data licence unstated; KO-based transfer is pathway-centric (Addou 2009 suggests ~80% identity for safe pathway-label transfer). *Action:* Keep at E3/support; add regression test for OG-name parsing; re-pin at first stable release.
* **CUPP**: FUNGAL-APPLICABLE WITH LIMITATIONS. *Evidence:* CUPP 2.0 implemented >1000 JGI fungal genomes (NAR 2023 abstract); method validated on CAZy families (2019). *Limitations:* Library frozen at 2023; group-level EC inference not used for levels (good). *Action:* Keep opt-in; consensus voter only.
* **TCDB (DIAMOND best-hit family/subfamily transfer)**: FUNGAL-APPLICABLE WITH LIMITATIONS. *Evidence:* Contains fungal systems; thresholds (family 0.25/0.60, subfamily 0.40/0.70, substrate 0.60/0.80) are pack values pending T282 calibration; no fungal validation of these thresholds found. *Limitations:* Substrate transfer across MFS/ABC paralogues is unreliable at moderate identity (expert judgement); unversioned snapshots hamper reproducibility. *Action:* Archive the snapshot hash; calibrate thresholds; keep substrate at E4.
* **DeepLoc 2.1**: FUNGAL-APPLICABLE WITH LIMITATIONS. *Evidence:* Trained/tested on eukaryotic Swiss-Prot data with homology partitioning (4,933 eukaryotic test proteins); no fungal-specific accuracy reported in abstract. *Limitations:* Fast model truncates >1022 aa (relevant to PKS/NRPS); plastid classes N/A for fungi (handled). *Action:* Keep as hint only (current policy).
* **Catalytic-site rules (T277)**: INSUFFICIENTLY VALIDATED FOR FUNGI. *Evidence:* Residues cited per rule (M-CSA/UniProt/papers); several rules checked on fungal references; no fungal-wide sensitivity/specificity measured. *Limitations:* Covers ~19 families; absence of a rule yields not_assessed which blocks E1 (finding ANN-03); P450 heme-Cys check is low-information. *Action:* Benchmark rules on fungal characterized vs pseudogene sets; decouple from E1 gate.
* **P450 grouping (PANTHER + MMseqs2 40/55% project groups)**: FUNGAL-APPLICABLE WITH LIMITATIONS. *Evidence:* 40%/55% identity are the CYP nomenclature family/subfamily conventions (evolutionary, not functional). *Limitations:* Groups are not functions (correctly treated as E5/no role); reference E1 needs 0.70 identity, consistent with Addou 2009 domain-level 70%. *Action:* Keep; never derive reactions from groups.
* **MIBiG 4.0 / MITE / FunBGCs references**: FUNGAL-APPLICABLE WITH LIMITATIONS. *Evidence:* Curated BGC repositories with many fungal entries; FunBGCs is fungal-specific (no per-protein evidence, never experimental). *Limitations:* Pending MIBiG entries excluded (ANN-05); same-species self hits (ANN-01). *Action:* Index pending entries as non-experimental; label same-taxon hits.
* **KnownClusterBlast similarity (mibig_blast port)**: FUNGAL-APPLICABLE WITH LIMITATIONS. *Evidence:* Used widely on fungal genomes; no fungal-specific calibration found by this track *Limitations:* % of reference genes hit favours tiny references; one top hit per merged region *Action:* Keep as context; do not derive class/product from it alone (T440, D-B1)
* **NPAtlas 3.0 (proposed)**: FUNGAL-APPLICABLE WITH LIMITATIONS. *Evidence:* Microbial scope incl. fungi; literature-curated *Limitations:* isolation organism, not BGC *Action:* Occurrence corroboration only
* **FungiDB / AspGD legacy / MycoCosm (proposed opt-in)**: FUNGAL-APPLICABLE WITH LIMITATIONS. *Evidence:* Fungal-specific resources (expert knowledge) *Limitations:* [Synthesis: re-rated from INSUFFICIENTLY VALIDATED; these are fungal-specific curated resources — the open issue is unverified access/licence terms and evidence codes, not fungal suitability.] licence/data-use terms and evidence codes to check; IEA must be excluded *Action:* Verify access/licence before any card

**Summary table** (full text: [funsuite_fungal_suitability.csv]({{artifact:0eba4524-4d32-4396-bb38-04e899aa00d3}}); reconciled: [funsuite_fungal_suitability_reconciled.csv]({{artifact:95ad74ee-3744-4454-aba2-345275840016}})):

| component | classification | fungal_validation_evidence | limitations | action |
|---|---|---|---|---|
| antiSMASH (fungal mode, --taxon fungi, CASSIS on) | FUNGAL-APPLICABLE WITH LIMITATIONS | Fungal mode explicitly supported (Blin et al. 2025). Here, 21/21 Af293 backbones detected, but region boundaries are wide (median gene Jaccard 0.259; median 22 extra genes) and 3 clusters fall into one region. | Regions add neighbourhood genes; class rules miss domainless or unusual enzymes; no fungal boundary model besides the optional CASSIS. | Keep as primary detector; do not use its region as the consensus boundary (MIN-02). |
| CASSIS (inside antiSMASH; standalone cassis.pl opt-in) | FUNGAL-VALIDATED | Designed and evaluated for fungal (eukaryotic) clusters (Wolf et al. 2016). Here, the antiSMASH 'best' prediction for the backbone anchor gives median Jaccard 0.447 (n=12). | Requires an anchor; motif detection fails for weakly co-regulated clusters; MEME version pinning (4.11.2). | Use as one border vote; benchmark the selection rule (MIN-09). |
| FunBGCeX + FunBGCs database | FUNGAL-VALIDATED | Fungus-specific tool applied to about 2,000 fungal genomes, with experimental discovery (Tang & Matsuda 2024; abstract describes a fungal genome-mining tool but does not name FunBGCeX — link to the paper per repo README). Here, … | FunBGCs hits for well-studied species are likely self/conspecific matches; similarity score scale undocumented here. | Keep; add a self-match flag to FunBGCs hits (MIN-05); consider its extent as the core boundary candidate. |
| f-BGM | INSUFFICIENTLY VALIDATED FOR FUNGI | Fungus-specific; the preprint reports in- and out-of-distribution benchmarks against DeepBGC, GECCO and others (bioRxiv 2025; no peer-reviewed version linked in Crossref as of 2026-10-23). Here, 12/21 backbones at top_ratio 0.01. | Not peer-reviewed; per-genome quantile threshold (MIN-07); Af293 probably in training data. | Keep as optional voter; recalibrate threshold on held-out genomes; re-assess after peer review. |
| CoreFinder (BGC-Finder) | INSUFFICIENTLY VALIDATED FOR FUNGI | Preprint reports 842/1,025 core genes found across >700 validated fungal BGCs with precision 0.945. Used here only as a post-hoc gene annotator. | Not peer-reviewed; counted as a detector in exports (MIN-03); no confidence output. | Keep as an annotator only; record version and model hash. |
| icsbgc (Fungal_ICSBGCs: PF05141 scan + CASSIS) | FUNGAL-VALIDATED | Fungal ICS BGC survey (Nickles et al. 2023). Here, 2/2 ICS ground-truth clusters found (Jaccard 0.875 and 0.444). | ICS-only scope; borders replaced by antiSMASH CASSIS for antiSMASH core genes (decision 35). | Keep; exclude from tier denominators for non-ICS clusters (MIN-04). |
| starfish | FUNGAL-APPLICABLE WITH LIMITATIONS | Built for fungal Starships (Gluck-Thaler & Vogan 2024). Single-genome mode here yields candidate captains only (15). | Element boundaries need comparative genomes; proximity rule is heuristic (MIN-11). | Report captains as context only; enable multi-genome mode for mobility claims. |
| MIBiG (via antiSMASH KnownClusterBlast data) + FunSuite KCB scoring port | FUNGAL-APPLICABLE WITH LIMITATIONS | Not fungal-specific; contains fungal entries. Here, 10/21 correct product names; gliotoxin missing (retired) and given an unrelated hit. | Retired entries absent; bacterial-oriented identity/coverage thresholds (45%/40%) applied unchanged; no self-hit flag (MIN-05, MIN-06). [Synthesis: reclassified from NOT FUNGAL-SPECIFIC BUT SUITABLE to agree with the … | Add self-hit flag; record version; plan MIBiG 5 update. |
| BiG-SCAPE 2 | NOT FUNGAL-SPECIFIC BUT SUITABLE | Not fungal-specific; general benchmark on curated BGC-GCF datasets (Draisma et al. 2026). Here, the single-genome run produced only self-duplicate edges (MIN-08). | Meaningless for one genome without a reference set; non-antiSMASH records categoryless. | Use with MIBiG reference or multi-genome cohorts only. |
| FunSuite consensus-sweep merger | POTENTIALLY UNSUITABLE FOR FUNGI | No external validation. Here, median Jaccard 0.259 (= antiSMASH), with one 3-cluster merge. | Union boundaries; tool-count tiers (MIN-02, MIN-04). | Redesign the boundary and tier rules and validate on held-out fungal genomes before relying on consensus extents. |
| InterProScan 6 + member DBs | NOT FUNGAL-SPECIFIC BUT SUITABLE | Member models are built across all kingdoms; IPS6 reproduces IPS5 on all Swiss-Prot sequences (paper). No fungal-specific benchmark; SM families are well represented in Pfam/PANTHER. | Domain presence ≠ function for promiscuous SM domains (P450, MT, SDR); run used --skip-interpro-version-check; PANTHER subfamily placement depended on a patched treegrafter.py (repo card T343). | Keep; record patched treegrafter in run metadata (already done). |
| SMIPS (anchor genes via InterProScan) | FUNGAL-VALIDATED | Designed for eukaryotic/fungal genomes (Wolf et al. 2016, with CASSIS); evaluated on fungal clusters in that paper. | Only PKS/NRPS/DMATS anchors; terpene, RiPP and hybrid classes not covered. | Keep as rule-based core vote. |
| eggNOG-mapper v3 / eggNOG 7 | FUNGAL-APPLICABLE WITH LIMITATIONS | eggNOG 7 covers 12,535 species including fungi; benchmark against KEGG OGs (abstract). No fungal-specific evaluation of v3 found. | Pre-release software with open defects (#620 pipe-containing family names, #619 Pfam realign); data licence unstated; KO-based transfer is pathway-centric (Addou 2009 suggests ~80% identity for safe pathway-label transfer). | Keep at E3/support; add regression test for OG-name parsing; re-pin at first stable release. |
| run_dbcan / dbCAN | NOT FUNGAL-SPECIFIC BUT SUITABLE | CAZy families are taxon-agnostic and include fungal enzymes; dbCAN3 paper is not fungal-specific. | AA1/AA3/AA7 overlap SM oxidoreductases (handled by P8); single-method calls are weak (handled as E4). | Keep. |
| CUPP | FUNGAL-APPLICABLE WITH LIMITATIONS | CUPP 2.0 implemented >1000 JGI fungal genomes (NAR 2023 abstract); method validated on CAZy families (2019). | Library frozen at 2023; group-level EC inference not used for levels (good). | Keep opt-in; consensus voter only. |
| MEROPS | NOT FUNGAL-SPECIFIC BUT SUITABLE | Kingdom-wide classification; no fungal-specific evaluation. | Unit-coverage floor (0.5) is FunSuite-defined; upstream sequence tables stale. | Keep; document 12.5 caveat. |
| TCDB (DIAMOND best-hit family/subfamily transfer) | FUNGAL-APPLICABLE WITH LIMITATIONS | Contains fungal systems; thresholds (family 0.25/0.60, subfamily 0.40/0.70, substrate 0.60/0.80) are pack values pending T282 calibration; no fungal validation of these thresholds found. | Substrate transfer across MFS/ABC paralogues is unreliable at moderate identity (expert judgement); unversioned snapshots hamper reproducibility. | Archive the snapshot hash; calibrate thresholds; keep substrate at E4. |
| DeepLoc 2.1 | FUNGAL-APPLICABLE WITH LIMITATIONS | Trained/tested on eukaryotic Swiss-Prot data with homology partitioning (4,933 eukaryotic test proteins); no fungal-specific accuracy reported in abstract. | Fast model truncates >1022 aa (relevant to PKS/NRPS); plastid classes N/A for fungi (handled). | Keep as hint only (current policy). |
| SignalP 6 | NOT FUNGAL-SPECIFIC BUT SUITABLE | Eukaryotic training data include fungal proteins (not separately benchmarked in abstract). | Localization only; not a role. | Keep. |
| TF domain list (Shelest 2017 + PI additions) | FUNGAL-VALIDATED | Derived from whole-genome TF annotation of >200 fungal species (abstract). | Domain list from 2017 InterPro; IPR012340 is a PI addition; pathway-specific vs global regulator not separable by domain. | Keep; re-map accessions to InterPro 110 each release. |
| Catalytic-site rules (T277) | INSUFFICIENTLY VALIDATED FOR FUNGI | Residues cited per rule (M-CSA/UniProt/papers); several rules checked on fungal references; no fungal-wide sensitivity/specificity measured. | Covers ~19 families; absence of a rule yields not_assessed which blocks E1 (finding ANN-03); P450 heme-Cys check is low-information. | Benchmark rules on fungal characterized vs pseudogene sets; decouple from E1 gate. |
| P450 grouping (PANTHER + MMseqs2 40/55% project groups) | FUNGAL-APPLICABLE WITH LIMITATIONS | 40%/55% identity are the CYP nomenclature family/subfamily conventions (evolutionary, not functional). | Groups are not functions (correctly treated as E5/no role); reference E1 needs 0.70 identity, consistent with Addou 2009 domain-level 70%. | Keep; never derive reactions from groups. |
| Swiss-Prot Fungi reference set | FUNGAL-VALIDATED | Manually curated; lowest misannotation among public DBs (Schnoes 2009). | Experimental flag entry-level (ANN-02); contains the query organism's own entries (ANN-01). | Claim-level ECO parsing; same-taxon labelling. |
| MIBiG 4.0 / MITE / FunBGCs references | FUNGAL-APPLICABLE WITH LIMITATIONS | Curated BGC repositories with many fungal entries; FunBGCs is fungal-specific (no per-protein evidence, never experimental). | Pending MIBiG entries excluded (ANN-05); same-species self hits (ANN-01). | Index pending entries as non-experimental; label same-taxon hits. |
| KnownClusterBlast similarity (mibig_blast port) | FUNGAL-APPLICABLE WITH LIMITATIONS | Used widely on fungal genomes; no fungal-specific calibration found by this track | % of reference genes hit favours tiny references; one top hit per merged region | Keep as context; do not derive class/product from it alone (T440, D-B1) |
| PubChem (proposed) | NOT FUNGAL-SPECIFIC BUT SUITABLE | Not fungal-specific; Taxonomy section aggregates LOTUS/COCONUT/KNApSAcK/NPASS | name ambiguity; occurrence ≠ biosynthesis | Setup-time resolver with pinned snapshot (T439) |
| NPAtlas 3.0 (proposed) | FUNGAL-APPLICABLE WITH LIMITATIONS | Microbial scope incl. fungi; literature-curated | isolation organism, not BGC | Occurrence corroboration only |
| LOTUS / Wikidata (proposed) | NOT FUNGAL-SPECIFIC BUT SUITABLE | All kingdoms; not fungal-specific | incorrect pairs acknowledged; occurrence only | Occurrence corroboration only, low weight |
| COCONUT 2.0 (proposed) | NOT FUNGAL-SPECIFIC BUT SUITABLE | Aggregator; not fungal-specific | mixed-quality organism links; data licence to verify | Optional; occurrence only |
| NCBI Taxonomy (proposed) | NOT FUNGAL-SPECIFIC BUT SUITABLE | Curated lineage for fungi; synonyms need handling | teleomorph/anamorph names | Pinned taxdump + synonym table (T437) |
| FungiDB / AspGD legacy / MycoCosm (proposed opt-in) | FUNGAL-APPLICABLE WITH LIMITATIONS | Fungal-specific resources (expert knowledge) | [Synthesis: re-rated from INSUFFICIENTLY VALIDATED; these are fungal-specific curated resources — the open issue is unverified access/licence terms and evidence codes, not fungal suitability.] licence/data-use terms and evidence … | Verify access/licence before any card |

**Overarching point:** the consensus merger, an in-house heuristic, is the one component rated POTENTIALLY UNSUITABLE as configured. This is not because it was designed for non-fungal organisms. Its union rule ignores the dense, often adjacent or intertwined BGC organisation of *Aspergillus* genomes (e.g. the fumagillin/pseurotin supercluster).

## 11. Inputs for the multi-genome benchmark design (for our future joint design)
1. **Ground-truth policy:** characterised clusters with a primary-literature gene set. Separate "experimentally bounded" from "literature gene set" clusters. Version-pin the MIBiG/FunBGCs entries used, and record retired entries ([af293_ground_truth.csv]({{artifact:13f2feec-9a38-4405-b5d0-caa78b6b7175}}) is the template, 21 clusters).
2. **Leakage control:** for each test genome, build reference databases without same-species (and, separately, same-genus) entries (T441). For f-BGM and CoreFinder, prefer genomes absent from their training sets; check with the authors or the preprint supplements.
3. **Candidate genomes** (to verify and pin before use): *A. nidulans* FGSC A4, *A. niger*, *Penicillium rubens* Wisconsin 54-1255 (proposed by the curated track), plus a non-Eurotiomycete with characterised clusters (e.g. a *Fusarium* or *Botrytis*) to test taxonomic transfer. Expert suggestion; not verified here.
4. **Metrics by stage:** backbone recall; gene-level Jaccard and over-/under-extension; split/merge counts; precision on curated-negative regions, where definable; E-level calibration (precision versus identity, per enzyme family); and product-label precision by taxon tier, with Wilson 95% confidence intervals.
5. **Regression set:** the Af293 run as a fixed fixture (coordinate parsing, tool counts, the BGC_050 split, gliotoxin labelling).

## 12. Remaining uncertainties
* [mining] Does BGC Annotate or any E-level rule read tool_count/tools from the TSV or the GenBank qualifiers (where CoreFinder inflates the count)? Not traced in this track.
* [mining] Which downstream outputs actually used file-relative coordinates from routing_evidence.py for the 16 fuzzy-bound regions? The root cause is confirmed; the magnitude of downstream impact was not quantified.
* [mining] Are Af293 clusters in the f-BGM, FunBGCs and CoreFinder training sets? If so, recall on Af293 is in-distribution. Not checked against the training lists.
* [mining] Will antiSMASH ship KnownClusterBlast data built from MIBiG 5.0? 5.0rc1 exists on dl.secondarymetabolites.org; final release timing unknown.
* [mining] Should the consensus boundary rule (core vs envelope) be calibrated on a held-out fungal benchmark? Candidate sets: other Aspergillus species with characterized clusters (e.g. A. nidulans, A. niger) excluding training overlap.
* [mining] Upstream FunBGCeX reports version 1.0.2 in argparse but 1.0.1 in setup.cfg/PyPI; which is authoritative for provenance labels?
* [annotate] Are the gliotoxin, fumitremorgin and A. fumigatus DHN-melanin MIBiG entries pending in MIBiG 4.0.1? This is inferred from the manifest left-out reason; it was not checked per entry.
* [annotate] Does eggNOG-mapper 3.0.0-beta6 issue #620 (pipe-containing family names) drop KO/GO annotations in this run? All 3,060 OG ids contain a pipe.
* [annotate] Should Swiss-Prot references with activity-level ECO:0000269 cast a class/role vote when the class map has no class (it would fix gliK, gliT, ayg1, arp1, tpcI/K/L, helE)?
* [annotate] Is the ftm + fma/pso merge into one 58-gene BGC_050 a consolidation artefact? This belongs to the Mining/boundary track.
* [reproducibility] How much do the file-relative aSDomain coordinates of the 16 affected regions change structure routes? Re-running Chemical Structure with a fixed parser and diffing structure_routes.tsv would quantify it (not done: no reruns in this audit).
* [reproducibility] Do the 6 BGCs near scaffold starts (BGC_019, 028, 029, 038, 047, 050) receive spurious antiSMASH domain evidence from file-relative coordinates? This needs a trace through routing_evidence joins.
* [reproducibility] Does eggNOG-mapper beta6 issue #620 (truncated OG IDs) affect FunSuite's eggnog parsing on Af293?
* [reproducibility] Are f-BGM, CoreFinder, DeepLoc2 and BGC-MAC/MAP inference deterministic across runs and threads? No seeds are recorded for them, and this audit did not test it.
* [reproducibility] Is the 1-protein gap between 1066 genes and 1065 searched proteins in BGC Annotate an expected exclusion (no usable translation / pseudogene)?
* [reproducibility] p450 MMseqs2 contributed 0 of 1065 proteins with rows while 32 P450 candidates were found. Is that expected (reference set scope), or a silent search failure?
* [curated] Decision D-A1: may R0/R1 own records bypass the integrity not_assessed gate for E1?
* [curated] Decision D-A2: EC granularity by relation (full EC only R0–R2)?
* [curated] Decision D-B1: should mibig_chemical_class follow S1/S2 donors instead of the KCB top hit?
* [curated] Current MIBiG (post-4.0 rolling), NPAtlas, COCONUT, LOTUS versions and data licences were not verifiable (hosts blocked); verify at T439.
* [curated] RefSeq accessions for held-out genomes (A. nidulans FGSC A4, A. niger, P. rubens Wisconsin 54-1255) to be pinned in T441.
* [curated] Card numbers T437–T441 are provisional; other audit tracks may claim the same numbers.
* [synthesis] The effect of C01 on each Chemical Structure route is unquantified until Chemical Structure is re-run after the fix.
* [synthesis] Whether the 13 single-tool Low-tier BGCs are false positives or uncharacterised clusters cannot be decided from one genome.

## Appendix — track artifacts
* [af293_ground_truth.csv]({{artifact:13f2feec-9a38-4405-b5d0-caa78b6b7175}}) — mining: Canonical Af293 characterized-BGC ground truth (21 clusters, AFUA locus tags, coordinates, MIBiG accession/status, evidence, DOIs)
* [af293_mining_benchmark.csv]({{artifact:a283cfab-56b7-4150-a0f4-744e154f20e0}}) — mining: Per-cluster x tool detection, Jaccard, extra/missing genes, consolidated BGC, class, MIBiG/FunBGCs hit concordance, self-hit flag
* [af293_detection_by_tool.png]({{artifact:85f557b8-7785-4215-a57a-033e7b0ba668}}) — mining: Heatmap: gene-level Jaccard by tool x characterized cluster
* [af293_consolidated_bgc_support.csv]({{artifact:ae5ef1b3-9d92-49a3-9594-e62871100118}}) — mining: All 53 consolidated BGCs: detectors (JSON vs TSV), tier, class, GT overlap, MIBiG hit
* [af293_tool_summary.csv]({{artifact:fef04d70-4448-4b15-a0b4-b890a79cbe34}}) — mining: Per-tool recall and boundary summary
* [fbgm_threshold_sensitivity.csv]({{artifact:01263f4a-269d-4884-a343-70432284feb0}}) — mining: f-BGM top-ratio/absolute threshold gene-level sensitivity on Af293 (in-sample)
* [af293_boundary_policy_comparison.csv]({{artifact:078ebe58-0201-46bb-b12f-616a02d1e155}}) — mining: Union vs >=2-detector majority boundary (exploratory, post hoc)
* [mining_findings.csv]({{artifact:394c9dac-bf69-4f8b-8987-4f088287b397}}) — mining: 14 mining findings with evidence, code locations, recommendations
* [mining_fungal_suitability.csv]({{artifact:e45c31a2-f0df-4e5d-8220-529341f7f9a1}}) — mining: 5-level fungal suitability for 10 mining components with versions
* [mining_bibliography.csv]({{artifact:3462b3ef-a0f0-414b-b269-40b6117efc16}}) — mining: 42 resolved references (Crossref/PubMed), verification notes; FunBGCeX row notes failed automated keyword check, manual abstract reading …
* [mining_bibliography.bib]({{artifact:98706326-902f-45f1-ad54-48a1d23d5fa9}}) — mining: BibTeX of the same
* [mining_audit_notes.md]({{artifact:7bda2f82-dabf-4469-8812-2b0089be5040}}) — mining: Concise track notes
* [bgc_annotate_af293_spotcheck.csv]({{artifact:92b9c9a0-6fc6-463f-b491-c206debafd26}}) — annotate: Per-gene spot-check of 7 known Af293 clusters vs curated MIBiG/Swiss-Prot functions
* [bgc_annotate_e1_reference_provenance.csv]({{artifact:4db174f6-fbc9-49d7-a292-bf13988d575c}}) — annotate: All 72 E1 genes: cited reference, taxon relation, experimental basis, counterfactual without A. fumigatus refs
* [bgc_annotate_findings.csv]({{artifact:645a7ae2-d9ec-49f7-8762-4e5dbe36b496}}) — annotate: 9 BGC Annotate findings
* [bgc_annotate_fungal_suitability.csv]({{artifact:b0d8f58b-4e3d-4432-8cfe-171dd1e9972c}}) — annotate: Fungal suitability of 14 annotation components
* [bgc_annotate_bibliography.csv]({{artifact:841411e3-ba19-4c21-81d7-ec30a693ca39}}) — annotate: 25 references, Crossref-resolved; 17 claim-checked against PubMed abstracts
* [bgc_annotate_bibliography.bib]({{artifact:bddc6c4d-bad0-4a81-ac3a-acbaee2db43c}}) — annotate: BibTeX of the same
* [bgc_annotate_audit_notes.md]({{artifact:eadf2809-34c5-423e-9823-5e36361eac4a}}) — annotate: Track notes
* [reproducibility_findings.csv]({{artifact:570fe428-f303-43ed-a3a3-a00846bf7eaf}}) — reproducibility: 16 prioritized reproducibility/workflow findings with evidence, code locations, recommendations
* [env_pinning_audit.csv]({{artifact:fb699732-f94c-47aa-8436-4082317178d2}}) — reproducibility: Per-env pinning depth, channels, editable installs, post-deploy scripts (25 env files)
* [orig_coordinate_parse_audit.csv]({{artifact:fbcca567-9388-4b1b-9fb5-a35b77ceead6}}) — reproducibility: 43 Af293 antiSMASH region files: raw Orig. start/end vs chemical_structure and consolidation parser outputs
* [bgcs_overlapping_unparsed_regions.csv]({{artifact:fba0b668-cc07-49c2-b5aa-892d0a325b28}}) — reproducibility: 16 consolidated BGCs overlapping regions with unreadable origin, with structure routes
* [reproducibility_bibliography.csv]({{artifact:c2aff780-0310-46df-9525-adefbb46f6c3}}) — reproducibility: References with DOI/URL, verification flag and supported claim
* [reproducibility_bibliography.bib]({{artifact:ea20bada-7c38-453b-b4e2-c8dab79950c0}}) — reproducibility: BibTeX of the same references
* [reproducibility_track_notes.md]({{artifact:159d15b1-b0af-4bc1-9b81-44ef8685b133}}) — reproducibility: Concise track notes: method, confirmed defects, concerns, strengths, best-practice comparison
* [pytest_unit_tier_output.txt]({{artifact:41033df6-7d63-4f23-b2fd-b70ab8bd8e68}}) — reproducibility: Raw output of the unit-tier pytest run (provisional; sandboxed, Python 3.11, repo copy without third_party)
* [spec_A_curated_gene_annotation_retrieval.md]({{artifact:61eaf6ba-caf4-4835-893c-61f5dc0a3b3f}}) — curated: Spec A: curated gene-annotation retrieval (relations R0–R4, taxonomy tiers, RBH, EC granularity, hold-out validation)
* [spec_B_curated_bgc_product_retrieval.md]({{artifact:4d15eb79-eb44-4f8a-ac1b-3edde4ee8dba}}) — curated: Spec B: curated BGC product/structure retrieval (labels S1–S4, missing-gene penalties, occurrence corroboration)
* [T437-annotation-ref-hit-taxon-tier-and-transfer-relation.md]({{artifact:338b0405-9416-45bf-a177-45edfcf139da}}) — curated: Card: taxon tier + transfer relation on ref_hit rows
* [T438-annotation-own-record-e1-and-ec-granularity-decision-card.md]({{artifact:74f9e3b1-9f7c-458f-b9d7-95e9dba1aa55}}) — curated: Decision card: own-record E1 integrity waiver; EC granularity
* [T439-refhits-mibig-entry-metadata-retired-entries-and-compound-tables.md]({{artifact:23437caf-a5fb-48e4-988f-b2983aa9b380}}) — curated: Card: MIBiG entry metadata, retired entries, pinned compound/occurrence tables
* [T440-curated-products-annotator-and-known-structures.md]({{artifact:695ca9ad-7bef-4554-bcc1-143573fdd0cc}}) — curated: Card: curated_products annotator and known_structures
* [T441-benchmark-holdout-modes-and-loso-validation.md]({{artifact:e76c223b-608d-4c87-906b-7778ec121dff}}) — curated: Card: leave-own-species/genus-out modes and validation report
* [af293_bgc_curated_coverage.csv]({{artifact:103285ad-2fd7-4e09-97b1-b2958be6f6df}}) — curated: Per-BGC curated coverage (53 BGCs): experimental hits by tier, own records, MIBiG donor tier, structure route
* [af293_gene_curated_coverage.csv]({{artifact:52d7c976-f731-4ea4-ab24-6ba86fb7872c}}) — curated: Per-gene curated coverage (1,066 genes): best hits per DB, identity/coverage/tier, final level
* [af293_known_products_attachment.csv]({{artifact:d64c9c6c-6fdc-4496-9ff0-81653b086b6b}}) — curated: 18 Swiss-Prot-named Af293 products vs BGC-level labels
* [af293_mibig_fumigatus_entries.csv]({{artifact:9b947c02-1780-48a7-a12f-b33904c0d5bb}}) — curated: MIBiG entries from A. fumigatus/novofumigatus and fraction of genes found
* [curated_sources_survey.csv]({{artifact:c6172afa-09fb-4793-9375-4b5d807b567c}}) — curated: Curated source survey (12 sources)
* [curated_retrieval_findings.csv]({{artifact:13720408-7b71-4912-a615-c84498966113}}) — curated: Findings table for this track
* [curated_retrieval_bibliography.csv]({{artifact:f5f5a450-f8e5-4adc-945e-5642cc4bb49d}}) — curated: Bibliography with DOI resolution and claim checks
* [curated_retrieval_bibliography.bib]({{artifact:30e1c08a-c93c-4d24-a506-1557d590e2bf}}) — curated: BibTeX
* [curated_retrieval_track_notes.md]({{artifact:6a1e4ce9-08cd-4e20-9dd9-4e34c9e4fe64}}) — curated: Track notes: method, measurements, caveats
* [loso_product_transfer_by_identity.csv]({{artifact:e69c4010-f012-453f-82d8-1e4b7d5b9db9}}) — curated: Provisional LOSO product agreement by identity bin and tier
* [loso_product_transfer_per_gene.csv]({{artifact:69ab2bbc-26d2-4f84-826c-0e7dc9826cdc}}) — curated: Provisional LOSO per-gene best non-species hit
* [loso_e1_summary.csv]({{artifact:2bfedb6c-1647-46cb-8519-95c92034de9e}}) — curated: E1-candidate genes with and without same-species references
* [refhit_rows_by_db_and_tier.csv]({{artifact:ac9640e8-e9ac-4356-8fc6-33d52b0e0b39}}) — curated: ref_hit rows by database and taxonomic tier
