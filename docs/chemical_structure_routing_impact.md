# Step 3 — Chemical Structure: impact of the structure routing on the 116 BGCs of this host

Appendix of [`chemical_structure_routing.md`](chemical_structure_routing.md). **Approved on 2026-10-08; recorded in shadow by T228** (the committed code, `funsuite chemical-structure` on the four samples: all 116 routes and the six mixed loci below were reproduced, no difference to explain; nothing acts on them yet). Recomputed on 2026-10-08 under the **approved** mapping ([`chemical_structure_routing_mapping.md`](chemical_structure_routing_mapping.md)) and the 29 answers of card T226, read-only, from reports that are already on disk; no tool was run and no result file was written. The earlier draft of this appendix read the labels the reference card does not name two ways ("strict" and "lenient"); that distinction is gone, because every label of antiSMASH 8.0.4, FunBGCeX 1.0.1 and f-BGM is now classified.

## 1. What was computed

**Input.** The 116 BGCs of four samples on the author's host: the demo `NC_007199.1` (9 BGCs) and `NC_007198.1` (1) under `~/funsuite-demo/results-full/`, and `Rickiella_edulis` (39) and `GCF_000585535.1` (67) under `results/` of the main checkout. Each has a consolidated report; 115 have a Chemical Structure report (the demo `NC_007198.1` BGC was never run through Chemical Structure). The stored Chemical Structure reports were written between 2026-09-30 and 2026-10-02, so they predate T204 (2026-10-07) and, for the demo and `Rickiella_edulis`, T113. "Today" below is therefore not the stored tier: it is the gate of `origin/main` 08f2f0b (`TractabilityGate.route_bgc`, including T204's rule) run on each consolidated report, which gives 35 Tier A and 81 Bypassed BGCs. The stored reports supply the SMILES and the A-domain calls.

**Evidence read** (D2): per BGC, the antiSMASH region GenBank of each antiSMASH prediction (per-CDS rule nominations in `gene_functions`, `aSModule`, the KS subtype, `contig_edge`), the FunBGCeX per-protein file `<genome>_analysis.csv` (rows whose `locus_tag` is a gene of the BGC or whose span lies inside it: `core` and `domain_organization`), f-BGM's `putative_core_enzyme`, CoreFinder's product class (a vote), and, for G3, the consolidated report's `mibig_top_hit` (accession, `synteny_genes`) and `funbgcs_similar_bgc`; for G5, the stored `a_domains`. The antiSMASH JSON `region_predictions` were read for the `hint_smiles` count. icsbgc's anchors were read only to say what they would have been (they route nothing, item 11).

**Rules applied.** The label-to-class table was **parsed from the approved mapping file** (103 antiSMASH rules, 32 FunBGCeX labels, 8 f-BGM labels) so the result is tied to the approved rows, and the routes of the classes are those of its canonical-class table. D5 (roll-up), D6 (NRPS gate failure), D7 (G1 = at least 2 A-T modules, antiSMASH when the region exists, else FunBGCeX, disagreement is `REVIEW`), D10 (votes), D11, D12, D14, D16 (G2 passes, not assessed), D17 (any call counts for G5) and the 29 answers of 2026-10-08: the union rule (1), the domain order decides NRPS against NRPS-like on one gene (2), the NRPS proteins of a locus are one group (3), G4 without a region is `REVIEW` (4), RAIChU runs only when the locus route is `A_ASSEMBLE` (5), G3 decides when another gate fails (6), the G3 procedure and lists (12 to 17: the routed core's own locus tag in the hit's `synteny_genes`, versions stripped, no similarity threshold; the `NRP-metallophore` label; the FunBGCs list G3b; IT-05 to IT-07 active, IT-08 to IT-10 inactive, IT-11 and IT-12 excluded), DMATS and the other non-scaffold classes (18, 20, 21), the bacterial-type rules to `REVIEW` (19, 27, 29), the new classes (22 to 25), the five loose-only rules to `SKIP` (26), a fungal RiPP needs a precursor ORF (28) and icsbgc nominates no core (11).

**Reproducibility.** The figures come from one-off read-only scratch scripts that are not committed. T228's shadow run recomputed this table with the committed code on the same four samples (`funsuite chemical-structure --skip-bgc-map` in `funsuite-raichu`): the recorded routes equal sections 2 and 10 for all 116 BGCs, mixed loci included (card T228, Outcome). Section 9 lists what this result depends on that is not implemented yet.

## 2. Counts

| Route | BGCs |
| :-- | --: |
| `A_ASSEMBLE` (ASM) | 1 |
| `A_PARTIAL` (PART) | 20 |
| `B_HOMOLOGY` (HOM) | 18 |
| `B_CLASS` (CLS) | 27 |
| `REVIEW` (REV) | 10 |
| `SKIP` (SKIP) | 40 |
| **Total** | **116** |

Per sample:

| Sample | BGCs | ASM | PART | HOM | CLS | REV | SKIP |
| :-- | --: | --: | --: | --: | --: | --: | --: |
| demo NC_007199.1 | 9 | 1 | 3 | 0 | 4 | 1 | 0 |
| demo NC_007198.1 | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| Rickiella_edulis | 39 | 0 | 6 | 13 | 14 | 3 | 3 |
| GCF_000585535.1 | 67 | 0 | 11 | 5 | 9 | 6 | 36 |

**Against today.** Today's gate on the consolidated reports, against the new route:

| Today \ new route | ASM | PART | HOM | CLS | REV | SKIP | Total |
| :-- | --: | --: | --: | --: | --: | --: | --: |
| Tier A | 1 | 20 | 6 | 2 | 1 | 5 | 35 |
| Bypassed | 0 | 0 | 12 | 25 | 9 | 35 | 81 |

The derived alias `tractability_tier` (Tier A = `A_ASSEMBLE` or `A_PARTIAL`) would give **21** Tier A BGCs, against 35 today. **14 Tier A BGCs leave Tier A** and **0 Bypassed BGCs become Tier A**. Mixed loci (the scaffold-forming cores have different routes): **6**. For comparison, the unapproved draft gave 1 / 19 / 13 / 24 / 25 / 34 (strict) and 3 / 20 / 15 / 27 / 1 / 50 (lenient) for `A_ASSEMBLE` / `A_PARTIAL` / `B_HOMOLOGY` / `B_CLASS` / `REVIEW` / `SKIP`.

Every one of the 116 routes is now **firm** with respect to the labels: no core has an unmapped label. Section 9 names the implementation details that the result still rests on.

## 3. The 35 BGCs that are Tier A today

Core abbreviations as in section 10 (`excl` = excluded from the roll-up).

| BGC | Today | New route | Stored SMILES | Cores (class:route) | Why it changes or stays |
| :-- | :-- | :-- | :-- | :-- | :-- |
| demo 007199 002 | RiPP branch | **PART** | none | RiPP:PART | RiPP: candidates only, no SMILES (D11); precursor ORF = FunBGCeX RiPP PP |
| demo 007199 003 | collinear | **PART** | whole | NRPS-like:PART | NRPS-like: building blocks only, no SMILES (D12) |
| demo 007199 006 | collinear | **PART** | whole | NRPS-like:PART | NRPS-like: building blocks only, no SMILES (D12) |
| demo 007199 007 | collinear | **CLS** (mixed) | whole | NRPS:ASM x2; terpene:CLS | a class-only core outranks the other cores of the locus (D5); G1 3/3 A-T modules (AS/FB), G3 no match (unknown), G4 no contig edge, G5 3/3 calls |
| demo 007199 008 | collinear | **ASM** | fragment | NRPS:ASM x2 | G1 4/4 A-T modules (AS/FB), G3 no match (unknown), G4 no contig edge, G5 4/4 calls |
| Rick 007 | collinear | **HOM** | fragment | PKS-NRPS:HOM | fused PKS-NRPS: B_HOMOLOGY (the NRPS module is an A_PARTIAL contribution) |
| Rick 009 | collinear | **PART** | none | NRPS-like:PART | NRPS-like: building blocks only, no SMILES (D12) |
| Rick 010 | collinear | **PART** | whole | NRPS-like:PART | NRPS-like: building blocks only, no SMILES (D12) |
| Rick 025 | collinear | **PART** | whole | NRPS-like:PART | NRPS-like: building blocks only, no SMILES (D12) |
| Rick 027 | collinear | **HOM** | whole | NRPS:HOM | G3: label:NRP-metallophore (iterative signature) |
| Rick 028 | collinear | **PART** | whole | NRPS-like:PART | NRPS-like: building blocks only, no SMILES (D12) |
| Rick 030 | collinear | **HOM** | fragment | T1PKS:HOM | fungal PKS: B_HOMOLOGY |
| Rick 034 | collinear | **PART** | fragment | NRPS-like:PART | NRPS-like: building blocks only, no SMILES (D12) |
| Rick 035 | RiPP branch | **PART** | none | RiPP:PART | RiPP: candidates only, no SMILES (D11); precursor ORF = FunBGCeX RiPP PP |
| GCF 003 | collinear | **SKIP** | none | none | no core from antiSMASH, FunBGCeX or f-BGM; a CoreFinder class no longer routes (D10) |
| GCF 006 | RiPP branch | **PART** | none | RiPP:PART | RiPP: candidates only, no SMILES (D11); precursor ORF = FunBGCeX RiPP PP |
| GCF 010 | collinear | **PART** | whole | NRPS-like:PART | NRPS-like: building blocks only, no SMILES (D12) |
| GCF 017 | collinear | **REV** | none | bact-type(betalactone):REV x2 | bacterial-type rule in a fungal genome: REVIEW; G6 flag: CoreFinder Polyketide has no counterpart |
| GCF 019 | collinear | **HOM** | whole | NRPS:HOM | G3: label:NRP-metallophore (iterative signature) |
| GCF 022 | collinear | **PART** | whole | NRPS-like:PART | NRPS-like: building blocks only, no SMILES (D12) |
| GCF 023 | collinear | **SKIP** | none | none | no core from antiSMASH, FunBGCeX or f-BGM; a CoreFinder class no longer routes (D10) |
| GCF 024 | collinear | **PART** | whole | NRPS-like:PART | NRPS-like: building blocks only, no SMILES (D12) |
| GCF 025 | collinear | **PART** | whole | NRPS-like:PART | NRPS-like: building blocks only, no SMILES (D12); G6 flag: CoreFinder Terpene has no counterpart |
| GCF 027 | collinear | **SKIP** | none | none | no core from antiSMASH, FunBGCeX or f-BGM; a CoreFinder class no longer routes (D10) |
| GCF 028 | collinear | **CLS** (mixed) | whole | ICS:CLS; NRPS-like:PART | a class-only core outranks the other cores of the locus (D5); G6 flag: CoreFinder Terpene has no counterpart |
| GCF 039 | collinear | **PART** | whole | NRPS-like:PART | NRPS-like: building blocks only, no SMILES (D12) |
| GCF 041 | collinear | **SKIP** | none | none | no core from antiSMASH, FunBGCeX or f-BGM; a CoreFinder class no longer routes (D10) |
| GCF 042 | collinear | **PART** | whole | NRPS-like:PART | NRPS-like: building blocks only, no SMILES (D12) |
| GCF 043 | RiPP branch | **PART** | none | RiPP:PART | RiPP: candidates only, no SMILES (D11); precursor ORF = FunBGCeX RiPP PP |
| GCF 045 | collinear | **HOM** | none | T3PKS:HOM | fungal PKS: B_HOMOLOGY; G6 flag: CoreFinder Terpene has no counterpart |
| GCF 050 | collinear | **PART** | whole | NRPS-like:PART | NRPS-like: building blocks only, no SMILES (D12); G6 flag: CoreFinder Terpene has no counterpart |
| GCF 052 | collinear | **HOM** | fragment | NRPS:HOM | G3: funbgcs:FBGC00374 (iterative signature); also recorded: module_count_sources_disagree |
| GCF 054 | collinear | **PART** | fragment | NRPS-like:PART | NRPS-like: building blocks only, no SMILES (D12); tool_disagreement (FunBGCeX NRPS-like A-T-R against f-BGM NRPS): the domain order decides |
| GCF 058 | RiPP branch | **PART** | none | RiPP:PART | RiPP: candidates only, no SMILES (D11); precursor ORF = FunBGCeX RiPP PP |
| GCF 064 | collinear | **SKIP** | none | none | no core from antiSMASH, FunBGCeX or f-BGM; a CoreFinder class no longer routes (D10) |

