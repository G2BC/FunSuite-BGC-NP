# Step 2 structure routing: impact on the 116 BGCs of this host

Appendix of [`step_02_structure_routing.md`](step_02_structure_routing.md). **Decided, not implemented.** Computed on 2026-10-08, read-only, from reports that are already on disk; no tool was run and no result file was written.

## 1. What was computed

**Input.** The 116 BGCs of four samples on the author's host: the demo `NC_007199.1` (9 BGCs) and `NC_007198.1` (1) under `~/funsuite-demo/results-full/`, and `Rickiella_edulis` (39) and `GCF_000585535.1` (67) under `results/` of the main checkout. Each has a consolidated report; 115 have a Step 2 report (the demo `NC_007198.1` BGC was never run through Step 2). The stored Step 2 reports were written between 2026-09-30 and 2026-10-02, so they predate T204 (2026-10-07) and, for the demo and `Rickiella_edulis`, T113. "Today" below is therefore not the stored tier: it is the gate of `origin/main` 08f2f0b (`TractabilityGate.route_bgc`, including T204's rule) run on each consolidated report, which gives 35 Tier A and 81 Bypassed BGCs. The stored reports supply the SMILES and the A-domain calls.

**Evidence read** (D2): per BGC, the antiSMASH region GenBank of each antiSMASH prediction (per-CDS rule nominations in `gene_functions`, `aSModule`, the KS subtype, `contig_edge`), the FunBGCeX per-protein file `<genome>_analysis.csv` (rows whose `locus_tag` is a gene of the BGC or whose span lies inside it: `core` and `domain_organization`), f-BGM's `putative_core_enzyme`, icsbgc's core genes, CoreFinder's product class, and, for G5, the stored `a_domains`. The antiSMASH JSON `region_predictions` were read for the `hint_smiles` count.

**Rules applied.** D5 (roll-up), D6 (NRPS gate failure), D7 (G1 = at least 2 A-T modules, antiSMASH when the region exists, else FunBGCeX, disagreement is `REVIEW`), D8 (reported, see below), D9 (the G3 list is not approved, so no accession matches and every group passes with `iterative_risk = unknown`), D10 (CoreFinder is a vote; the five Tier A BGCs set by a CoreFinder class become `SKIP`), D11, D12, D14, D16 (G2 passes, not assessed) and D17 (any call counts for G5). Where the decisions are silent, the proposals of section 11 of the design were used: Q1 (a protein two tools put in different classes is `REVIEW`), Q2 (all NRPS cores of a BGC are one group), Q3 (icsbgc counts as ICS evidence, SMIPS does not), Q4, Q5 (a SMILES survives only if the locus route is `A_ASSEMBLE`).

**Two readings of the labels the card does not name.** The mapping is not approved (D8, T226). Of the labels that occur in these BGCs, some are named by the reference card's table (kind E), some are the same class by name (I), and some have no row (U, "unmapped"). *Strict*: a core with an unmapped label is `REVIEW` (the card's own default, "unknown rule defaults to `REVIEW`"). *Lenient*: unmapped labels are ignored, as if the approved mapping called them tailoring or no-core, and a same-protein NRPS against NRPS-like disagreement is settled for FunBGCeX's architecture-derived label. They are two readings, not bounds: the approved mapping may also make a label a scaffold class, which neither reading shows. A route is **firm** when no unmapped label, no inferred (I) label and no unassessable gate contributes to it, and **provisional** otherwise; every provisional row says why.

**Reproducibility.** The figures come from a one-off read-only script that is not committed. T228's shadow run recomputes this table with the committed code on the same four samples, and any difference there is a finding to be explained.

## 2. Counts

| Route | Strict reading | Lenient reading | Firm (strict) | Provisional (strict) |
| :-- | --: | --: | --: | --: |
| `A_ASSEMBLE` (ASM) | 1 | 3 | 1 | 0 |
| `A_PARTIAL` (PART) | 19 | 20 | 14 | 5 |
| `B_HOMOLOGY` (HOM) | 13 | 15 | 12 | 1 |
| `B_CLASS` (CLS) | 24 | 27 | 21 | 3 |
| `REVIEW` (REV) | 25 | 1 | 1 | 24 |
| `SKIP` (SKIP) | 34 | 50 | 34 | 0 |
| **Total** | **116** | **116** | **83** | **33** |

Per sample, strict reading:

| Sample | BGCs | ASM | PART | HOM | CLS | REV | SKIP |
| :-- | --: | --: | --: | --: | --: | --: | --: |
| demo NC_007199.1 | 9 | 1 | 3 | 0 | 3 | 2 | 0 |
| demo NC_007198.1 | 1 | 0 | 0 | 0 | 1 | 0 | 0 |
| Rickiella_edulis | 39 | 0 | 6 | 10 | 14 | 9 | 0 |
| GCF_000585535.1 | 67 | 0 | 10 | 3 | 6 | 14 | 34 |

Per sample, lenient reading:

| Sample | BGCs | ASM | PART | HOM | CLS | REV | SKIP |
| :-- | --: | --: | --: | --: | --: | --: | --: |
| demo NC_007199.1 | 9 | 1 | 3 | 0 | 4 | 0 | 1 |
| demo NC_007198.1 | 1 | 0 | 0 | 0 | 1 | 0 | 0 |
| Rickiella_edulis | 39 | 1 | 6 | 12 | 14 | 0 | 6 |
| GCF_000585535.1 | 67 | 1 | 11 | 3 | 8 | 1 | 43 |

**Against today.** Today's gate on the consolidated reports, against the new route (strict):

| Today \ new route | ASM | PART | HOM | CLS | REV | SKIP | Total |
| :-- | --: | --: | --: | --: | --: | --: | --: |
| Tier A | 1 | 19 | 2 | 1 | 7 | 5 | 35 |
| Bypassed | 0 | 0 | 11 | 23 | 18 | 29 | 81 |

Lenient:

| Today \ new route | ASM | PART | HOM | CLS | REV | SKIP | Total |
| :-- | --: | --: | --: | --: | --: | --: | --: |
| Tier A | 3 | 20 | 3 | 2 | 1 | 6 | 35 |
| Bypassed | 0 | 0 | 12 | 25 | 0 | 44 | 81 |

The derived alias `tractability_tier` (Tier A = `A_ASSEMBLE` or `A_PARTIAL`) would give **20** Tier A BGCs (strict) or **23** (lenient), against 35 today. 15 Tier A BGCs leave Tier A (strict) and 12 (lenient); **no Bypassed BGC becomes Tier A**. Mixed loci: 11 (strict), 6 (lenient).

## 3. The 35 BGCs that are Tier A today

Route (strict) and, after it, the reading with the unmapped labels ignored. Core abbreviations as in section 8.

| BGC | Today | Route | Unmapped ignored | Stored SMILES | Cores (class:route) |
| :-- | :-- | :-- | :-- | :-- | :-- |
| NC_007199.1 002 | RiPP branch | **PART** (prov.) | PART | none | RiPP:PART |
| NC_007199.1 003 | collinear | **PART** | PART | whole | NRPS-like:PART |
| NC_007199.1 006 | collinear | **PART** | PART | whole | NRPS-like:PART |
| NC_007199.1 007 | collinear | **CLS** | CLS | whole | NRPS:ASM; NRPS:ASM; terpene:CLS |
| NC_007199.1 008 | collinear | **ASM** | ASM | fragment | NRPS:ASM; NRPS:ASM |
| Rickiella_edulis 007 | collinear | **HOM** | HOM | fragment | PKS-NRPS:HOM |
| Rickiella_edulis 009 | collinear | **PART** | PART | none | NRPS-like:PART |
| Rickiella_edulis 010 | collinear | **PART** | PART | whole | NRPS-like:PART |
| Rickiella_edulis 025 | collinear | **PART** | PART | whole | NRPS-like:PART |
| Rickiella_edulis 027 | collinear | **REV** (prov.) | ASM | whole | NRPS:ASM; ?NRP-metallophore:REV x2 |
| Rickiella_edulis 028 | collinear | **PART** | PART | whole | NRPS-like:PART |
| Rickiella_edulis 030 | collinear | **REV** (prov.) | HOM | fragment | T1PKS:HOM; ?PKS-like:REV |
| Rickiella_edulis 034 | collinear | **PART** | PART | fragment | NRPS-like:PART |
| Rickiella_edulis 035 | RiPP branch | **PART** (prov.) | PART | none | RiPP:PART |
| GCF_000585535.1 003 | collinear | **SKIP** | SKIP | none | none |
| GCF_000585535.1 006 | RiPP branch | **PART** (prov.) | PART | none | RiPP:PART |
| GCF_000585535.1 010 | collinear | **PART** | PART | whole | NRPS-like:PART |
| GCF_000585535.1 017 | collinear | **REV** (prov.) | SKIP | none | ?betalactone:REV x2 |
| GCF_000585535.1 019 | collinear | **REV** (prov.) | ASM | whole | NRPS:ASM; ?NRP-metallophore:REV x2 |
| GCF_000585535.1 022 | collinear | **PART** | PART | whole | NRPS-like:PART |
| GCF_000585535.1 023 | collinear | **SKIP** | SKIP | none | none |
| GCF_000585535.1 024 | collinear | **PART** | PART | whole | NRPS-like:PART |
| GCF_000585535.1 025 | collinear | **PART** | PART | whole | NRPS-like:PART |
| GCF_000585535.1 027 | collinear | **SKIP** | SKIP | none | none |
| GCF_000585535.1 028 | collinear | **REV** (prov.) | CLS | whole | ICS:CLS; NRPS-like:PART; ?isocyanide-nrp:REV |
| GCF_000585535.1 039 | collinear | **PART** | PART | whole | NRPS-like:PART |
| GCF_000585535.1 041 | collinear | **SKIP** | SKIP | none | none |
| GCF_000585535.1 042 | collinear | **PART** | PART | whole | NRPS-like:PART |
| GCF_000585535.1 043 | RiPP branch | **PART** (prov.) | PART | none | RiPP:PART |
| GCF_000585535.1 045 | collinear | **HOM** | HOM | none | T3PKS:HOM |
| GCF_000585535.1 050 | collinear | **PART** | PART | whole | NRPS-like:PART |
| GCF_000585535.1 052 | collinear | **REV** | REV | fragment | NRPS:REV |
| GCF_000585535.1 054 | collinear | **REV** (prov.) | PART | fragment | NRPS:REV; NRPS-like:PART; disagree(FunBGCeX:NRPS-like vs f-BGM:NRPS):REV |
| GCF_000585535.1 058 | RiPP branch | **PART** (prov.) | PART | none | RiPP:PART |
| GCF_000585535.1 064 | collinear | **SKIP** | SKIP | none | none |

The 15 that leave Tier A (strict): demo 007199 007 (CLS), Rick 007 (HOM), Rick 027 (REV), Rick 030 (REV), GCF 003 (SKIP), GCF 017 (REV), GCF 019 (REV), GCF 023 (SKIP), GCF 027 (SKIP), GCF 028 (REV), GCF 041 (SKIP), GCF 045 (HOM), GCF 052 (REV), GCF 054 (REV), GCF 064 (SKIP).

## 4. Stored SMILES

There are **33** stored SMILES: **16 whole** and **17 with a wildcard atom**, counted on the parsed structure with RDKit (a SMILES is not searched for `*`). Of them, 22 belong to BGCs that are Tier A today (16 whole, 6 fragments) and 11 to BGCs the T204 rule already bypasses (all 11 fragments, `OC(=O)C[*]`), which a rerun of today's code would already drop.