The 14 that leave Tier A: demo 007199 007, Rick 007, Rick 027, Rick 030, GCF 003, GCF 017, GCF 019, GCF 023, GCF 027, GCF 028, GCF 041, GCF 045, GCF 052, GCF 064. By new route: 5 `SKIP` (GCF 003, GCF 023, GCF 027, GCF 041, GCF 064: the five that were Tier A only through a CoreFinder class that replaced `Other`, `consolidation/etl.py:1544`, decision D10), 6 `B_HOMOLOGY` (Rick 007, Rick 027, Rick 030, GCF 019, GCF 045, GCF 052), 2 `B_CLASS` (demo 007199 007, GCF 028) and 1 `REVIEW` (GCF 017, two betalactone cores). No Bypassed BGC becomes Tier A.

## 4. The BGCs whose route changes from today

Today the gate has two states, so every BGC "changes" in vocabulary; the rows below are the ones where something observable changes.

| Change | BGCs | Ids |
| :-- | --: | :-- |
| Leaves Tier A (the alias goes from Tier A to Bypassed) | 14 | demo 007199 007, Rick 007, Rick 027, Rick 030, GCF 003, GCF 017, GCF 019, GCF 023, GCF 027, GCF 028, GCF 041, GCF 045, GCF 052, GCF 064 |
| Stays Tier A by the alias but is now `A_PARTIAL` (RiPP or NRPS-like: building blocks, no SMILES) | 20 | demo 007199 002, demo 007199 003, demo 007199 006, Rick 009, Rick 010, Rick 025, Rick 028, Rick 034, Rick 035, GCF 006, GCF 010, GCF 022, GCF 024, GCF 025, GCF 039, GCF 042, GCF 043, GCF 050, GCF 054, GCF 058 |
| Stays `A_ASSEMBLE` | 1 | demo 007199 008 |
| Bypassed today, now `REVIEW` (a lone tailoring prenyltransferase `PT (UbiA)` or a lone bacterial-type `betalactone` rule: a reason where there was only "bypassed") | 9 | demo 007199 005, Rick 013, Rick 036, Rick 037, GCF 005, GCF 015, GCF 029, GCF 031, GCF 033 |
| Bypassed today, now `SKIP` | 35 | 31 in `GCF_000585535.1` (no routing-tool core, or an f-BGM `Other` only, or a prenyl diphosphate synthase only: GCF 007, 049), Rick 008, 023 and 031 (a prenyl diphosphate synthase only) and demo 007198 001 (icsbgc only) |
| Bypassed today, now `B_HOMOLOGY` or `B_CLASS` (the alias is unchanged; the record gains a class and a reason) | 37 | see section 10 |

## 5. Stored SMILES

There are **33** stored SMILES: **16 whole** and **17 with a wildcard atom**, counted on the parsed structure with RDKit (a SMILES is not searched for `*`). Of them, 22 belong to BGCs that are Tier A today (16 whole, 6 fragments) and 11 to BGCs the T204 rule already bypasses (all 11 fragments, `OC(=O)C[*]`), which a rerun of today's code would already drop.

Under the design (a SMILES only where the **locus** route is `A_ASSEMBLE`, item 5): **1 stays as a record that holds a SMILES** (demo 007199 008; the stored one is a fragment, flagged as T113 requires) and **32 go** (16 whole, 16 fragments). **No stored whole SMILES survives on any route.** *Correction (T234, T238):* the first version of this appendix said the fragment's wildcard atom was its trailing CT module; it is the module of antiSMASH's `4clBza` call (`AFUA_6G12080_AMP-binding.1`), a substrate RAIChU cannot draw, and RAIChU draws a module with no A domain (the C-terminal one) without a wildcard atom. Since T238 (decision D19) the headline uses the first call RAIChU can draw for that module, Stachelhaus-NN's `Ala`, so the SMILES BGC_008 now holds is a *new*, whole cyclic tetrapeptide (section 13).

Removed SMILES by new route:

| New route | Kind | SMILES removed |
| :-- | :-- | --: |
| `A_PARTIAL` | fragment | 2 |
| `A_PARTIAL` | whole | 12 |
| `B_CLASS` | fragment | 1 |
| `B_CLASS` | whole | 2 |
| `B_HOMOLOGY` | fragment | 13 |
| `B_HOMOLOGY` | whole | 2 |

- **The 14 NRPS-like SMILES** (12 whole one-residue structures, 2 fragments): demo 007199 003, demo 007199 006, Rick 010, Rick 025, Rick 028, Rick 034, GCF 010, GCF 022, GCF 024, GCF 025, GCF 039, GCF 042, GCF 050, GCF 054. All go (D12). The unapproved draft counted 13: GCF 054 (a one-module NRPS-like gene that f-BGM calls NRPS) was `REVIEW` there and is `A_PARTIAL` now (item 2).
- **The two whole siderophore structures** that the lenient draft kept (Rick 027 and GCF 019) go: both are iterative-risk NRPS by the `NRP-metallophore` label and take `B_HOMOLOGY`.
- Demo 007199 007's stored SMILES (a 3-residue peptide, whole) goes because its locus is `B_CLASS` (item 5): its MIBiG top hit is sesterfisherol (terpene, 100 %).

## 6. NRPS loci with more than one A-T module (G1 to G6)

Five NRPS loci have two or more A-T modules by at least one source, and a sixth (GCF BGC_054) is an NRPS/NRPS-like disagreement on one gene with one module. "AS" is the antiSMASH `aSModule` count of A-T modules, "FB" the FunBGCeX count of adjacent `A`,`T` tokens. All G5 checks use the stored A-domain calls; G2 is `not_assessed` for all (D16).