Under the design (a SMILES only where the locus route is `A_ASSEMBLE`, question Q5), strict reading: **1 stays** (demo 007199 008 (fragment)) and **32 go** (16 whole, 16 fragments). Lenient reading: **3 stay** (demo 007199 008 (fragment), Rick 027 (whole), GCF 019 (whole)) and 30 go. The one that stays under both readings is a fragment: demo BGC_008's chain ends in a CT module, which RAIChU draws as a wildcard atom.

Removed SMILES by new route (strict):

| New route | Kind | SMILES removed |
| :-- | :-- | --: |
| `A_PARTIAL` | fragment | 1 |
| `A_PARTIAL` | whole | 12 |
| `B_CLASS` | whole | 1 |
| `B_HOMOLOGY` | fragment | 11 |
| `REVIEW` | fragment | 4 |
| `REVIEW` | whole | 3 |

- **The 13 NRPS-like SMILES**: 13 BGCs (demo 007199 003, demo 007199 006, Rick 010, Rick 025, Rick 028, Rick 034, GCF 010, GCF 022, GCF 024, GCF 025, GCF 039, GCF 042, GCF 050); 12 whole one-residue structures and 1 fragment. All go (D12).
- Demo BGC_007's stored SMILES (a 3-residue peptide, whole) goes because its locus is `B_CLASS` (question Q5): its MIBiG top hit is sesterfisherol (terpene, 100 %).
- Under alternative (b) of Q5 (RAIChU per `A_ASSEMBLE` core, SMILES kept at core level) that structure would stay as a core-level value, and so would those of Rick BGC_027 and GCF BGC_019 in the strict reading, where each has an `A_ASSEMBLE` core beside an unmapped one.

## 5. NRPS loci with more than one A-T module (G1 to G6)

Five NRPS loci have two or more A-T modules by at least one source, and a sixth (BGC_054) is an NRPS/NRPS-like disagreement with one module. "AS" is the antiSMASH `aSModule` count of A-T modules, "FB" the FunBGCeX count of adjacent `A`,`T` tokens. All G5 checks use the stored A-domain calls; G2 is `not_assessed` for all (D16); G3 has no list yet.

| BGC | NRPS proteins (FunBGCeX order) | A-T modules AS / FB | G1 | G3 evidence (names only) | G4 | G5 | G6 (CoreFinder) | Core route | Locus route (strict / lenient) |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| demo 007199 BGC_007 | `AFUA_6G09610` C-A-T-E; `AFUA_6G09660` A-T-C-A-T-C-T | 3 / 3 | pass | MIBiG BGC0002162.3 sesterfisherol (terpene, 100 %); FBGC00341 | `False` | 3 of 3 called (antiSMASH) | no vote | `A_ASSEMBLE` | `B_CLASS` (a terpene synthase core, D5) / `B_CLASS` |
| demo 007199 BGC_008 | `AFUA_6G12050` A-T-CT; `AFUA_6G12080` A-T-C-A-T-E-C-A-T-CT | 4 / 4 | pass | MIBiG BGC0000355.5 fumiquinazoline A/C/D (NRPS type I, 100 %); FBGC00343 | `False` | 4 of 4 | no vote | `A_ASSEMBLE` | `A_ASSEMBLE` / `A_ASSEMBLE` (stored SMILES is a fragment, CT) |
| Rick BGC_027 | `RICKED_008325` A-T-C-A-T-C-A-T-C-A-T-C-T-C-T-CT | 4 / 4 | pass | `mibig_top_hit` holds FunBGCs FBGC00372 "triacetylfusarinine C/hydroxyferricrocin", 50.9 % (a pre-T134 report); no MIBiG accession | `False` | 4 of 4 (3 antiSMASH, 1 Stachelhaus-NN) | no CoreFinder | `A_ASSEMBLE` core; antiSMASH also names `NRP-metallophore` (unmapped) on it and on `RICKED_008327` | `REVIEW` (provisional) / `A_ASSEMBLE` |
| GCF BGC_019 | `A1O5_02287` A-T-C-A-T-C-T-C-A-T-C-T-C-T-CT | 3 / 3 | pass | no MIBiG hit; FunBGCs FBGC00372, 53.1 % | `False` | 3 of 3 | `NRP`, consistent | `A_ASSEMBLE` core; same `NRP-metallophore` | `REVIEW` (provisional) / `A_ASSEMBLE` |
| GCF BGC_052 | `A1O5_12947` A-T-C-A-T-CT | **1 / 2** | **fail: sources disagree** | MIBiG BGC0002710.2 metachelin / dimerumic acid, 25 %; FBGC00374 (same name as above), 52.5 % | `False` | 1 of 1 | `NRP`, consistent | `REVIEW` | `REVIEW` / `REVIEW` |
| GCF BGC_054 | `A1O5_11141`: FunBGCeX `NRPS-like` A-T-R, f-BGM `NRPS` | no region / 1 | fail: 1 module, tools disagree | none | no region | **0 of 1** (Stachelhaus-NN found nothing) | `NRP`, consistent | `REVIEW` (Q1) | `REVIEW` (provisional) / `A_PARTIAL` |

What the table shows:

1. **D7 resolves a disagreement the card's wording would create.** Counted as "complete C-A-T" (what the reference card says), demo BGC_007 has 1 (antiSMASH) against 2 (FunBGCeX); counted as A-T modules with the initiation module included (D7) both give 3. antiSMASH flags the initiation module of each protein as a *starter* and D7 counts it (on `AFUA_6G09610` antiSMASH finds no condensation domain and calls its module a starter, where FunBGCeX writes `C-A-T-E`; either way the module has an A and a T domain).
2. **GCF BGC_052 is the only real G1 disagreement.** FunBGCeX reads `A-T-C-A-T-CT` as two A-T modules; antiSMASH finds a starter `[AMP-binding, PP-binding]` and an *incomplete* `[Condensation_DCL, PP-binding]` (no second A domain).
3. **G3 cannot see three of the five groups.** Rickiella BGC_027, GCF BGC_019 and BGC_052 carry a siderophore-like hit through FunBGCs (the metabolite name "triacetylfusarinine C/hydroxyferricrocin"; one A domain is called `Orn` in BGC_027 and BGC_019 and `Z-ahmohOrn` in BGC_052), which D9's list of MIBiG accessions does not read. As decided, all three pass G3 with `iterative_risk = unknown`; the two that reach `A_ASSEMBLE` in the lenient reading (BGC_027, BGC_019) are siderophore synthetases by that hit, and D9 names "ferricrocin-type siderophore synthetases" as candidates for the iterative list. This is question Q6.
4. **GliP-like architecture.** `AFUA_6G09660` reads `A-T-C-A-T-C-T`, the order of the gliotoxin dipeptide synthetase GliP (`A1-T1-C1-A2-T2-C2-T3`, PMID 17154540), a collinear dipeptide synthetase with two A-T modules: D7 passes it, the card's "two complete C-A-T" would not.

## 6. Other consequences

- **`SKIP`: 34 BGCs.** All in `GCF_000585535.1`. 23 carry a SMIPS anchor (24 anchors: 22 `trans-AT`, 1 `KS-only`, 1 `PKS`), 11 are f-BGM `Other` loci with only a CoreFinder vote. Five were Tier A today through a CoreFinder class that replaced `Other` (`consolidation/etl.py:1544`): GCF BGC_003, 023, 027, 041, 064 (the D10 case). If SMIPS anchors were routing sources (Q3) the 23 would not be `SKIP`. Nine `SKIP` loci have a CoreFinder class other than `Other` (5 `Terpene`, 3 `Polyketide`, 1 `NRP`): the vote is recorded as a note and routes nothing.
- **CoreFinder conflicts on routed loci (G6, a flag).** Four firm routes carry a CoreFinder class that contradicts their core: GCF BGC_025 and 050 (NRPS-like against `Terpene`), BGC_038 (HR-PKS against `Terpene`) and BGC_045 (T3PKS against `Terpene`). Four provisional ones (GCF BGC_007, 017, 028, 049) conflict only because an unmapped label is not counted as a core of that family. No `A_ASSEMBLE` candidate has a conflict.
- **`hint_smiles` (D15).** antiSMASH made a `region_predictions` entry for **37** of the 116 BGCs: 12 hold at least one whole SMILES, 25 only a wildcard fragment (for example `C([*])C(-O)` for an HR-PKS, `NC([*])C(=O)O` for an NRPS-like with an unknown substrate). By route (strict): 13 `A_PARTIAL`, 13 `B_HOMOLOGY`, 8 `REVIEW`, 2 `B_CLASS`, 1 `A_ASSEMBLE`.
- **Analog hit (D4).** Of the 37 BGCs on a `B_*` route (strict), **9** carry an analog hit in their stored report: MIBiG accession for 4 (demo BGC_007 sesterfisherol 100 %; Rick BGC_002 clavaric acid 100 %; GCF BGC_004 squalestatin S1 40 %; GCF BGC_012 1,3,6,8-tetrahydroxynaphthalene synthase 100 %), FunBGCs only for 5 (GCF BGC_035, 038, 045 and, from an older report that keeps the FunBGCs entry in `mibig_top_hit`, Rick BGC_015 and 017); the other 28 have none in the stored report (KnownClusterBlast keeps only hits above 45 % identity and 40 % query coverage). A `B_CLASS` route carries the hit too, so a PKS-plus-terpene locus that reads "Class only" keeps its closest reference.
- **`contig_edge` (G4).** 61 BGCs have an antiSMASH region (57 `False`, 4 `True`: Rick BGC_003, 018, 026, 032, all HR-PKS and `B_HOMOLOGY` already); 55 have none, so G4 could not be assessed for them (no NRPS group with 2 or more modules is among those 55).
- **Integrity (G2, PKS).** Recorded, not gating. Only PKS cores have antiSMASH active-site checks.

## 7. The labels this depends on

The labels that occur in the 116 BGCs, with the number of BGCs that hold them and the working class used above. The approved mapping replaces this reading.