| BGC | NRPS proteins (FunBGCeX order) | A-T modules AS / FB | G1 | G3 (lists, label) | G4 | G5 | G6 (CoreFinder) | Core route | Locus route |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| demo 007199 007 (BGC_007) | `AFUA_6G09610` C-A-T-E; `AFUA_6G09660` A-T-C-A-T-C-T | 3 / 3 | pass | no match: top hit BGC0002162 (sesterfisherol, terpene; not on the list, NRPS genes not among its synteny genes); FBGC00341 not in G3b; no label | `False` | 3 of 3 called (antiSMASH) | no vote | `A_ASSEMBLE` | `B_CLASS` (a terpene synthase core, D5): mixed, no engine runs (item 5) |
| demo 007199 008 (BGC_008) | `AFUA_6G12050` A-T-CT; `AFUA_6G12080` A-T-C-A-T-E-C-A-T-CT | 4 / 4 | pass | no match: top hit BGC0000355 (fumiquinazoline, collinear; not on the list); FBGC00343 not in G3b; no label | `False` | 4 of 4 | no vote | `A_ASSEMBLE` | `A_ASSEMBLE` (the stored SMILES is a flagged fragment because of antiSMASH's `4clBza` call on `AFUA_6G12080_AMP-binding.1`; since T238 the headline is whole, section 13) |
| Rick 027 (BGC_027) | `RICKED_008325` A-T-C-A-T-C-A-T-C-A-T-C-T-C-T-CT | 4 / 4 | pass | **fails by label**: antiSMASH `NRP-metallophore` on the region (`RICKED_008327` is the siderophore enzyme of the same rule, a component and not a core); `mibig_top_hit` of this older report holds FBGC00372 (SidA only, not in G3b) | `False` | 4 of 4 (3 antiSMASH, 1 Stachelhaus-NN) | no CoreFinder | `B_HOMOLOGY` | `B_HOMOLOGY` |
| GCF 019 (BGC_019) | `A1O5_02287` A-T-C-A-T-C-T-C-A-T-C-T-C-T-CT | 3 / 3 | pass | **fails by label**: `NRP-metallophore` (component `A1O5_02288`); no MIBiG hit; FunBGCs FBGC00372 (SidA only, not in G3b) | `False` | 3 of 3 | `NRP`, consistent | `B_HOMOLOGY` | `B_HOMOLOGY` |
| GCF 052 (BGC_052) | `A1O5_12947` A-T-C-A-T-CT | **1 / 2** | fail: sources disagree (recorded) | **fails by the FunBGCs list**: Similar BGC FBGC00374 (SidD, 52.5 %) is in G3b. The MIBiG top hit BGC0002710 (metachelin, 25 %) is an active accession of G3a but the NRPS gene is not among the hit's synteny genes (`A1O5_12943`, `A1O5_12946`), so the MIBiG list alone does not match | `False` | 1 of 1 | `NRP`, consistent | `B_HOMOLOGY` (G3 decides, item 6; `module_count_sources_disagree` recorded) | `B_HOMOLOGY` |
| GCF 054 (BGC_054) | `A1O5_11141`: FunBGCeX `NRPS-like` A-T-R, f-BGM `NRPS` | no region / 1 | not an NRPS_MODULAR candidate | not applicable | no region (not gated: `A_PARTIAL`) | 0 of 1 (Stachelhaus-NN found nothing) | `NRP`, consistent | `A_PARTIAL` (the domain order decides, item 2; `tool_disagreement` flag) | `A_PARTIAL` |

What the table shows:

1. **Demo BGC_008 is the only genuine `A_ASSEMBLE`.** Fumiquinazoline is collinear (3 modules over 2 genes in MIBiG), no list entry matches and antiSMASH's `4clBza` call on its second A domain (a substrate RAIChU cannot draw) makes the stored structure a flagged fragment; since T238 the headline takes the first call RAIChU can draw for that domain and is whole (section 13).
2. **GCF BGC_052 is caught by the FunBGCs list, not by the MIBiG list.** Its MIBiG top hit BGC0002710 is an active entry (IT-06) at 25 % cluster similarity, but the NRPS gene is not one of the hit's synteny genes (`core_gene_hits` 0), and a cluster-similarity threshold would have missed it (the real similarities are 12, 25, 33, 40 or 100). Its NRPS is 63.0 % identical over 99.8 % of its length to SidD (fusarinine C synthetase, shown iterative), whose FunBGCs id FBGC00374 is in G3b and is the FunBGCeX Similar BGC of this locus.
3. **Rick BGC_027 and GCF BGC_019 are caught by the antiSMASH label** `NRP-metallophore` (an NRPS plus a siderophore enzyme such as Orn_monoox nearby): nothing else flags them, because their FunBGCs hit FBGC00372 is the SidA gene only.
4. **D7 resolves a disagreement the card's wording would create.** Counted as "complete C-A-T", demo BGC_007 has 1 (antiSMASH) against 2 (FunBGCeX); counted as A-T modules with the initiation module included both give 3.
5. **GliP-like architecture.** `AFUA_6G09660` reads `A-T-C-A-T-C-T`, the order of the gliotoxin dipeptide synthetase GliP (`A1-T1-C1-A2-T2-C2-T3`, PMID 17154540), a collinear dipeptide synthetase with two A-T modules: D7 passes it, the card's "two complete C-A-T" would not.
6. **Whether it matters.** Of the six rows, one reaches `A_ASSEMBLE`, three go to `B_HOMOLOGY` through G3 and one (demo BGC_007) is assembled only as a core of a `B_CLASS` locus, which runs no engine; the sixth, GCF BGC_054, is an `A_PARTIAL` NRPS-like gene.

## 7. Other consequences

- **`SKIP`: 40 BGCs.** 36 in `GCF_000585535.1`, 3 in `Rickiella_edulis`, 1 in the demo `NC_007198.1`. Of the 40: 23 carry a SMIPS anchor (24 anchors: 22 `trans-AT`, 1 `KS-only`, 1 `PKS`) and no routing-tool core; 11 are f-BGM `Other` loci with only a CoreFinder vote; 5 have a prenyl diphosphate synthase as their only core (item 20: Rick 008, 023, 031 and GCF 007, 049); 1 is the icsbgc-only BGC of the demo `NC_007198.1` (item 11). Five were Tier A today through a CoreFinder class that replaced `Other`: GCF BGC_003, 023, 027, 041, 064 (the D10 case). 9 `SKIP` loci with no core have a CoreFinder class other than `Other` (5 `Terpene`, 3 `Polyketide`, 1 `NRP`): the vote is recorded as a note and routes nothing.
- **CoreFinder conflicts on routed loci (G6, a flag).** 6 routed loci carry a CoreFinder class with no counterpart among their routed classes: GCF 017 (Polyketide against bact-type(betalactone):REV x2); GCF 025 (Terpene against NRPS-like:PART); GCF 028 (Terpene against ICS:CLS; NRPS-like:PART); GCF 038 (Terpene against HR-PKS:HOM); GCF 045 (Terpene against T3PKS:HOM); GCF 050 (Terpene against NRPS-like:PART). No `A_ASSEMBLE` candidate has a conflict, so no route changes because of G6.
- **`hint_smiles` (D15).** antiSMASH made a `region_predictions` entry for **37** of the 116 BGCs: 12 hold at least one whole SMILES, 25 only a wildcard fragment (for example `C([*])C(-O)` for an HR-PKS, `NC([*])C(=O)O` for an NRPS-like with an unknown substrate). By route: 18 `B_HOMOLOGY`, 13 `A_PARTIAL`, 5 `B_CLASS`, 1 `A_ASSEMBLE`, 0 `REVIEW`. *T229 recorded them (guide §4.10) and found **33**, not 37: 8 with a whole SMILES, 25 wildcard-only; 16 `B_HOMOLOGY`, 11 `A_PARTIAL`, 5 `B_CLASS`, 1 `A_ASSEMBLE`. The four missing are regions for which antiSMASH wrote an empty SMILES (`""`; `Rickiella_edulis` BGC_009 and BGC_022, `GCF_000585535.1` BGC_025 and BGC_045: two `A_PARTIAL`, two `B_HOMOLOGY`), which this count took for "whole" (no wildcard atom); an empty string is no structure and carries no hint.*
- **Analog hit (D4).** Of the 45 BGCs on a `B_*` route, **17** carry an analog hit in their stored report: a MIBiG accession for 8 (demo 007199 007, demo 007199 009, Rick 002, GCF 004, GCF 012, GCF 014, GCF 028, GCF 052) and a FunBGCs entry only for 9 (Rick 003, Rick 015, Rick 017, Rick 027, GCF 019, GCF 035, GCF 037, GCF 038, GCF 045; Rick 003, 015, 017 and 027 from older reports that keep the FunBGCs entry in `mibig_top_hit`); the other 28 have none in the stored report (KnownClusterBlast keeps only hits above 45 % identity and 40 % query coverage). A `B_CLASS` route carries the hit too, so a PKS-plus-terpene locus that reads "Class only" keeps its closest reference. *T229 reproduced these figures exactly: 23 BGCs carry an analog hit on any route (demo `NC_007199.1` 5, `Rickiella_edulis` 6, `GCF_000585535.1` 12), 17 of the 45 on a `B_*` route (8 with a MIBiG accession, 9 with a FunBGCs entry only).*
- **`contig_edge` (G4).** 61 BGCs have an antiSMASH region (57 `False`, 4 `True`: Rick BGC_003, 018, 026, 032, all HR-PKS and `B_HOMOLOGY` already); 55 have none, so G4 could not be assessed for them (no `A_ASSEMBLE` candidate is among those 55; GCF 054 has no region and is `A_PARTIAL`, which is not gated).
- **Integrity (G2, PKS).** Recorded, not gating. Only PKS cores have antiSMASH active-site checks.
- **Mixed loci (6).** demo 007199 007 (NRPS:ASM x2; terpene:CLS); demo 007199 009 (HR-PKS:HOM; terpene:CLS; PT:excl); Rick 006 (terpene:CLS; NR-PKS:HOM); Rick 014 (RiPP:PART; HR-PKS:HOM); GCF 014 (NR-PKS:HOM; DMATS:excl; PT:excl; terpene:CLS); GCF 028 (ICS:CLS; NRPS-like:PART). A `B_CLASS` locus outranks its `B_HOMOLOGY` core (D5), so the meroterpenoid pattern reads "Class only", with the analog hit attached to both.

## 8. The labels this result depends on

The labels that occur in the 116 BGCs, with the number of BGCs that hold them, the row of the approved mapping and the approved class and core route.

| Tool | Label | BGCs | Row | Approved class | Core route |
| :-- | :-- | --: | :-- | :-- | :-- |
| FunBGCeX | `NRPS-like` | 14 | FB-30 | `NRPS_LIKE` | A_PARTIAL |
| FunBGCeX | `HR-PKS` | 12 | FB-05 | `PKS_HR` | B_HOMOLOGY |
| FunBGCeX | `PT (UbiA)` | 7 | FB-21 | `PT_TAILORING` | REVIEW alone (not in roll-up) |
| FunBGCeX | `RiPP PP` | 6 | FB-26 | `RIPP_FUNGAL` | A_PARTIAL (precursor ORF) else REVIEW |
| FunBGCeX | `TC (SHC/OSC)` | 6 | FB-10 | `TERPENE_SYNTHASE` | B_CLASS |
| FunBGCeX | `NRPS` | 5 | FB-07 | `NRPS_MODULAR` | A_ASSEMBLE (gated G1-G6) |
| FunBGCeX | `TC (Tri5)` | 5 | FB-11 | `TERPENE_SYNTHASE` | B_CLASS |
| FunBGCeX | `PPPS` | 4 | FB-25 | `TERPENE_PRECURSOR` | SKIP alone (not in roll-up) |
| FunBGCeX | `ICS` | 3 | FB-28 | `ICS` | B_CLASS |
| FunBGCeX | `NR-PKS` | 3 | FB-03 | `PKS_NR` | B_HOMOLOGY |
| FunBGCeX | `TC (Pyr4)` | 3 | FB-12 | `TERPENE_SYNTHASE` | B_CLASS |
| FunBGCeX | `PKS-like` | 2 | FB-31 | `PKS_T1_UNRESOLVED` | B_HOMOLOGY |
| FunBGCeX | `TC (Class1)` | 2 | FB-09 | `TERPENE_SYNTHASE` | B_CLASS |
| FunBGCeX | `PEPM` | 1 | FB-29 | `PHOSPHONATE` | B_CLASS |
| FunBGCeX | `PKS-NRPS` | 1 | FB-01 | `PKS_NRPS_FUSED` | B_HOMOLOGY + A_PARTIAL (NRPS module) |
| FunBGCeX | `PT (DMATS)` | 1 | FB-23 | `INDOLE_DMATS` | B_CLASS alone (not in roll-up with another core) |
| FunBGCeX | `T3PKS` | 1 | FB-06 | `PKS_T3` | B_HOMOLOGY |
| FunBGCeX | `TC (AstC)` | 1 | FB-15 | `TERPENE_SYNTHASE` | B_CLASS |
| FunBGCeX | `TC (PbcA)` | 1 | FB-14 | `TERPENE_SYNTHASE` | B_CLASS |
| FunBGCeX | `chimeric TS` | 1 | FB-08 | `TERPENE_SYNTHASE` | B_CLASS |
| antiSMASH rule | `terpene` | 19 | AS-026 | `TERPENE_SYNTHASE` | B_CLASS |
| antiSMASH rule | `T1PKS` | 17 | AS-002 | `PKS_T1_UNRESOLVED` | B_HOMOLOGY |
| antiSMASH rule | `NRPS-like` | 13 | AS-024 | `NRPS_LIKE` | A_PARTIAL |
| antiSMASH rule | `NRPS` | 6 | AS-015 | `NRPS_MODULAR` | A_ASSEMBLE (gated G1-G6) |
| antiSMASH rule | `terpene-precursor` | 5 | AS-027 | `TERPENE_PRECURSOR` | SKIP alone (not in roll-up) |
| antiSMASH rule | `betalactone` | 4 | AS-091 | `OTHER_BACTERIAL_TYPE` | REVIEW |
| antiSMASH rule | `NRP-metallophore` | 2 | AS-022 | `NRPS_MODULAR` (siderophore-flagged) | B_HOMOLOGY (G3 fails by label, item 13: the NRPS cores of the region take B_HOMOLOGY; a protein nominated only by this rule, the siderophore enzyme with no A or C domain, is a component of the pathway and not a core) |
| antiSMASH rule | `T3PKS` | 1 | AS-004 | `PKS_T3` | B_HOMOLOGY |
| antiSMASH rule | `indole` | 1 | AS-078 | `INDOLE_DMATS` | B_CLASS alone (not in roll-up with another core) |
| antiSMASH rule | `isocyanide-nrp` | 1 | AS-023 | `ICS` (+ `NRPS_LIKE`) | B_CLASS (ICS core) + A_PARTIAL (NRPS-like core) |
| f-BGM | `NRPS` | 4 | FG-02 | `NRPS_MODULAR` | A_ASSEMBLE (gated G1-G6) |
| f-BGM | `PKS` | 3 | FG-01 | `PKS_T1_UNRESOLVED` | B_HOMOLOGY |
| f-BGM | `PT` | 1 | FG-04 | `PT_TAILORING` | REVIEW alone (not in roll-up) |
| f-BGM | `TC` | 1 | FG-03 | `TERPENE_SYNTHASE` | B_CLASS |
| icsbgc | `ICS anchor` | 4 | - | (none: not a routing source, item 11) | - |

## 9. What this result depends on that is not implemented yet

The figures are computed from the files on disk with the approved table, by scratch scripts. They rest on four things that the code of T227 and T228 must reproduce, and a difference is a finding:

1. **The per-protein class comes from each gene's own evidence** (FunBGCeX's per-protein file, the region GenBank, f-BGM's map), which no committed code reads yet. The recompute also takes a protein nominated only by the antiSMASH rule `NRP-metallophore` (the siderophore enzyme, `RICKED_008327` and `A1O5_02288`) as a component and not as a core. If an implementation counts it as a core, G1 finds no module evidence for it, but G3 fails by label and decides first (item 6), so the route is the same.
2. **G3b matches at cluster level.** FunBGCeX's Similar BGC carries an id and a similarity and no gene list, so the FunBGCs list cannot require the core's own locus tag as the MIBiG list does (item 12); the match applies to the NRPS cores of that cluster. It matters for one locus here (GCF BGC_052, one NRPS core).
3. **The precursor ORF of the RiPP loci.** The five RiPP-only BGCs (demo 007199 002; Rick 035; GCF 006, 043, 058) are `A_PARTIAL` on the strength of the FunBGCeX `RiPP PP` label, which is itself the precursor ORF (item 28). They have no antiSMASH region, so the RiPP hunter has nothing to read and their core-peptide candidates are empty today; the route is `A_PARTIAL` but the record would carry no candidate.
4. **A locus of non-scaffold cores of different kinds** (for example a DMATS and a prenyltransferase, with no scaffold-forming core) does not occur in these 116 BGCs. The mapping fixes each class's route when alone (DMATS `B_CLASS`, prenyltransferase `REVIEW`, prenyl diphosphate synthase `SKIP`) and not how two lone kinds combine; T228 takes the same precedence as the roll-up (`REVIEW` > `B_CLASS` > `SKIP`) and says so in its Outcome.

Also stated plainly: the stored Chemical Structure reports predate T204 and T113, so "today" is a re-run of the gate on the consolidated reports, not the stored tier; the A-domain calls of G5 are the stored ones; and no engine, MASPR, RAIChU or BGC-MAP was run for this appendix.

## 10. Per BGC

Legend. **Today**: `A` = Tier A (collinear, run), `A (RiPP)` = the RiPP branch, `Byp` = Bypassed by class, `Byp (T204)` = bypassed by the iterative-PKS raw-class rule. **Labels read**: `aS` antiSMASH rule products, `FB` FunBGCeX (`allBGCs.csv` string), `fB` f-BGM, then the BGC Mining tools that are not routing sources (SMIPS anchors, CoreFinder `CF`, `icsbgc`). **Cores**: `class:route` per protein class (`bact-type(<rule>)` = a bacterial-type rule in a fungal genome, `terp-precursor` = prenyl diphosphate synthase); routes `ASM` = `A_ASSEMBLE`, `PART` = `A_PARTIAL`, `HOM` = `B_HOMOLOGY`, `CLS` = `B_CLASS`, `REV` = `REVIEW`, `SKIP`, `excl` = non-scaffold core excluded from the roll-up. **Route**: the locus route, bold; `(mixed)` when the scaffold-forming cores' routes differ. **Notes**: the gate and reason codes that explain the route.

### demo NC_007199.1 (9 BGCs)

| BGC | Today | Labels read | Cores (class:route) | Route | Notes | Stored SMILES → design |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 001 | Byp | aS terpene · FB TC (Pyr4) · fB - | terpene:CLS | **CLS** | - | none |
| 002 | A (RiPP) | aS - · FB RiPP PP · fB - | RiPP:PART | **PART** | precursor ORF = FunBGCeX RiPP PP | none |
| 003 | A | aS NRPS-like · FB NRPS-like · fB - · SMIPS NRPS-like* | NRPS-like:PART | **PART** | - | whole → removed |
| 004 | Byp | aS - · FB TC (SHC/OSC) · fB - | terpene:CLS | **CLS** | - | none |
| 005 | Byp | aS - · FB PT (UbiA) · fB - · SMIPS DMATS | PT:REV | **REV** | lone tailoring prenyltransferase: REVIEW | none |
| 006 | A | aS NRPS-like · FB NRPS-like · fB - · SMIPS NRPS-like* | NRPS-like:PART | **PART** | - | whole → removed |
| 007 | A | aS NRPS, terpene · FB NRPS / NRPS, chimeric TS · fB NRPS / Other · SMIPS NRPS | NRPS:ASM x2; terpene:CLS | **CLS** (mixed) | G1 3/3 A-T modules (AS/FB), G3 no match (unknown), G4 no contig edge, G5 3/3 calls | whole → removed |
| 008 | A | aS NRPS · FB NRPS, NRPS · fB - · SMIPS NRPS | NRPS:ASM x2 | **ASM** | G1 4/4 A-T modules (AS/FB), G3 no match (unknown), G4 no contig edge, G5 4/4 calls | fragment → kept (flagged fragment) |
| 009 | Byp (T204) | aS T1PKS, terpene · FB HR-PKS, TC (Pyr4), PT (UbiA) · fB PKS, TC · SMIPS DMATS/PKS/trans-AT | HR-PKS:HOM; terpene:CLS; PT:excl | **CLS** (mixed) | excluded from the roll-up: PT | fragment → removed |

### demo NC_007198.1 (1 BGC)

| BGC | Today | Labels read | Cores (class:route) | Route | Notes | Stored SMILES → design |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 001 | Byp | aS - · FB - · fB - · icsbgc | none | **SKIP** | icsbgc only: not a routing source | none |

### Rickiella_edulis (39 BGCs)

| BGC | Today | Labels read | Cores (class:route) | Route | Notes | Stored SMILES → design |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 001 | Byp | aS - · FB TC (SHC/OSC) · fB - | terpene:CLS | **CLS** | - | none |
| 002 | Byp | aS terpene · FB TC (SHC/OSC) · fB - | terpene:CLS | **CLS** | - | none |
| 003 | Byp (T204) | aS T1PKS · FB HR-PKS, PKS-like · fB - | T1PKS:HOM; HR-PKS:HOM | **HOM** | - | none |
| 004 | Byp | aS terpene · FB - · fB - | terpene:CLS | **CLS** | - | none |
| 005 | Byp | aS terpene · FB - · fB - | terpene:CLS | **CLS** | - | none |
| 006 | Byp (T204) | aS terpene, T1PKS · FB NR-PKS, TC (PbcA) · fB - | terpene:CLS; NR-PKS:HOM | **CLS** (mixed) | - | none |
| 007 | A | aS NRPS, T1PKS · FB PKS-NRPS · fB - | PKS-NRPS:HOM | **HOM** | - | fragment → removed |
| 008 | Byp | aS terpene-precursor · FB - · fB - | terp-precursor:SKIP | **SKIP** | only a prenyl diphosphate synthase: SKIP | none |
| 009 | A | aS NRPS-like · FB NRPS-like · fB - | NRPS-like:PART | **PART** | - | none |
| 010 | A | aS NRPS-like · FB NRPS-like · fB - | NRPS-like:PART | **PART** | - | whole → removed |
| 011 | Byp | aS terpene · FB TC (Tri5) · fB - | terpene:CLS | **CLS** | - | none |
| 012 | Byp | aS terpene · FB TC (Class1) · fB - | terpene:CLS | **CLS** | - | none |
| 013 | Byp | aS - · FB PT (UbiA) · fB - | PT:REV | **REV** | lone tailoring prenyltransferase: REVIEW | none |
| 014 | Byp (T204) | aS T1PKS · FB HR-PKS, RiPP PP · fB - | RiPP:PART; HR-PKS:HOM | **HOM** (mixed) | precursor ORF = FunBGCeX RiPP PP | fragment → removed |
| 015 | Byp | aS terpene · FB TC (Pyr4) · fB - | terpene:CLS | **CLS** | - | none |
| 016 | Byp (T204) | aS T1PKS · FB HR-PKS · fB - | HR-PKS:HOM | **HOM** | - | fragment → removed |
| 017 | Byp | aS terpene · FB TC (Class1) · fB - | terpene:CLS | **CLS** | - | none |
| 018 | Byp (T204) | aS T1PKS · FB HR-PKS · fB - | HR-PKS:HOM | **HOM** | - | fragment → removed |
| 019 | Byp (T204) | aS T1PKS · FB HR-PKS · fB - | HR-PKS:HOM | **HOM** | - | fragment → removed |
| 020 | Byp (T204) | aS T1PKS · FB HR-PKS · fB - | HR-PKS:HOM | **HOM** | - | fragment → removed |
| 021 | Byp | aS terpene · FB TC (Tri5) · fB - | terpene:CLS | **CLS** | - | none |
| 022 | Byp (T204) | aS T1PKS · FB HR-PKS · fB - | HR-PKS:HOM | **HOM** | - | none |
| 023 | Byp | aS terpene-precursor · FB - · fB - | terp-precursor:SKIP | **SKIP** | only a prenyl diphosphate synthase: SKIP | none |
| 024 | Byp (T204) | aS T1PKS · FB HR-PKS, HR-PKS · fB - | HR-PKS:HOM x2 | **HOM** | - | fragment → removed |
| 025 | A | aS NRPS-like · FB NRPS-like · fB - | NRPS-like:PART | **PART** | - | whole → removed |
| 026 | Byp (T204) | aS T1PKS · FB HR-PKS · fB - | HR-PKS:HOM | **HOM** | - | fragment → removed |
| 027 | A | aS NRP-metallophore, NRPS · FB NRPS · fB - | NRPS:HOM | **HOM** | G3: label:NRP-metallophore (iterative signature) | whole → removed |
| 028 | A | aS NRPS-like · FB NRPS-like · fB - | NRPS-like:PART | **PART** | - | whole → removed |
| 029 | Byp | aS terpene · FB TC (Tri5) · fB - | terpene:CLS | **CLS** | - | none |
| 030 | A | aS T1PKS · FB PKS-like · fB - | T1PKS:HOM | **HOM** | - | fragment → removed |
| 031 | Byp | aS terpene-precursor · FB - · fB - | terp-precursor:SKIP | **SKIP** | only a prenyl diphosphate synthase: SKIP | none |
| 032 | Byp (T204) | aS T1PKS · FB HR-PKS · fB - | HR-PKS:HOM | **HOM** | - | fragment → removed |
| 033 | Byp | aS terpene · FB TC (Tri5) · fB - | terpene:CLS | **CLS** | - | none |
| 034 | A | aS - · FB NRPS-like · fB - | NRPS-like:PART | **PART** | - | fragment → removed |
| 035 | A (RiPP) | aS - · FB RiPP PP · fB - | RiPP:PART | **PART** | precursor ORF = FunBGCeX RiPP PP | none |
| 036 | Byp | aS - · FB PT (UbiA) · fB - | PT:REV | **REV** | lone tailoring prenyltransferase: REVIEW | none |
| 037 | Byp | aS - · FB PT (UbiA) · fB - | PT:REV | **REV** | lone tailoring prenyltransferase: REVIEW | none |
| 038 | Byp | aS - · FB ICS · fB - · icsbgc | ICS:CLS | **CLS** | - | none |
| 039 | Byp | aS - · FB TC (SHC/OSC) · fB - | terpene:CLS | **CLS** | - | none |

### GCF_000585535.1 (67 BGCs)

| BGC | Today | Labels read | Cores (class:route) | Route | Notes | Stored SMILES → design |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 001 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |
| 002 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |
| 003 | A | aS - · FB - · fB - · SMIPS KS-only, CF Polyketide | none | **SKIP** | - | none |
| 004 | Byp | aS terpene · FB - · fB - · CF Terpene | terpene:CLS | **CLS** | - | none |
| 005 | Byp | aS - · FB PT (UbiA) · fB - · SMIPS DMATS, CF Other | PT:REV | **REV** | lone tailoring prenyltransferase: REVIEW | none |
| 006 | A (RiPP) | aS - · FB RiPP PP · fB - · CF RiPP | RiPP:PART | **PART** | precursor ORF = FunBGCeX RiPP PP | none |
| 007 | Byp | aS terpene-precursor · FB - · fB - · CF Terpene | terp-precursor:SKIP | **SKIP** | only a prenyl diphosphate synthase: SKIP | none |
| 008 | Byp | aS - · FB - · fB Other · CF Terpene | none | **SKIP** | - | none |
| 009 | Byp | aS - · FB - · fB Other · CF Terpene | none | **SKIP** | - | none |
| 010 | A | aS NRPS-like · FB NRPS-like · fB - · SMIPS NRPS-like*, CF NRP | NRPS-like:PART | **PART** | - | whole → removed |
| 011 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |
| 012 | Byp (T204) | aS T1PKS · FB NR-PKS · fB PKS · SMIPS PKS, CF Polyketide | NR-PKS:HOM | **HOM** | - | fragment → removed |
| 013 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |
| 014 | Byp (T204) | aS T1PKS, indole, terpene · FB NR-PKS, TC (SHC/OSC), PT (DMATS) · fB PKS, PT · SMIPS DMATS/PKS, CF Polyketide | NR-PKS:HOM; DMATS:excl; PT:excl; terpene:CLS | **CLS** (mixed) | excluded from the roll-up: DMATS, PT | none |
| 015 | Byp | aS betalactone · FB - · fB - · CF Other | bact-type(betalactone):REV x3 | **REV** | bacterial-type rule in a fungal genome: REVIEW | none |
| 016 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |
| 017 | A | aS betalactone · FB - · fB - · CF Polyketide | bact-type(betalactone):REV x2 | **REV** | bacterial-type rule in a fungal genome: REVIEW; G6 flag: CoreFinder Polyketide has no counterpart | none |
| 018 | Byp | aS - · FB - · fB Other · CF Terpene | none | **SKIP** | - | none |
| 019 | A | aS NRP-metallophore, NRPS · FB NRPS · fB NRPS · SMIPS NRPS, CF NRP | NRPS:HOM | **HOM** | G3: label:NRP-metallophore (iterative signature) | whole → removed |
| 020 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |
| 021 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |
| 022 | A | aS NRPS-like · FB NRPS-like · fB - · SMIPS NRPS-like*, CF NRP | NRPS-like:PART | **PART** | - | whole → removed |
| 023 | A | aS - · FB - · fB Other · CF NRP | none | **SKIP** | - | none |
| 024 | A | aS NRPS-like · FB NRPS-like · fB - · SMIPS NRPS-like*/trans-AT, CF NRP | NRPS-like:PART | **PART** | - | whole → removed |
| 025 | A | aS NRPS-like · FB - · fB Other · CF Terpene | NRPS-like:PART | **PART** | G6 flag: CoreFinder Terpene has no counterpart | whole → removed |
| 026 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |
| 027 | A | aS - · FB - · fB - · SMIPS trans-AT, CF Polyketide | none | **SKIP** | - | none |
| 028 | A | aS isocyanide-nrp · FB ICS, NRPS-like · fB Other · icsbgc, SMIPS NRPS-like*, CF Terpene | ICS:CLS; NRPS-like:PART | **CLS** (mixed) | G6 flag: CoreFinder Terpene has no counterpart | whole → removed |
| 029 | Byp | aS - · FB PT (UbiA) · fB - · SMIPS DMATS, CF Other | PT:REV | **REV** | lone tailoring prenyltransferase: REVIEW | none |
| 030 | Byp | aS - · FB - · fB Other · CF Other | none | **SKIP** | - | none |
| 031 | Byp | aS betalactone · FB - · fB - · CF Other | bact-type(betalactone):REV x2 | **REV** | bacterial-type rule in a fungal genome: REVIEW | none |
| 032 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |
| 033 | Byp | aS betalactone · FB - · fB - · CF Other | bact-type(betalactone):REV x2 | **REV** | bacterial-type rule in a fungal genome: REVIEW | none |
| 034 | Byp | aS terpene · FB - · fB - · CF Other | terpene:CLS | **CLS** | - | none |
| 035 | Byp | aS terpene · FB TC (Tri5) · fB - · CF Terpene | terpene:CLS | **CLS** | - | none |
| 036 | Byp | aS - · FB - · fB Other · CF Other | none | **SKIP** | - | none |
| 037 | Byp | aS - · FB PEPM · fB - · CF Other | phosphonate:CLS | **CLS** | - | none |
| 038 | Byp (T204) | aS T1PKS · FB HR-PKS · fB Other · SMIPS NRPS-PKS hybrid, CF Terpene | HR-PKS:HOM | **HOM** | G6 flag: CoreFinder Terpene has no counterpart | fragment → removed |
| 039 | A | aS NRPS-like · FB NRPS-like · fB - · SMIPS NRPS-like*, CF NRP | NRPS-like:PART | **PART** | - | whole → removed |
| 040 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |
| 041 | A | aS - · FB - · fB Other · CF Polyketide | none | **SKIP** | - | none |
| 042 | A | aS NRPS-like · FB NRPS-like · fB - · SMIPS NRPS-like*, CF NRP | NRPS-like:PART | **PART** | - | whole → removed |
| 043 | A (RiPP) | aS - · FB RiPP PP · fB - · CF RiPP | RiPP:PART | **PART** | precursor ORF = FunBGCeX RiPP PP | none |
| 044 | Byp | aS - · FB - · fB Other · CF Other | none | **SKIP** | - | none |
| 045 | A | aS T3PKS · FB T3PKS · fB Other · CF Terpene | T3PKS:HOM | **HOM** | G6 flag: CoreFinder Terpene has no counterpart | none |
| 046 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |
| 047 | Byp | aS terpene · FB TC (AstC) · fB - · CF Other | terpene:CLS | **CLS** | - | none |
| 048 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |
| 049 | Byp | aS terpene-precursor · FB PPPS · fB - · CF Terpene | terp-precursor:SKIP | **SKIP** | only a prenyl diphosphate synthase: SKIP | none |
| 050 | A | aS NRPS-like · FB - · fB Other · CF Terpene | NRPS-like:PART | **PART** | G6 flag: CoreFinder Terpene has no counterpart | whole → removed |
| 051 | Byp | aS - · FB - · fB Other · CF Terpene | none | **SKIP** | - | none |
| 052 | A | aS NRPS · FB NRPS · fB NRPS · SMIPS NRPS, CF NRP | NRPS:HOM | **HOM** | G3: funbgcs:FBGC00374 (iterative signature); also recorded: module_count_sources_disagree | fragment → removed |
| 053 | Byp | aS - · FB - · fB Other · CF Terpene | none | **SKIP** | - | none |
| 054 | A | aS - · FB NRPS-like · fB NRPS · SMIPS NRPS-like*, CF NRP | NRPS-like:PART | **PART** | tool_disagreement (FunBGCeX NRPS-like A-T-R against f-BGM NRPS): the domain order decides | fragment → removed |
| 055 | Byp | aS - · FB - · fB Other · CF Other | none | **SKIP** | - | none |
| 056 | Byp | aS - · FB ICS · fB - · icsbgc, CF Other | ICS:CLS | **CLS** | - | none |
| 057 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |
| 058 | A (RiPP) | aS - · FB RiPP PP · fB - · CF RiPP | RiPP:PART | **PART** | precursor ORF = FunBGCeX RiPP PP | none |
| 059 | Byp | aS - · FB TC (SHC/OSC) · fB - · CF Other | terpene:CLS | **CLS** | - | none |
| 060 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |
| 061 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |
| 062 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |
| 063 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |
| 064 | A | aS - · FB - · fB - · SMIPS PKS/trans-AT, CF Other | none | **SKIP** | - | none |
| 065 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |
| 066 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |
| 067 | Byp | aS - · FB - · fB - · SMIPS trans-AT, CF Other | none | **SKIP** | - | none |

## 11. What T233 did to the 116 BGCs (the route drives the engines)

Run on 2026-10-08 with `funsuite chemical-structure --skip-bgc-map` in `funsuite-raichu` against the T229 build, on the same read-only copies (card T233, Outcome).

| Sample | Tier A before | Tier A after (the alias) | SMILES from a re-run of the T229 build | SMILES after | Stored SMILES (reports on disk) |
| :-- | --: | --: | --: | --: | --: |
| demo `NC_007199.1` (9) | 5 | 4 | 4 | 1 (BGC_008, a flagged fragment; whole since T238, section 13) | 5 |
| demo `NC_007198.1` (1) | 0 | 0 | 0 | 0 | 0 |
| `Rickiella_edulis` (39) | 9 | 6 | 7 | 0 | 15 |
| `GCF_000585535.1` (67) | 21 | 11 | 11 | 0 | 13 |
| **All (116)** | **35** | **21** | **22** | **1** | **33** |

The 14 BGCs that left Tier A are those of section 3, none entered, and the routes are unchanged (1 / 20 / 18 / 27 / 10 / 40). Every key of every record that the route does not change (`cores`, `structure_route`, `route_reasons`, `mixed_locus`, `analog_hit`, `hint_smiles`, `consensus_class`) is byte-identical to the T229 build (`jq -S`), and so are the record, the TSV rows and the two SVGs of demo BGC_008. The A domains recorded fall from the domains of the whole BGC to those of the cores the route allows: 11 BGCs change their `a_domains` (demo BGC_007 3 to 0, `Rickiella_edulis` BGC_007, 027, 030 to 0, `GCF_000585535.1` BGC_017, 019, 028, 052 to 0, and 025, 039, 050 from 2 to 1: the A domain of a gene no routing tool named a core is no longer recorded).

## 12. What T234 did to the 116 BGCs (alternatives where the predictors disagree)

Run on 2026-10-08 with `funsuite chemical-structure --skip-bgc-map` in `funsuite-raichu` against the T233 build (commit `e29f61b`), on the same read-only copies (card T234, Outcome).

Only demo BGC_008 is `A_ASSEMBLE` (section 6), so it is the only record that can hold a search; the other 115 have `alternatives_search` `null`, and `structure_alternatives` `[]` (the three other samples have no `A_ASSEMBLE` locus at all). In a default run (antiSMASH's consensus and Stachelhaus-NN) the predictors disagree on **one** of BGC_008's four A domains, `AFUA_6G12080_AMP-binding.1` (antiSMASH `4clBza`, which RAIChU has no substrate for and draws as a wildcard atom, against Stachelhaus-NN `Ala`, similarity 0.6): two combinations, two RAIChU assemblies, the cap of 8 is far. The headline stays the flagged fragment; the alternative (`Ala`) is a **whole** cyclic tetrapeptide, recorded and never scored. *(T238 reverses which of the two is the headline: section 13.)* With MASPR's calls fed to Chemical Structure (`funsuite maspr`, then `--maspr-output`) the same domain has five options (MASPR `Trp`, antiSMASH `4clBza` with MASPR's `Hyv-d` folded into it, Stachelhaus-NN `Ala`, and MASPR's recorded `Phe` and `Pro`): five combinations, five assemblies; the headline (`Trp`) is whole, and the four alternatives are the fragment, `Ala`, `Phe` and `Pro`. Nothing reaches the cap on this host.

| Sample | `A_ASSEMBLE` loci | With a search that has disagreeing domains | Combinations | RAIChU assemblies (headline included) | Cap exceeded |
| :-- | --: | --: | --: | --: | --: |
| demo `NC_007199.1` (9), default | 1 | 1 (BGC_008, 1 domain) | 2 | 2 | 0 |
| demo `NC_007199.1`, with MASPR's calls | 1 | 1 (BGC_008, 1 domain) | 5 | 5 | 0 |
| demo `NC_007198.1` (1), `Rickiella_edulis` (39), `GCF_000585535.1` (67) | 0 | 0 | | 0 | 0 |

Every key of every record of the four samples, `fungi_bgc_consolidated_with_structures.json`, the TSV and the SVGs are identical to the T233 build once the new fields are removed (`jq -S`; the product SVG differs only by matplotlib's date and clip ids), in the default run and in the run that feeds MASPR's calls.

## 13. What T238 did to the 116 BGCs (the top-k within the cap, the first drawable call as the headline)

Run on 2026-10-08 with `funsuite chemical-structure --skip-bgc-map` in `funsuite-raichu` against the T237 build (commit `7569879`), on the same read-only copies (card T238, Outcome). It applies the user's three answers on T234 (decision D19, design section 2.2).

**Only demo BGC_008 changes.** Every other key of every other record of the four samples, `fungi_bgc_consolidated_with_structures.json`, the TSV and the SVGs of every other BGC are identical to the T237 build (`jq -S`, the run's directory and `created_at` normalised); the report gains one counter (`metadata.raichu_first_drawable_calls`, 1 for `NC_007199.1` and 0 for the other three), and `raichu_structures_partial` of `NC_007199.1` falls from 1 to 0.

BGC_008, default run (antiSMASH and Stachelhaus-NN), before and after:

| | T237 | T238 |
| :-- | :-- | :-- |
| Second A domain (`AFUA_6G12080_AMP-binding.1`), calls | antiSMASH `4clBza` (rank 1), Stachelhaus-NN `Ala` 0.6 (rank 2) | the same (`a_domains` is untouched) |
| Substrate RAIChU draws for it | `**Unknown**` (`unmapped-domain-call`) | `alanine` (`chemical-structure-first-drawable-call`, Stachelhaus-NN, rank 2; `top_call` `4clBza` antiSMASH) |
| `predicted_structure_smiles` | `C[C@H](NC(=O)[C@H](NC2=O)Cc(c[nH]3)c1c3cccc1)C(N[C@H](C(NC2[*])=O)C)=O`, a fragment (1 wildcard atom, `partial`) | `C[C@H](NC(=O)[C@@H](NC(=O)[C@@H](NC(=O)[C@H](N2)Cc(c[nH]3)c1c3cccc1)C)C)C2=O`, **a whole cyclic tetrapeptide** (`complete`) |
| `predicted_monomer_sequence` | `Ala`, `4clBza`, `Trp`, `Ala` | `Ala`, `Ala`, `Trp`, `Ala` (what RAIChU drew) |
| Alternatives (2 combinations, 2 assemblies) | rank 2 `Ala`: the whole structure above | rank 2 `4clBza`: the fragment above (`partial`, never scored) |
| Options of the domain | `4clBza` (+ `2clBza`), `Ala` | `Ala`, `4clBza` (+ `2clBza`) |
| `metadata.first_drawable_calls` | absent | one entry: the domain, `top_call` `4clBza`, `used_call` `Ala` (Stachelhaus-NN, rank 2), `funsuite-heuristic:first-drawable-call`, the reason |

With a live `funsuite maspr` file fed to `--maspr-output` (MASPR `Trp` is rank 1 and drawable) nothing changes for the headline: it stays MASPR's whole `Trp` structure, with the same 5 combinations and the same 4 alternatives as in T234, and `top_k_skipped` is `[]` (3 option substrates from the calls, plus the recorded `Phe` and `Pro`; `Ala` and `Hyv-d` are already options and are folded in). With `funsuite maspr --k 10` the recorded top-k holds nine runner-ups (`Phe`, `Ala`, `Pro`, `Hyv-d`, `His`, `Glu`, `Ile`, `MeDap`, `Val`): T234's literal rule made 9 combinations (the 3 options of the calls plus 6 distinct runner-ups) and assembled none (`combinatorial_cap_exceeded`); the new rule keeps the three calls and adds `Phe`, `Pro`, `His`, `Glu` and `Ile` (8 combinations, 7 alternatives assembled), skips `Val` (a ninth option would make 9) and folds `Ala`, `Hyv-d` and `MeDap` into existing options.

BGC_008's whole headline can now be scored: `funsuite chemical-structure` without `--skip-bgc-map` queued it (the fragment alternative never) and BGC-MAP gave **0.3018** (`bgc_map_scored` 1; the T237 build withheld the fragment, `bgc_map_withheld` 1).

BGC_008 is the only `A_ASSEMBLE` BGC of the 116, so these are the only records the new rules can touch on this host; the other 115 have no search or, for the three other samples, no `A_ASSEMBLE` locus. The statement of section 5 that no whole structure survives is about the *stored* SMILES; the one record that keeps a SMILES now holds a whole one.

## 14. What T230 did to the 116 BGCs (Chemical Classification and Bioactivity & Properties carry the route)

Run on 2026-10-09 on the same read-only copies: Chemical Structure (`funsuite chemical-structure --skip-bgc-map` in `funsuite-raichu`, the T238 build, commit `9b0624e`) once, then Chemical Classification (`funsuite chemical-classification --skip-bgc-mac --skip-classyfire`; NP-Classifier ran locally) and Bioactivity & Properties (`funsuite bioactivity-properties --skip-admet-ai`) in the root env, with the base build (`9b0624e`, `git archive`) and the branch on the **same** Chemical Structure report (card T230, Outcome). BGC-MAC was never run (it peaks near 38 GB on a 32 GB host) and ClassyFire and Deep-PK need the network, so neither ran.

Every record carries `structure_route`, `structure_source` and `structure_route_reason`, and both TSVs end in `structure_route` and `structure_source`: 116 of 116, equal to the routes of section 2 (1 / 20 / 18 / 27 / 10 / 40). Chemical Classification and Bioactivity & Properties agree on the three fields of every BGC.

| Route | BGCs | SMILES | NP-Classifier answers | Chemical Classification `withheld.npclassifier` by route | PIKAChU mass | Bioactivity & Properties `withheld.molecular_weight` by route | `funsuite_rule_based_class` set | `mibig_chemical_class` set |
| :-- | --: | --: | --: | --: | --: | --: | --: | --: |
| `A_ASSEMBLE` | 1 | 1 | 1 | 0 | 1 | 0 | 1 | 1 |
| `A_PARTIAL` | 20 | 0 | 0 | 20 | 0 | 20 | 15 | 1 |
| `B_HOMOLOGY` | 18 | 0 | 0 | 18 | 0 | 18 | 18 | 2 |
| `B_CLASS` | 27 | 0 | 0 | 27 | 0 | 27 | 20 | 6 |
| `REVIEW` | 10 | 0 | 0 | 10 | 0 | 10 | 7 | 0 |
| `SKIP` | 40 | 0 | 0 | 40 | 0 | 40 | 15 | 0 |
| **All** | **116** | **1** | **1** | **115** | **1** | **115** | **76** | **10** |

115 of the 116 BGCs have a compound-level value that is empty because their route holds no structure, and each says so (`route <name>: no structure is predicted for this route`); the one exception is demo BGC_008, the only `A_ASSEMBLE` BGC, whose whole cyclic tetrapeptide (T238) reaches both steps: NP-Classifier answers `Amino acids and Peptides` / `Oligopeptides` / `Cyclic peptides`, PIKAChU gives a mass of 399.45 and, with ADMET-AI (run on that sample only), a QED of 0.4752, a logP of -0.277 and 0 Lipinski violations. With ADMET-AI on, the 8 other demo BGCs carry `withheld.admet_ai` by route too. The reports count them: `route_counts` and `route_withheld` (`npclassifier` 8 / 1 / 39 / 67 and `molecular_weight` 8 / 1 / 39 / 67 for the demo `NC_007199.1`, `NC_007198.1`, `Rickiella_edulis` and `GCF_000585535.1`; `classyfire` 0, skipped); the older counters (`structures_partial`, `npclassifier_withheld`, `molecular_weights_withheld`) are 0 on the four samples, since none holds a partial structure now.

The 40 `SKIP` loci still reach the BGC-level labels: 15 of them have a `funsuite_rule_based_class` (from the consolidated class), and the BGC-level tools that read the region GenBank file (BGC-MAC, CHAMOIS) are fed a `SKIP` record by the unit tests, not by this host run.

**Base against branch.** The Bioactivity & Properties JSON of the four samples is identical to the base once the new keys are deleted (`jq -S`, `created_at` and the run's directory normalised: 0 lines differ), and so are the first 17 columns of its TSV. The Chemical Classification JSON is identical except for **one old key**: on the 115 route-withheld records `metadata.npclassifier_error` (`no predicted SMILES`) is gone and the reason is `metadata.withheld.npclassifier` instead (a withheld value keeps its reason in `withheld` alone, the contract of T141 that `dataIngestion.test.mjs` checks on real output); the first 18 columns of its TSV are identical. A Chemical Structure report written before the route existed (the stored reports of the demo, `Rickiella_edulis` and `GCF_000585535.1`, 115 records) goes through Chemical Classification and Bioactivity & Properties with the three fields `null`, both TSV columns `N/A`, `route_counts` `{"not_recorded": N}`, no route reason and every other key and column identical to the base; its partial structures keep their T113 reasons.

The first entry of `route_reasons`, which `structure_route_reason` copied, is a fact about the locus and not the reason for the route on 9 of the 116 BGCs (`integrity_not_assessed` 2, `class_vote_conflict` 6, `tool_disagreement` 1); card T240 asked which reason the record should carry, and the user chose the deciding one on 2026-10-16 (section 16: 12 of the 116 BGCs change, the 9 and 3 mixed loci).

## 15. What T235 did to the 116 BGCs (the CLI summary, `structure_routes.tsv`, the web job)

Run on 2026-10-09 on the same read-only copies (`consolidated/`, `antismash/` and `funbgcex/` of each sample): Chemical Structure (`funsuite chemical-structure --skip-bgc-map` in `funsuite-raichu`) with the base build (`602700c`, the T230 tip, `git archive`) and with the branch, and then the web job's own command (`pipeline_runner.chemical_structure_command` with `_chemical_structure_env`, the interpreter of a `FUNSUITE_RAICHU_ENV` whose `bin/python` runs the branch's code in `funsuite-raichu`) on the same inputs. BGC-MAP was skipped on the CLI runs and never launched by the web command (no sample but the demo has an `A_ASSEMBLE` BGC to score, and the demo's web command was given `--skip-bgc-map`).

**The summary.** The four runs print the same routes as section 10, now in the interface's words:

| Sample | Assembled | Partial | Homology analog | Class only | Needs review | Skipped | Carry a structure |
| :-- | --: | --: | --: | --: | --: | --: | --: |
| demo `NC_007199.1` | 1 | 3 | 0 | 4 | 1 | 0 | 1 of 9 |
| demo `NC_007198.1` | 0 | 0 | 0 | 0 | 0 | 1 | 0 of 1 |
| `Rickiella_edulis` | 0 | 6 | 13 | 14 | 3 | 3 | 0 of 39 |
| `GCF_000585535.1` | 0 | 11 | 5 | 9 | 6 | 36 | 0 of 67 |
| **All** | **1** | **20** | **18** | **27** | **10** | **40** | **1 of 116** |

(The base prints "N routed to Tier A (assembled or partial), M bypassed" and the codes; the branch prints neither.)

**The table.** `chemical_structure/structure_routes.tsv` has 215 rows: 116 `locus` rows, whose routes are the 1 / 20 / 18 / 27 / 10 / 40 of the JSON (6 with `mixed_locus` `true`, the 6 mixed loci of section 10), and 99 `core` rows (demo `NC_007199.1` 14, `Rickiella_edulis` 44, `GCF_000585535.1` 41, demo `NC_007198.1` none: its one BGC is `SKIP` with no core): `A_ASSEMBLE` 4, `A_PARTIAL` 21, `B_HOMOLOGY` 23, `B_CLASS` 27, `REVIEW` 17, `SKIP` 5, and 2 siderophore-enzyme components that no route belongs to (`N/A`). Of the 99 cores, 20 have no `contig_edge` (no antiSMASH region), 74 `false` and 5 `true`; 18 have no module count from either source. The file of the web command is byte-identical to the CLI's on all four samples (md5 `a61909cb...` for the demo).

**Base against branch.** `chemical_structure.json` and `fungi_bgc_consolidated_with_structures.json` of the four samples are identical (`jq -S`, `created_at` and the run's directory normalised) except for one new line, `metadata.routes_tsv`; `stachelhaus_nn_predictions.tsv` is byte-identical; the one SVG pair of the demo (BGC_008) differs only by matplotlib's timestamp and random clip ids (168 lines, all of them `dc:date` and `clip-path` ids). Chemical Classification and Bioactivity & Properties were not rerun: their code is untouched. The web command's `chemical_structure.json` equals the CLI's except for what `--skip-bgc-map` and the sample's missing `antismash/` directory change (`bgc_map_skipped`, `bgc_map_method`, `antismash_dir`, the `antismash-dir` warning).

## 16. What T240 did to the 116 BGCs (Chemical Classification and Bioactivity & Properties carry the reason that decided the route)

Run on 2026-10-16 on the same read-only copies: Chemical Structure (`funsuite chemical-structure --skip-bgc-map` in `funsuite-raichu`, the T235 build, commit `8cc7582`) once, then Chemical Classification (`funsuite chemical-classification --skip-bgc-mac --skip-npclassifier --skip-classyfire`) and Bioactivity & Properties (`funsuite bioactivity-properties --skip-admet-ai`) in the root env with the base build (`8cc7582`, `git archive`) and the branch on the **same** Chemical Structure report. The rule is `structure_routing.deciding_reason` (the first entry of `route_reasons` that explains the route, data dictionary §9.A); the user chose it on 2026-10-16 (option 2 of card T240).

**Chemical Structure is unchanged.** The Chemical Structure report of the four samples is identical to the base (`jq -S`, `created_at` removed: 0 lines differ), so `bypass_reason`, which the rule shares its notion with (`explains_route`, `explaining_reasons`), words the same `metadata.reason` on all 116. Chemical Classification and Bioactivity & Properties are identical to the base but for `structure_route_reason` (0 lines differ once it and the run's directory are removed), and the two steps agree on it for every BGC.

**12 of the 116 BGCs change reason, 104 keep the first entry** (the card counted 9 and 107; the 3 more are mixed loci, below). The route of every BGC is unchanged.

| BGC | Route | Carried by T230 (the first entry) | Carried now (T240) |
| :-- | :-- | :-- | :-- |
| demo `NC_007199.1` BGC_007 | `B_CLASS`, mixed | `integrity_not_assessed` | `class_route` of `AFUA_6G09770`, the terpene synthase (`... -> TERPENE_SYNTHASE: B_CLASS`) |
| demo `NC_007199.1` BGC_008 | `A_ASSEMBLE` | `integrity_not_assessed` | `class_route` of `AFUA_6G12050` (`... -> NRPS_MODULAR: A_ASSEMBLE`) |
| `GCF_000585535.1` BGC_017 | `REVIEW` | `class_vote_conflict` (flag) | `bacterial_type_profile` of `A1O5_02061` |
| `GCF_000585535.1` BGC_025 | `A_PARTIAL` | `class_vote_conflict` (flag) | `class_route` of `A1O5_04348` (`NRPS_LIKE: A_PARTIAL`) |
| `GCF_000585535.1` BGC_028 | `B_CLASS`, mixed | `class_vote_conflict` (flag) | `class_route` of `A1O5_05364` (`ICS: B_CLASS`; its `NRPS_LIKE: A_PARTIAL` line is the core's other contribution) |
| `GCF_000585535.1` BGC_038 | `B_HOMOLOGY` | `class_vote_conflict` (flag) | `class_route` of `A1O5_08091` (`PKS_HR: B_HOMOLOGY`) |
| `GCF_000585535.1` BGC_045 | `B_HOMOLOGY` | `class_vote_conflict` (flag) | `class_route` of `A1O5_09430` (`PKS_T3: B_HOMOLOGY`) |
| `GCF_000585535.1` BGC_050 | `A_PARTIAL` | `class_vote_conflict` (flag) | `class_route` of `A1O5_11679` (`NRPS_LIKE: A_PARTIAL`) |
| `GCF_000585535.1` BGC_054 | `A_PARTIAL` | `tool_disagreement` | `class_route` of `A1O5_11141` (`NRPS_LIKE: A_PARTIAL`) |
| demo `NC_007199.1` BGC_009 | `B_CLASS`, mixed | `class_route` of `AFUA_6G13930`, the HR-PKS (`PKS_HR: B_HOMOLOGY`) | `class_route` of `AFUA_6G13950`, the terpene synthase |
| `Rickiella_edulis` BGC_014 | `B_HOMOLOGY`, mixed | `class_route` of `RICKED_003351`, the RiPP precursor (`RIPP_FUNGAL: A_PARTIAL`) | `class_route` of `RICKED_003353`, the HR-PKS (`PKS_HR: B_HOMOLOGY`) |
| `GCF_000585535.1` BGC_014 | `B_CLASS`, mixed | `class_route` of `A1O5_01363`, the NR-PKS (`PKS_NR: B_HOMOLOGY`) | `class_route` of `A1O5_01371`, the terpene synthase |

**Where the card's count and the rule part.** The card's table counted by the code of the first reason, so the 107 "anything else" BGCs read as the route's own reason. Three of them are mixed loci whose first `class_route` line belongs to a core whose route is lower than the locus's (an HR-PKS beside the terpene synthase of a `B_CLASS` locus, a RiPP precursor beside an HR-PKS, an NR-PKS beside a terpene synthase): under the rule the card states ("a `class_route` line counts only when it ends in the locus route", as `bypass_reason` already reads it) such a line explains its core, not the locus, so the carried reason moves to the line that ends in the locus route. The other 104 BGCs keep their first entry.

**`class_vote_conflict`, decided from the data.** All 6 conflicts of the host are the gate-6 *flag* that Chemical Structure records at the locus level when no NRPS assembly line carries the gate ("a flag; the route is unchanged", design §5.1): on `A_PARTIAL`, `B_HOMOLOGY` and `B_CLASS` loci the class decided the route, and on GCF BGC_017 (`REVIEW`) the bacterial-type profile of its two cores did. None is the gate that makes an assembly line `REVIEW` (which Chemical Structure lists on the NRPS cores, and the host has no such locus: no `A_ASSEMBLE` candidate has a conflict). So the rule treats a `class_vote_conflict` as the reason only when the assembly line's cores list it, and as a flag when it stands at the locus level or the record lists no cores.

**One finding left open at T240, closed by T242 (section 17).** `bypass_reason` did not skip that same flag: `metadata.reason` of the bypassed records GCF BGC_017, BGC_028 and BGC_045 started with `CoreFinder named ..., which no routed class of this locus matches (a flag; the route is unchanged)`, a sentence that explains no route. T240 left it as it was (the Chemical Structure output byte-identical to the base); the user answered on 2026-10-16 (option 2 of card T242) and the flag now leaves the sentence too.

## 17. What T242 did to the 116 BGCs (the bypass sentence leaves out the locus-level gate-6 flag)

Run on 2026-10-16 on the same read-only copies (consolidated, antiSMASH, FunBGCeX and CoreFinder directories of the four samples, checked equal to the originals with `diff -rq`): Chemical Structure (`funsuite chemical-structure --skip-bgc-map` in `funsuite-raichu`) with the base build (`17ce081`, the T240 tip, `git archive`) and with the branch, each on its own clone of the inputs, then Chemical Classification (`funsuite chemical-classification --skip-bgc-mac --skip-npclassifier --skip-classyfire`) and Bioactivity & Properties (`funsuite bioactivity-properties --skip-admet-ai`) in the root env on each build's own Chemical Structure report. The rule is one condition in `structure_routing.explaining_reasons`: a `class_vote_conflict` explains the route only when a core lists it (the gate that made an assembly line `REVIEW`); the locus-level flag (`... (a flag; the route is unchanged)`, which no core lists) is left out, and `deciding_reason`'s own skip of it went away, because it now takes the first of that list. The user chose it on 2026-10-16 (option 2 of card T242).

**Chemical Structure changes 3 `metadata.reason` strings of the 116 and nothing else.** `chemical_structure.json` and `fungi_bgc_consolidated_with_structures.json` of the four samples, base against branch (`jq -S`, `created_at` removed, the run's own directory normalised): 3 lines differ in each file, the 3 below. `structure_routes.tsv` and `stachelhaus_nn_predictions.tsv` are byte-identical, and so are the RAIChU drawings once matplotlib's own date and random clip-path ids are removed (they differ between two runs of the same build). No route, `route_reasons`, `tractability_tier` or other field moves.

| BGC | Route | `metadata.reason` before | after |
| :-- | :-- | :-- | :-- |
| `GCF_000585535.1` BGC_017 | `REVIEW` | `CoreFinder named Polyketide, which no routed class of this locus matches (a flag; the route is unchanged); antiSMASH betalactone -> OTHER_BACTERIAL_TYPE: REVIEW` | `antiSMASH betalactone -> OTHER_BACTERIAL_TYPE: REVIEW` |
| `GCF_000585535.1` BGC_028 | `B_CLASS` | `CoreFinder named Terpene, which no routed class of this locus matches (a flag; the route is unchanged); antiSMASH isocyanide-nrp, FunBGCeX ICS, FunBGCeX NRPS-like -> ICS: B_CLASS` | `antiSMASH isocyanide-nrp, FunBGCeX ICS, FunBGCeX NRPS-like -> ICS: B_CLASS` |
| `GCF_000585535.1` BGC_045 | `B_HOMOLOGY` | `CoreFinder named Terpene, which no routed class of this locus matches (a flag; the route is unchanged); antiSMASH T3PKS, FunBGCeX T3PKS -> PKS_T3: B_HOMOLOGY` | `antiSMASH T3PKS, FunBGCeX T3PKS -> PKS_T3: B_HOMOLOGY` |

The other three flagged loci of the host are not in the table because they have no bypass sentence of this kind: BGC_025 and BGC_050 are `A_PARTIAL` (Tier A) and BGC_038 is worded by the iterative-PKS evidence. **Chemical Classification and Bioactivity & Properties are untouched:** the Chemical Classification and Bioactivity & Properties reports of the branch are identical to the base's (0 lines differ after `jq -S` and the run's directory), and to the T240 branch's own output of the same samples (0 lines), so the 12 BGCs whose `structure_route_reason` T240 moved and the 104 it did not are exactly as T240 left them. The web shows the sentence as recorded (the notice of T188 and T203), so it needs no change.