| Tool | Label | BGCs | Working class | Kind |
| :-- | :-- | --: | :-- | :-- |
| FunBGCeX | `NRPS-like` | 14 | NRPS_LIKE | named by the reference card's table |
| FunBGCeX | `HR-PKS` | 12 | PKS_HR | named by the reference card's table |
| FunBGCeX | `PT (UbiA)` | 7 | (unmapped) | **not named: unmapped** |
| FunBGCeX | `RiPP PP` | 6 | RIPP_FUNGAL | same-name inference |
| FunBGCeX | `TC (SHC/OSC)` | 6 | TERPENE_SYNTHASE | named by the reference card's table |
| FunBGCeX | `NRPS` | 5 | NRPS | named by the reference card's table |
| FunBGCeX | `TC (Tri5)` | 5 | TERPENE_SYNTHASE | named by the reference card's table |
| FunBGCeX | `PPPS` | 4 | (unmapped) | **not named: unmapped** |
| FunBGCeX | `ICS` | 3 | ICS | same-name inference |
| FunBGCeX | `NR-PKS` | 3 | PKS_NR | named by the reference card's table |
| FunBGCeX | `TC (Pyr4)` | 3 | TERPENE_SYNTHASE | named by the reference card's table |
| FunBGCeX | `PKS-like` | 2 | (unmapped) | **not named: unmapped** |
| FunBGCeX | `TC (Class1)` | 2 | TERPENE_SYNTHASE | named by the reference card's table |
| FunBGCeX | `PEPM` | 1 | (unmapped) | **not named: unmapped** |
| FunBGCeX | `PKS-NRPS` | 1 | PKS_NRPS_FUSED | named by the reference card's table |
| FunBGCeX | `PT (DMATS)` | 1 | INDOLE_DMATS | named by the reference card's table |
| FunBGCeX | `T3PKS` | 1 | PKS_T3 | same-name inference |
| FunBGCeX | `TC (AstC)` | 1 | TERPENE_SYNTHASE | named by the reference card's table |
| FunBGCeX | `TC (PbcA)` | 1 | TERPENE_SYNTHASE | named by the reference card's table |
| FunBGCeX | `chimeric TS` | 1 | TERPENE_SYNTHASE | same-name inference |
| antiSMASH rule | `terpene` | 19 | TERPENE_SYNTHASE | named by the reference card's table |
| antiSMASH rule | `T1PKS` | 17 | PKS_T1_UNRESOLVED | named by the reference card's table |
| antiSMASH rule | `NRPS-like` | 13 | NRPS_LIKE | named by the reference card's table |
| antiSMASH rule | `NRPS` | 6 | NRPS | named by the reference card's table |
| antiSMASH rule | `terpene-precursor` | 5 | (unmapped) | **not named: unmapped** |
| antiSMASH rule | `betalactone` | 4 | (unmapped) | **not named: unmapped** |
| antiSMASH rule | `NRP-metallophore` | 2 | (unmapped) | **not named: unmapped** |
| antiSMASH rule | `T3PKS` | 1 | PKS_T3 | named by the reference card's table |
| antiSMASH rule | `indole` | 1 | INDOLE_DMATS | named by the reference card's table |
| antiSMASH rule | `isocyanide-nrp` | 1 | (unmapped) | **not named: unmapped** |
| f-BGM | `NRPS` | 4 | NRPS | same-name inference |
| f-BGM | `PKS` | 3 | PKS_T1_UNRESOLVED | same-name inference |
| f-BGM | `PT` | 1 | (unmapped) | **not named: unmapped** |
| f-BGM | `TC` | 1 | TERPENE_SYNTHASE | same-name inference |
| icsbgc | `ICS anchor` | 4 | ICS | same-name inference |

What makes a BGC provisional (a BGC can have more than one cause):

| Cause | BGCs |
| :-- | --: |
| mapping: FunBGCeX:PT (UbiA) | 7 |
| inferred label: FunBGCeX:RiPP PP | 6 |
| mapping: FunBGCeX:PPPS, antiSMASH:terpene-precursor | 4 |
| mapping: antiSMASH:betalactone | 4 |
| inferred label: FunBGCeX:ICS, icsbgc:ICS anchor | 2 |
| mapping: FunBGCeX:PKS-like | 2 |
| mapping: antiSMASH:NRP-metallophore | 2 |
| G4 not assessable (no antiSMASH region) | 1 |
| inferred label: icsbgc:ICS anchor | 1 |
| mapping: FunBGCeX:NRPS-like, f-BGM:NRPS | 1 |
| mapping: FunBGCeX:PEPM | 1 |
| mapping: antiSMASH:isocyanide-nrp | 1 |
| mapping: antiSMASH:terpene-precursor | 1 |
| mapping: f-BGM:PT | 1 |

The antiSMASH rows are the rules that nominated a protein in the region GenBank; the FunBGCeX rows are per-protein classes inside a BGC span (a class can lie outside the BGCs that FunBGCeX's own `allBGCs.csv` delimits, which is why `PPPS` appears in 4 BGCs here and in one of the `allBGCs.csv` strings).

## 8. Per BGC

Legend. **Today**: `A` = Tier A (collinear, run), `A (RiPP)` = the RiPP branch, `Byp` = Bypassed by class, `Byp (T204)` = bypassed by the iterative-PKS raw-class rule. **Labels read**: `aS` antiSMASH rule products, `FB` FunBGCeX (`allBGCs.csv` string), `fB` f-BGM, then the Step 1 tools that are not routing sources (SMIPS anchors, CoreFinder `CF`, `icsbgc`). **Cores**: `class:route` per protein, `?label:REV` an unmapped label, `disagree(...)` two tools in different classes; routes `ASM` = `A_ASSEMBLE`, `PART` = `A_PARTIAL`, `HOM` = `B_HOMOLOGY`, `CLS` = `B_CLASS`, `REV` = `REVIEW`, `SKIP`, `tail` = tailoring (excluded). **Route**: the strict reading, bold; `(mixed)` when the cores' routes differ. **Unmapped ignored**: the lenient reading.

### demo NC_007199.1 (9 BGCs)

| BGC | Today | Labels read | Cores (class:route) | Route | Unmapped ignored | Basis | Stored SMILES → design |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 001 | Byp | aS terpene · FB TC (Pyr4) · fB - | terpene:CLS | **CLS** | CLS | firm | none |
| 002 | A (RiPP) | aS - · FB RiPP PP · fB - | RiPP:PART | **PART** | PART | provisional: inferred label: FunBGCeX:RiPP PP | none |
| 003 | A | aS NRPS-like · FB NRPS-like · fB - · SMIPS NRPS-like* | NRPS-like:PART | **PART** | PART | firm | whole → removed |
| 004 | Byp | aS - · FB TC (SHC/OSC) · fB - | terpene:CLS | **CLS** | CLS | firm | none |
| 005 | Byp | aS - · FB PT (UbiA) · fB - · SMIPS DMATS | ?PT (UbiA):REV | **REV** | SKIP | provisional: mapping: FunBGCeX:PT (UbiA) | none |
| 006 | A | aS NRPS-like · FB NRPS-like · fB - · SMIPS NRPS-like* | NRPS-like:PART | **PART** | PART | firm | whole → removed |
| 007 | A | aS NRPS, terpene · FB NRPS / NRPS, chimeric TS · fB NRPS / Other · SMIPS NRPS | NRPS:ASM; NRPS:ASM; terpene:CLS | **CLS** (mixed) | CLS | firm | whole → removed |
| 008 | A | aS NRPS · FB NRPS, NRPS · fB - · SMIPS NRPS | NRPS:ASM; NRPS:ASM | **ASM** | ASM | firm | fragment → kept |
| 009 | Byp (T204) | aS T1PKS, terpene · FB HR-PKS, TC (Pyr4), PT (UbiA) · fB PKS, TC · SMIPS DMATS/PKS/trans-AT | HR-PKS:HOM; terpene:CLS; ?PT (UbiA):REV | **REV** (mixed) | CLS | provisional: mapping: FunBGCeX:PT (UbiA) | fragment → removed |

### demo NC_007198.1 (1 BGC)

| BGC | Today | Labels read | Cores (class:route) | Route | Unmapped ignored | Basis | Stored SMILES → design |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 001 | Byp | aS - · FB - · fB - · icsbgc | ICS:CLS | **CLS** | CLS | provisional: inferred label: icsbgc:ICS anchor | none |

### Rickiella_edulis (39 BGCs)

| BGC | Today | Labels read | Cores (class:route) | Route | Unmapped ignored | Basis | Stored SMILES → design |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 001 | Byp | aS - · FB TC (SHC/OSC) · fB - | terpene:CLS | **CLS** | CLS | firm | none |
| 002 | Byp | aS terpene · FB TC (SHC/OSC) · fB - | terpene:CLS | **CLS** | CLS | firm | none |
| 003 | Byp (T204) | aS T1PKS · FB HR-PKS, PKS-like · fB - | T1PKS:HOM; ?PKS-like:REV; HR-PKS:HOM | **REV** (mixed) | HOM | provisional: mapping: FunBGCeX:PKS-like | none |
| 004 | Byp | aS terpene · FB - · fB - | terpene:CLS | **CLS** | CLS | firm | none |
| 005 | Byp | aS terpene · FB - · fB - | terpene:CLS | **CLS** | CLS | firm | none |
| 006 | Byp (T204) | aS terpene, T1PKS · FB NR-PKS, TC (PbcA) · fB - | terpene:CLS; NR-PKS:HOM | **CLS** (mixed) | CLS | firm | none |
| 007 | A | aS NRPS, T1PKS · FB PKS-NRPS · fB - | PKS-NRPS:HOM | **HOM** | HOM | firm | fragment → removed |
| 008 | Byp | aS terpene-precursor · FB - · fB - | ?PPPS:REV; ?terpene-precursor:REV | **REV** | SKIP | provisional: mapping: FunBGCeX:PPPS, antiSMASH:terpene-precursor | none |
| 009 | A | aS NRPS-like · FB NRPS-like · fB - | NRPS-like:PART | **PART** | PART | firm | none |
| 010 | A | aS NRPS-like · FB NRPS-like · fB - | NRPS-like:PART | **PART** | PART | firm | whole → removed |
| 011 | Byp | aS terpene · FB TC (Tri5) · fB - | terpene:CLS | **CLS** | CLS | firm | none |
| 012 | Byp | aS terpene · FB TC (Class1) · fB - | terpene:CLS | **CLS** | CLS | firm | none |
| 013 | Byp | aS - · FB PT (UbiA) · fB - | ?PT (UbiA):REV | **REV** | SKIP | provisional: mapping: FunBGCeX:PT (UbiA) | none |
| 014 | Byp (T204) | aS T1PKS · FB HR-PKS, RiPP PP · fB - | RiPP:PART; HR-PKS:HOM | **HOM** (mixed) | HOM | provisional: inferred label: FunBGCeX:RiPP PP | fragment → removed |
| 015 | Byp | aS terpene · FB TC (Pyr4) · fB - | terpene:CLS | **CLS** | CLS | firm | none |
| 016 | Byp (T204) | aS T1PKS · FB HR-PKS · fB - | HR-PKS:HOM | **HOM** | HOM | firm | fragment → removed |
| 017 | Byp | aS terpene · FB TC (Class1) · fB - | terpene:CLS | **CLS** | CLS | firm | none |
| 018 | Byp (T204) | aS T1PKS · FB HR-PKS · fB - | HR-PKS:HOM | **HOM** | HOM | firm | fragment → removed |
| 019 | Byp (T204) | aS T1PKS · FB HR-PKS · fB - | HR-PKS:HOM | **HOM** | HOM | firm | fragment → removed |
| 020 | Byp (T204) | aS T1PKS · FB HR-PKS · fB - | HR-PKS:HOM | **HOM** | HOM | firm | fragment → removed |
| 021 | Byp | aS terpene · FB TC (Tri5) · fB - | terpene:CLS | **CLS** | CLS | firm | none |
| 022 | Byp (T204) | aS T1PKS · FB HR-PKS · fB - | HR-PKS:HOM | **HOM** | HOM | firm | none |
| 023 | Byp | aS terpene-precursor · FB - · fB - | ?PPPS:REV; ?terpene-precursor:REV | **REV** | SKIP | provisional: mapping: FunBGCeX:PPPS, antiSMASH:terpene-precursor | none |
| 024 | Byp (T204) | aS T1PKS · FB HR-PKS, HR-PKS · fB - | HR-PKS:HOM; HR-PKS:HOM | **HOM** | HOM | firm | fragment → removed |
| 025 | A | aS NRPS-like · FB NRPS-like · fB - | NRPS-like:PART | **PART** | PART | firm | whole → removed |
| 026 | Byp (T204) | aS T1PKS · FB HR-PKS · fB - | HR-PKS:HOM | **HOM** | HOM | firm | fragment → removed |
| 027 | A | aS NRP-metallophore, NRPS · FB NRPS · fB - | NRPS:ASM; ?NRP-metallophore:REV x2 | **REV** (mixed) | ASM | provisional: mapping: antiSMASH:NRP-metallophore | whole → removed (kept if the unmapped label is ignored) |
| 028 | A | aS NRPS-like · FB NRPS-like · fB - | NRPS-like:PART | **PART** | PART | firm | whole → removed |
| 029 | Byp | aS terpene · FB TC (Tri5) · fB - | terpene:CLS | **CLS** | CLS | firm | none |
| 030 | A | aS T1PKS · FB PKS-like · fB - | T1PKS:HOM; ?PKS-like:REV | **REV** (mixed) | HOM | provisional: mapping: FunBGCeX:PKS-like | fragment → removed |
| 031 | Byp | aS terpene-precursor · FB - · fB - | ?PPPS:REV; ?terpene-precursor:REV | **REV** | SKIP | provisional: mapping: FunBGCeX:PPPS, antiSMASH:terpene-precursor | none |
| 032 | Byp (T204) | aS T1PKS · FB HR-PKS · fB - | HR-PKS:HOM | **HOM** | HOM | firm | fragment → removed |
| 033 | Byp | aS terpene · FB TC (Tri5) · fB - | terpene:CLS | **CLS** | CLS | firm | none |
| 034 | A | aS - · FB NRPS-like · fB - | NRPS-like:PART | **PART** | PART | firm | fragment → removed |
| 035 | A (RiPP) | aS - · FB RiPP PP · fB - | RiPP:PART | **PART** | PART | provisional: inferred label: FunBGCeX:RiPP PP | none |
| 036 | Byp | aS - · FB PT (UbiA) · fB - | ?PT (UbiA):REV | **REV** | SKIP | provisional: mapping: FunBGCeX:PT (UbiA) | none |
| 037 | Byp | aS - · FB PT (UbiA) · fB - | ?PT (UbiA):REV | **REV** | SKIP | provisional: mapping: FunBGCeX:PT (UbiA) | none |
| 038 | Byp | aS - · FB ICS · fB - · icsbgc | ICS:CLS | **CLS** | CLS | provisional: inferred label: FunBGCeX:ICS, icsbgc:ICS anchor | none |
| 039 | Byp | aS - · FB TC (SHC/OSC) · fB - | terpene:CLS | **CLS** | CLS | firm | none |

### GCF_000585535.1 (67 BGCs)

| BGC | Today | Labels read | Cores (class:route) | Route | Unmapped ignored | Basis | Stored SMILES → design |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 001 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 002 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 003 | A | aS - · FB - · fB - · SMIPS KS-only, CF Polyketide | none | **SKIP** | SKIP | firm | none |
| 004 | Byp | aS terpene · FB - · fB - · CF Terpene | terpene:CLS | **CLS** | CLS | firm | none |
| 005 | Byp | aS - · FB PT (UbiA) · fB - · SMIPS DMATS, CF Other | ?PT (UbiA):REV | **REV** | SKIP | provisional: mapping: FunBGCeX:PT (UbiA) | none |
| 006 | A (RiPP) | aS - · FB RiPP PP · fB - · CF RiPP | RiPP:PART | **PART** | PART | provisional: inferred label: FunBGCeX:RiPP PP | none |
| 007 | Byp | aS terpene-precursor · FB - · fB - · CF Terpene | ?terpene-precursor:REV | **REV** | SKIP | provisional: mapping: antiSMASH:terpene-precursor | none |
| 008 | Byp | aS - · FB - · fB Other · CF Terpene | none | **SKIP** | SKIP | firm | none |
| 009 | Byp | aS - · FB - · fB Other · CF Terpene | none | **SKIP** | SKIP | firm | none |
| 010 | A | aS NRPS-like · FB NRPS-like · fB - · SMIPS NRPS-like*, CF NRP | NRPS-like:PART | **PART** | PART | firm | whole → removed |
| 011 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 012 | Byp (T204) | aS T1PKS · FB NR-PKS · fB PKS · SMIPS PKS, CF Polyketide | NR-PKS:HOM | **HOM** | HOM | firm | fragment → removed |
| 013 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 014 | Byp (T204) | aS T1PKS, indole, terpene · FB NR-PKS, TC (SHC/OSC), PT (DMATS) · fB PKS, PT · SMIPS DMATS/PKS, CF Polyketide | NR-PKS:HOM; DMATS:tail; ?PT:REV; terpene:CLS | **REV** (mixed) | CLS | provisional: mapping: f-BGM:PT | none |
| 015 | Byp | aS betalactone · FB - · fB - · CF Other | ?betalactone:REV x3 | **REV** | SKIP | provisional: mapping: antiSMASH:betalactone | none |
| 016 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 017 | A | aS betalactone · FB - · fB - · CF Polyketide | ?betalactone:REV x2 | **REV** | SKIP | provisional: mapping: antiSMASH:betalactone | none |
| 018 | Byp | aS - · FB - · fB Other · CF Terpene | none | **SKIP** | SKIP | firm | none |
| 019 | A | aS NRP-metallophore, NRPS · FB NRPS · fB NRPS · SMIPS NRPS, CF NRP | NRPS:ASM; ?NRP-metallophore:REV x2 | **REV** (mixed) | ASM | provisional: mapping: antiSMASH:NRP-metallophore | whole → removed (kept if the unmapped label is ignored) |
| 020 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 021 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 022 | A | aS NRPS-like · FB NRPS-like · fB - · SMIPS NRPS-like*, CF NRP | NRPS-like:PART | **PART** | PART | firm | whole → removed |
| 023 | A | aS - · FB - · fB Other · CF NRP | none | **SKIP** | SKIP | firm | none |
| 024 | A | aS NRPS-like · FB NRPS-like · fB - · SMIPS NRPS-like*/trans-AT, CF NRP | NRPS-like:PART | **PART** | PART | firm | whole → removed |
| 025 | A | aS NRPS-like · FB - · fB Other · CF Terpene | NRPS-like:PART | **PART** | PART | firm | whole → removed |
| 026 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 027 | A | aS - · FB - · fB - · SMIPS trans-AT, CF Polyketide | none | **SKIP** | SKIP | firm | none |
| 028 | A | aS isocyanide-nrp · FB ICS, NRPS-like · fB Other · icsbgc, SMIPS NRPS-like*, CF Terpene | ICS:CLS; NRPS-like:PART; ?isocyanide-nrp:REV | **REV** (mixed) | CLS | provisional: mapping: antiSMASH:isocyanide-nrp | whole → removed |
| 029 | Byp | aS - · FB PT (UbiA) · fB - · SMIPS DMATS, CF Other | ?PT (UbiA):REV | **REV** | SKIP | provisional: mapping: FunBGCeX:PT (UbiA) | none |
| 030 | Byp | aS - · FB - · fB Other · CF Other | none | **SKIP** | SKIP | firm | none |
| 031 | Byp | aS betalactone · FB - · fB - · CF Other | ?betalactone:REV x2 | **REV** | SKIP | provisional: mapping: antiSMASH:betalactone | none |
| 032 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 033 | Byp | aS betalactone · FB - · fB - · CF Other | ?betalactone:REV x2 | **REV** | SKIP | provisional: mapping: antiSMASH:betalactone | none |
| 034 | Byp | aS terpene · FB - · fB - · CF Other | terpene:CLS | **CLS** | CLS | firm | none |
| 035 | Byp | aS terpene · FB TC (Tri5) · fB - · CF Terpene | terpene:CLS | **CLS** | CLS | firm | none |
| 036 | Byp | aS - · FB - · fB Other · CF Other | none | **SKIP** | SKIP | firm | none |
| 037 | Byp | aS - · FB PEPM · fB - · CF Other | ?PEPM:REV | **REV** | SKIP | provisional: mapping: FunBGCeX:PEPM | none |
| 038 | Byp (T204) | aS T1PKS · FB HR-PKS · fB Other · SMIPS NRPS-PKS hybrid, CF Terpene | HR-PKS:HOM | **HOM** | HOM | firm | fragment → removed |
| 039 | A | aS NRPS-like · FB NRPS-like · fB - · SMIPS NRPS-like*, CF NRP | NRPS-like:PART | **PART** | PART | firm | whole → removed |
| 040 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 041 | A | aS - · FB - · fB Other · CF Polyketide | none | **SKIP** | SKIP | firm | none |
| 042 | A | aS NRPS-like · FB NRPS-like · fB - · SMIPS NRPS-like*, CF NRP | NRPS-like:PART | **PART** | PART | firm | whole → removed |
| 043 | A (RiPP) | aS - · FB RiPP PP · fB - · CF RiPP | RiPP:PART | **PART** | PART | provisional: inferred label: FunBGCeX:RiPP PP | none |
| 044 | Byp | aS - · FB - · fB Other · CF Other | none | **SKIP** | SKIP | firm | none |
| 045 | A | aS T3PKS · FB T3PKS · fB Other · CF Terpene | T3PKS:HOM | **HOM** | HOM | firm | none |
| 046 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 047 | Byp | aS terpene · FB TC (AstC) · fB - · CF Other | terpene:CLS | **CLS** | CLS | firm | none |
| 048 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 049 | Byp | aS terpene-precursor · FB PPPS · fB - · CF Terpene | ?PPPS:REV; ?terpene-precursor:REV | **REV** | SKIP | provisional: mapping: FunBGCeX:PPPS, antiSMASH:terpene-precursor | none |
| 050 | A | aS NRPS-like · FB - · fB Other · CF Terpene | NRPS-like:PART | **PART** | PART | firm | whole → removed |
| 051 | Byp | aS - · FB - · fB Other · CF Terpene | none | **SKIP** | SKIP | firm | none |
| 052 | A | aS NRPS · FB NRPS · fB NRPS · SMIPS NRPS, CF NRP | NRPS:REV | **REV** | REV | firm | fragment → removed |
| 053 | Byp | aS - · FB - · fB Other · CF Terpene | none | **SKIP** | SKIP | firm | none |
| 054 | A | aS - · FB NRPS-like · fB NRPS · SMIPS NRPS-like*, CF NRP | NRPS:REV; NRPS-like:PART; disagree(FunBGCeX:NRPS-like vs f-BGM:NRPS):REV | **REV** (mixed) | PART | provisional: mapping: FunBGCeX:NRPS-like, f-BGM:NRPS; G4 not assessable (no antiSMASH region) | fragment → removed |
| 055 | Byp | aS - · FB - · fB Other · CF Other | none | **SKIP** | SKIP | firm | none |
| 056 | Byp | aS - · FB ICS · fB - · icsbgc, CF Other | ICS:CLS | **CLS** | CLS | provisional: inferred label: FunBGCeX:ICS, icsbgc:ICS anchor | none |
| 057 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 058 | A (RiPP) | aS - · FB RiPP PP · fB - · CF RiPP | RiPP:PART | **PART** | PART | provisional: inferred label: FunBGCeX:RiPP PP | none |
| 059 | Byp | aS - · FB TC (SHC/OSC) · fB - · CF Other | terpene:CLS | **CLS** | CLS | firm | none |
| 060 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 061 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 062 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 063 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 064 | A | aS - · FB - · fB - · SMIPS PKS/trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 065 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 066 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |
| 067 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | SKIP | firm | none |

