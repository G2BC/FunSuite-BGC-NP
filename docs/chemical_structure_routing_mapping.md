# Step 3 — Chemical Structure: structure routing, mapping of tool labels to core-enzyme classes and routes

**Status:** APPROVED by the user on 2026-10-08 ("Approve all 29 recommendations"; card T226, done) and **authoritative for the canonical class names, the route of every class and the G3 lists**. Docs only: no code has changed. Cards T227 (per-core evidence) and T228 (classes, gates, roll-up) implement it, T228 turns it into `routing_mapping.py`; the data module must agree with this file row for row (a unit test enforces it). Drafted 2026-10-08 on branch `docs-structure-routing-mapping`, approved on the branch `docs-structure-routing-approved`.

Where this file and `chemical_structure_routing.md` differ on a class name or a class route, this file wins; the design document was reconciled with it in the same commit. Every row whose `Decision needed?` cell was `YES` now reads `DECIDED 2026-10-08: <the answer> (Qnn, item N)`; `N` is the number of the answer in the 29-answer list of card T226 and `Qnn` the question of section (h), which is marked ANSWERED. Row ids are unchanged.

**Design document:** [chemical_structure_routing.md](chemical_structure_routing.md) (decisions D1-D18, per-route workflow, errata of the reference card, impact table, phase cards). This file holds the approved tables; the decision record (the 29 answers) is card [T226](remediation/tasks/T226-the-user-approves-the-label-mapping-and-the-iterative-nrps-list.md); the per-BGC result under this mapping is [chemical_structure_routing_impact.md](chemical_structure_routing_impact.md).

**Reference card:** the uploaded card 'core-enzyme routing for structure prediction (Tier A / Tier B)' of 2026-10-07, sections 3 (classes), 4 (matrix), 5 (gates) and 7 (roll-up). The card's section 3 table is completed here as the user decided (D8).

## How to read this file (approved)

- Every row has an id (`AS-` antiSMASH rule, `FB-` FunBGCeX label, `FBS-` FunBGCeX syntax rule, `FBX-` FunBGCeX string seen on this host, `FG-` f-BGM family, `HY-` hybrid handling, `SG-` signal not used, `SK-` SKIP loci, `NM-` name collision, `SF-` scaffold-vs-tailoring, `DP-` tool disagreement pattern, `MP-` G3 matching step, `IT-` G3 candidate, `NC-` collinear contrast, `CC-` canonical class). The user answered by id and question (2026-10-08: all 29 recommendations approved).
- Column `Decision needed?`: `no` means the row follows the card's table, a decision of the user (D4-D14) or a plain consequence of the tool's own definition. `DECIDED 2026-10-08: ... (Qnn, item N)` marks a row that needed a decision and records it; the question is in section (h), marked ANSWERED, and `item N` is the answer's number in card T226. Rows that share a policy share one question.
- `Route (core level)` is the route of that one core enzyme, before the locus roll-up (D5: REVIEW > B_CLASS > B_HOMOLOGY > A_PARTIAL > A_ASSEMBLE). `A_ASSEMBLE (gated)` means the label only nominates the class and the architecture gate G1-G6 decides (card rule R2).
- Host data (read only, 116 BGCs): `D` = demo NC_007199.1 (A. fumigatus Af293 chromosome 6, 9 BGCs), `D2` = demo NC_007198.1 (1), `R` = Rickiella_edulis (39), `G` = GCF_000585535.1 (67). `D009` is BGC_009 of the demo, `G052` is BGC_052 of GCF_000585535.1. These are the reports of R1 (`origin/main` 08f2f0b, 2026-10-07).
- Versions read: antiSMASH 8.0.4 (`hmm_detection/cluster_rules/{strict,relaxed,loose}.txt`, `data/hmmdetails.txt`), FunBGCeX 1.0.1 (`CoreAnnotation.py`, `BGfinder.py`, `data/HTML/classification.html`, `data/proteins.csv`), f-BGM (clone `third_party/fbgm`, commit 1d5430b, `model/f-BGM/core_enzyme_list.npy`), MIBiG 4.0 JSON (and 5.0rc1 for comparison), the shipped KnownClusterBlast 4.0 database. None of it was changed.

Decisions in force (the user's answers of 2026-10-08): D4 analog = record the hit only; D5 roll-up REVIEW > B_CLASS > B_HOMOLOGY > A_PARTIAL > A_ASSEMBLE; D6 an NRPS gate failure from the iterative signature goes to B_HOMOLOGY, any other failure to REVIEW; D7 G1 = at least 2 A-T modules, initiation module counted, REVIEW when antiSMASH and FunBGCeX disagree; D8 this table is completed; D9 G3 = curated MIBiG accessions matched against the top hit, no match passes with `iterative_risk='unknown'`; D10 CoreFinder and BGC-MAC votes never set a route, routes come from antiSMASH, FunBGCeX and f-BGM; D11 RiPP is A_PARTIAL without SMILES; D12 NRPS-like is A_PARTIAL without SMILES; D14 SKIP only means no structure routing (BGC-level tools still run). T204 (a cluster whose any-tool raw class names HR-PKS or NR-PKS is bypassed) is subsumed: HR-, NR- and PR-PKS and the PKS part of PKS-NRPS are B_HOMOLOGY here. Added by the same day's later answers: D15 `hint_smiles`, D16 NRPS integrity `not_assessed`, D17 any predictor's call counts for G5, and D18 the 29 answers of the approval, which are what this file records (item numbers in the `Decision needed?` cells).

## Canonical classes (CC-01 to CC-26)

**All 26 classes are approved**, with the routes of the table (the 9 added classes by items 18 to 29: CDPS item 22, PHOSPHONATE item 23, OTHER_FUNGAL_REPORTED item 25, PT_TAILORING item 21, TERPENE_PRECURSOR item 20, NRPS_BACTERIAL_TYPE / RIPP_BACTERIAL_TYPE / OTHER_BACTERIAL_TYPE item 19 and 27, PRIMARY_OR_ACCESSORY item 26). The names below are the ones the code and the design document use. The card's classes are kept (17, counting its PKS_HR / PKS_PR / PKS_NR row as three) and 9 are added where the data need them (origin `new` = not in the card). `Scaffold` says whether the class forms the product's scaffold (section e). The count columns give the rows of sections (a) to (c) that map to the class; `host BGCs` is the number of the 116 BGCs where at least one routing-tool label maps to it.

| id | class | origin | scaffold | route (core level) | meaning | AS rules | FB labels | FG | host BGCs |
|---|---|---|---|---|---|---|---|---|---|
| CC-01 | `NRPS_MODULAR` | card | yes | A_ASSEMBLE if G1-G6 pass; else B_HOMOLOGY (G3 iterative signature: the curated MIBiG list, the FunBGCs list G3b or the antiSMASH label NRP-metallophore; G3 decides when another gate fails too) or REVIEW (any other failure) | NRPS with several A-T(-C) modules; a label only nominates it, the architecture gate decides | 2 | 1 | 1 | 7 |
| CC-02 | `NRPS_ITERATIVE` | card | yes | B_HOMOLOGY | NRPS whose modules are reused: set by G3 (curated MIBiG list) or by the polymerase labels ePLS / NAPAA | 1 | 1 | 0 | 0 |
| CC-03 | `NRPS_LIKE` | card | yes | A_PARTIAL | single adenylating enzyme (A-T-R, A-T-TE ...): substrate only, no SMILES (D12); on one gene with an NRPS call of another tool the domain order decides (item 2) | 1 | 1 | 0 | 16 |
| CC-04 | `NRPS_BACTERIAL_TYPE` | new | yes | REVIEW | bacterial NRPS-adjacent pathway profile (thioamide-NRP) | 1 | 0 | 0 | 0 |
| CC-05 | `PKS_HR` | card | yes | B_HOMOLOGY | highly reducing iterative type I PKS (DH present) | 0 | 1 | 0 | 12 |
| CC-06 | `PKS_PR` | card | yes | B_HOMOLOGY | partially reducing iterative type I PKS (TH present) | 0 | 1 | 0 | 0 |
| CC-07 | `PKS_NR` | card | yes | B_HOMOLOGY | non-reducing iterative type I PKS (PT, no KR) | 0 | 1 | 0 | 3 |
| CC-08 | `PKS_T1_UNRESOLVED` | card | yes | B_HOMOLOGY | type I PKS whose reduction class is not resolved (T1PKS, PKS-like of FunBGCeX, f-BGM PKS) | 1 | 1 | 1 | 17 |
| CC-09 | `PKS_NRPS_FUSED` | card | yes | B_HOMOLOGY (PKS part) + A_PARTIAL (NRPS module) | one protein with KS and A domains (PKS-NRPS or NRPS-PKS) | 0 | 2 | 1 | 1 |
| CC-10 | `PKS_NRPS_MODULAR` | card | yes | REVIEW | several KS modules and several C-A-T modules in collinear order; derived from architecture only, no tool label maps here | 0 | 0 | 0 | 0 |
| CC-11 | `PKS_T3` | card | yes | B_HOMOLOGY | type III PKS (chalcone-synthase-like) | 1 | 1 | 0 | 1 |
| CC-12 | `PKS_BACTERIAL_TYPE` | card | yes | REVIEW | type II, trans-AT, HR-T2PKS and other bacterial PKS profiles in a fungal genome | 12 | 0 | 0 | 0 |
| CC-13 | `TERPENE_SYNTHASE` | card | yes | B_CLASS | terpene cyclase or chimeric (prenyltransferase-cyclase) terpene synthase | 1 | 13 | 2 | 23 |
| CC-14 | `TERPENE_PRECURSOR` | new | no | SKIP when alone (item 20); excluded from the roll-up | prenyl diphosphate synthase (FPPS/GGPS-like): supplies the precursor, forms no scaffold | 1 | 1 | 1 | 5 |
| CC-15 | `INDOLE_DMATS` | card | no | B_CLASS when alone; excluded from the roll-up when another scaffold-forming core exists (item 18) | dimethylallyl tryptophan synthase (DMATS) and indole prenyltransferases: a tailoring core | 1 | 1 | 0 | 1 |
| CC-16 | `PT_TAILORING` | new | no | REVIEW when alone (item 21); excluded from the roll-up when another scaffold-forming core exists | UbiA-, PaxC-, CosA-type and unspecified aromatic prenyltransferases | 0 | 3 | 1 | 8 |
| CC-17 | `RIPP_FUNGAL` | card | yes | A_PARTIAL if a precursor ORF is found, else REVIEW; no SMILES (D11) | fungal RiPP (ustiloxin/dikaritin type: POP/UstH peptidase, UstY-like monooxygenase, KexB-cleaved precursor) | 2 | 1 | 0 | 6 |
| CC-18 | `RIPP_BACTERIAL_TYPE` | new | yes | REVIEW | RiPP classes defined by bacterial/archaeal profiles (lanthipeptides, lasso peptides, YcaO, RRE ...) | 31 | 0 | 0 | 0 |
| CC-19 | `ICS` | card | yes | B_CLASS | isocyanide synthase (DIT1_PvcA / PF05141) | 2 | 1 | 0 | 3 |
| CC-20 | `CDPS` | new | yes | B_CLASS | cyclodipeptide synthases (tRNA-dependent), incl. fungal and arginine-containing ones | 3 | 1 | 0 | 0 |
| CC-21 | `PHOSPHONATE` | new | yes | B_CLASS | PEP mutase: first, scaffold-defining step of phosphonate natural products | 2 | 1 | 0 | 1 |
| CC-22 | `OTHER_FUNGAL_REPORTED` | new | yes | B_CLASS | small-molecule pathway whose own rule cites fungal literature (3-nitropropanoic acid, cytokinin) | 2 | 0 | 0 | 0 |
| CC-23 | `OTHER_BACTERIAL_TYPE` | new | yes | REVIEW | bacterial/archaeal pathway profile (non-PKS/NRPS/RiPP/terpene) in a fungal genome | 34 | 0 | 0 | 4 |
| CC-24 | `PRIMARY_OR_ACCESSORY` | new | no | SKIP | primary-metabolism-adjacent or accessory profile (loose rules): no secondary-metabolite scaffold | 5 | 0 | 0 | 0 |
| CC-25 | `NO_CORE` | card | no | SKIP | locus with no core enzyme (f-BGM Other, anchor-only loci) | 0 | 0 | 1 | 17 |
| CC-26 | `OTHER` | card | no | REVIEW | safety net: a label not in the locked vocabulary (a test requires 0 of them for antiSMASH 8.0.4 / FunBGCeX 1.0.1 / f-BGM) | 0 | 0 | 0 | 0 |

Rows mapped: 103 antiSMASH rules, 32 FunBGCeX labels, 8 f-BGM labels (7 families + `Other`) = 143. A unit test requires that no label of the locked vocabularies falls on `OTHER` (CC-26) and that every label of a committed snapshot of antiSMASH 8.0.4 / FunBGCeX 1.0.1 / f-BGM is classified; a label outside the vocabulary at run time gives REVIEW plus a `chemical_structure_warnings` entry, never a fetch or a failed run (item 7), instead of the card's 'fail the build on any rule missing', which would fail on day one (R1 section 4).

## (a) antiSMASH 8.0.4: all 103 rules

Source of truth: the rule files, not `--help-showall` (it lists no rule names) and not the region JSON (it lists only the rules that fired). 90 rules are `strict`, 7 add at `relaxed`, 6 add at `loose`: 97 are active at the default level (the repo passes no `--hmmdetection-strictness`, `mining.py:530-590`, so the default `relaxed` of antiSMASH applies; card rule R8 holds today as a default, not as a pinned option). The 6 loose-only rules are marked. Rules are grouped by the CATEGORY of the rule file; `Host BGCs` lists the BGCs where the rule fired in the 116 BGCs.

Mapping principle: the class is what makes the SCAFFOLD (the enzyme function), read from the rule's conditions and profile descriptions in `hmmdetails.txt`, not from the rule's name. A rule defined only by bacterial or archaeal profiles (its own examples and citations are bacterial) that fires in a fungal genome goes to a `*_BACTERIAL_TYPE` class with REVIEW, the way the card treats `PKS_BACTERIAL_TYPE`; a rule whose own examples or citations are fungal gets a fungal class; primary-metabolism-adjacent or accessory profiles get SKIP. Where a rule is a judgment call the `Decision needed?` cell says so.

### How an antiSMASH product list becomes per-core classes (hybrids)

| id | fact | handling (approved) | source | Decision needed? |
|---|---|---|---|---|
| HY-01 | antiSMASH writes a LIST of products per region (`areas[].products`), for example `['NRPS','terpene']`, `['terpene','T1PKS']`, `['T1PKS','indole','terpene']`, `['NRP-metallophore','NRPS']`; the order varies and there is never a 'PKS-NRPS' product or a '+'. The repo joins the list with `, ` into `raw_class` (`parsers/antismash.py:189`). | Split the list into rule names; never use the joined string or the order. | R1 section 4 'Hybrids' | no |
| HY-02 | Each rule name nominates a canonical class for the REGION. It does not say which gene carries it. | A rule name is a candidate, never a route (card rule R2). | card section 2 | no |
| HY-03 | The class of each CORE GENE comes from that gene's own evidence: `aSDomain` / `aSModule` features of the region GenBank (KS, AT, DH, KR, PT, AMP-binding, Condensation, PCP, TE/TD), `gene_kind` and `sec_met_domain`; for FunBGCeX the per-protein `core` and domain order; for f-BGM the per-gene labels. | KS and A domains on one protein = `PKS_NRPS_FUSED`; KS on one protein and A on another = two cores, `PKS_*` and `NRPS_*` (`mixed_locus`). | R1 section 5; `parsers/antismash.py:301-312` | no |
| HY-04 | Host examples: R007 has antiSMASH `['NRPS','T1PKS']` and FunBGCeX `PKS-NRPS` on the single protein RICKED_000925 (KS-AT-DH-KR-ACP-C-A-T-R/DKC); D009 `['T1PKS','terpene']` is FunBGCeX HR-PKS + TC (Pyr4) on separate genes; G014 `['T1PKS','indole','terpene']` is NR-PKS + TC (SHC/OSC) + PT (DMATS); D007 `['NRPS','terpene']` is NRPS + chimeric TS. | R007 -> `PKS_NRPS_FUSED`; D009, G014, D007 -> one core per gene and the locus follows D5 (B_CLASS). | R1 section 6.1 | no |
| HY-05 | Two rules name more than one thing: `isocyanide-nrp` (an ICS core plus an NRPS-like core) and `NRP-metallophore` (an NRPS plus a siderophore enzyme such as Orn_monoox nearby). | Shown in the class column of their rows. | rule files, strict.txt:845, 781 | no |

### PKS category (14 rules)

| id | rule | host BGCs | canonical class | route (core level) | reason and source | Decision needed? |
|---|---|---|---|---|---|---|
| AS-001 | `benzoxazole` (strict) | - | `PKS_BACTERIAL_TYPE` | REVIEW | KSIII + adenylation + carrier + amidohydrolase: benzoxazole pathway. Examples in the rule file: 3 Bacteria. (strict.txt:5) | no |
| AS-002 | `T1PKS` (strict) | 17: D009 R003 R006 R007 R014 R016 R018 R019 R020 R022 R024 R026 R030 R032 G012 G014 G038 | `PKS_T1_UNRESOLVED` | B_HOMOLOGY | cis-AT type I PKS = PKS_AT + KS; label alone cannot tell HR/NR/PR, so refine by FunBGCeX class or antiSMASH KS subtype (on this host's region files: 16 Iterative-KS, 1 Hybrid-KS, 0 Modular-KS). Rule file gives no example. (strict.txt:17) | no |
| AS-003 | `T2PKS` (strict) | - | `PKS_BACTERIAL_TYPE` | REVIEW | type II ketosynthase + chain-length factor (card row PKS_BACTERIAL_TYPE). Examples in the rule file: 1 Bacteria. (strict.txt:24) | no |
| AS-004 | `T3PKS` (strict) | 1: G045 | `PKS_T3` | B_HOMOLOGY | chalcone/stilbene synthase-like type III PKS (Pfam Chal_sti_synt N/C); same enzyme as FunBGCeX T3PKS. Rule file gives no example. (strict.txt:33) | no |
| AS-005 | `transAT-PKS` (strict) | - | `PKS_BACTERIAL_TYPE` | REVIEW | stand-alone trans-AT (PKS_AT without KS) plus an ATd+KS or tra_KS+PP-binding CDS; card row PKS_BACTERIAL_TYPE; SMIPS 'trans-AT' anchors are a different signal (section d). Examples in the rule file: 2 Bacteria. (strict.txt:40) | no |
| AS-006 | `hglE-KS` (strict) | - | `PKS_BACTERIAL_TYPE` | REVIEW | heterocyst glycolipid synthase-like KS (hglE or hglD). Examples in the rule file: 1 Bacteria. (strict.txt:55) | no |
| AS-007 | `prodigiosin` (strict) | - | `PKS_BACTERIAL_TYPE` | REVIEW | non-traditional prodigiosin PKS (PPDK_N + AMP-binding + PP-binding + PKS_KS). Examples in the rule file: 1 Bacteria. (strict.txt:73) | no |
| AS-008 | `PpyS-KS` (strict) | - | `PKS_BACTERIAL_TYPE` | REVIEW | PPY-like specific ketosynthase (PpyS). Examples in the rule file: 1 Bacteria. (strict.txt:81) | no |
| AS-009 | `arylpolyene` (strict) | - | `PKS_BACTERIAL_TYPE` | REVIEW | aryl polyene ketosynthases (APE_KS1 or APE_KS2). Rule file gives no example. (strict.txt:89) | no |
| AS-010 | `ladderane` (strict) | - | `PKS_BACTERIAL_TYPE` | REVIEW | radical SAM PF04055 + hr-t2pks-ksa (ladderane lipids). Examples in the rule file: 1 Bacteria. (strict.txt:96) | no |
| AS-011 | `HR-T2PKS` (strict) | - | `PKS_BACTERIAL_TYPE` | REVIEW | 'Highly reducing PKS type II' (hr-t2pks-ksa + t2fas/ketoacyl-synt); the name has no relation to the fungal HR-PKS (card row PKS_BACTERIAL_TYPE). Examples in the rule file: 2 Bacteria. (strict.txt:114) | no |
| AS-012 | `PUFA` (strict) | - | `PKS_BACTERIAL_TYPE` | REVIEW | PUFA synthase ketosynthase (PUFA_KS). Rule file gives no example. (strict.txt:124) | no |
| AS-013 | `PKS-like` (relaxed) | - | `PKS_BACTERIAL_TYPE` | REVIEW | relaxed catch-all: t2pks2 (type II ketosynthase model 2) or ksIII (CerJ-like KSIII), not a type I PKS. Rule file gives no example. (relaxed.txt:15) | DECIDED 2026-10-08: yes: PKS-like (antiSMASH) is PKS_BACTERIAL_TYPE, REVIEW (Q20, item 29) |
| AS-014 | `transAT-PKS-like` (relaxed) | - | `PKS_BACTERIAL_TYPE` | REVIEW | relaxed: ATd + KS without AT, i.e. a partial trans-AT cluster. Rule file gives no example. (relaxed.txt:23) | no |

### NRPS category (11 rules)

| id | rule | host BGCs | canonical class | route (core level) | reason and source | Decision needed? |
|---|---|---|---|---|---|---|
| AS-015 | `NRPS` (strict) | 6: D007 D008 R007 R027 G019 G052 | `NRPS_MODULAR` | A_ASSEMBLE (gated G1-G6) | Condensation + (AMP-binding or A-OX) on one CDS, minus the fungal lysine enzyme; nominates NRPS_MODULAR, the gate G1-G6 decides (card sections 3-5). Rule file gives no example. (strict.txt:138) | no |
| AS-016 | `CDPS` (strict) | - | `CDPS` | B_CLASS | tRNA-dependent cyclodipeptide synthase (Pfam PF16715); a ribosome-independent dipeptide, no A-domain architecture. Examples in the rule file: 1 Bacteria. (strict.txt:147) | DECIDED 2026-10-08: yes: class CDPS added, B_CLASS (Q13, item 22) |
| AS-017 | `fungal_CDPS` (strict) | - | `CDPS` | B_CLASS | fungal cyclodipeptide synthase profile CDPS_fung. Examples in the rule file: 1 Fungi (Kluyveromyces lactis). (strict.txt:156) | DECIDED 2026-10-08: yes: class CDPS added, B_CLASS (Q13, item 22) |
| AS-018 | `RCDPS` (strict) | - | `CDPS` | B_CLASS | fungal arginine-containing CDPS (rcdps.hmm; doi:10.1038/s41589-022-01246-6). Examples in the rule file: 1 Fungi (Aspergillus thermomutatus). (strict.txt:165) | DECIDED 2026-10-08: yes: class CDPS added, B_CLASS (Q13, item 22) |
| AS-019 | `thioamide-NRP` (strict) | - | `NRPS_BACTERIAL_TYPE` | REVIEW | ATP-grasp + AMP-binding + PP-binding + DUF98: polythioamide antibiotics (doi:10.1002/anie.201807970). Examples in the rule file: 1 Bacteria. (strict.txt:174) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-020 | `NAPAA` (strict) | - | `NRPS_ITERATIVE` | B_HOMOLOGY | AMP-binding + TIGR02353 (non-alpha poly-amino-acid condensation domain): epsilon-poly-L-lysine-type polymerases; the rule example is bacterial but the fungal Epls (BBU42014.1) scores 532 on TIGR02353 and 251 on AMP-binding in my hmmsearch, and makes chains of 28-34 residues (doi:10.3390/molecules25051032). Examples in the rule file: 1 Bacteria. (strict.txt:185) | DECIDED 2026-10-08: yes: NAPAA and ePLS are NRPS_ITERATIVE, B_HOMOLOGY (Q15, item 24) |
| AS-021 | `mycosporine` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | DHQ synthase + O-methyltransferase + ATP-grasp: mycosporine-like amino acids (doi:10.1128/AEM.00727-14); an ATP-grasp amide ligase, not an adenylation/condensation NRPS, despite the NRPS category. Examples in the rule file: 2 Bacteria. (strict.txt:195) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-022 | `NRP-metallophore` (strict) | 2: R027 G019 | `NRPS_MODULAR` (siderophore-flagged) | B_HOMOLOGY (G3 fails by label, item 13: the NRPS cores of the region take B_HOMOLOGY; a protein nominated only by this rule, the siderophore enzyme with no A or C domain, is a component of the pathway and not a core) | C + A domain with a hydroxamate/catecholate siderophore enzyme nearby (rule line 788-796: Orn_monoox, Lys_monoox, VibH_like ...); in fungi this is the sidA-type hydroxamate siderophore locus (R027, G019), the best-documented iterative NRPS family. Examples in the rule file: 2 Bacteria. (strict.txt:781) | DECIDED 2026-10-08: yes: NRP-metallophore on a fungal NRPS fails G3 by label (B_HOMOLOGY) (Q03, item 13) |
| AS-023 | `isocyanide-nrp` (strict) | 1: G028 | `ICS` (+ `NRPS_LIKE`) | B_CLASS (ICS core) + A_PARTIAL (NRPS-like core) | DIT1_PvcA + at least 2 of AMP-binding / PP-binding / Transferase: an ICS core plus an NRPS-like core (fungal, doi:10.1128/mBio.00785-18); per-core classes ICS (B_CLASS) + NRPS_LIKE (A_PARTIAL). Examples in the rule file: 1 Fungi (Aspergillus fumigatus). (strict.txt:845) | no |
| AS-024 | `NRPS-like` (relaxed) | 13: D003 D006 R009 R010 R025 R028 G010 G022 G024 G025 G039 G042 G050 | `NRPS_LIKE` | A_PARTIAL | relaxed: (PP-binding or NAD_binding_4) + (AMP-binding or A-OX) on one CDS = single A-T(-R) enzyme; card row NRPS_LIKE. Rule file gives no example. (relaxed.txt:5) | no |
| AS-025 | `lysine` (loose-only, inactive at relaxed) | - | `PRIMARY_OR_ACCESSORY` | SKIP | loose: alpha_am_amid = L-aminoadipate-semialdehyde dehydrogenase, the fungal lysine biosynthesis enzyme that the NRPS rules explicitly exclude. Examples in the rule file: 1 Fungi (Saccharomyces cerevisiae). (loose.txt:34) | DECIDED 2026-10-08: SKIP (Q17, item 26) |

### terpene category (3 rules)

| id | rule | host BGCs | canonical class | route (core level) | reason and source | Decision needed? |
|---|---|---|---|---|---|---|
| AS-026 | `terpene` (strict) | 19: D001 D007 D009 R002 R004 R005 R006 R011 R012 R015 R017 R021 R029 R033 G004 G014 G034 G035 G047 | `TERPENE_SYNTHASE` | B_CLASS | type 1/2 terpene synthase, UbiA-type TS, Pyr4-type TS, plus phytoene/lycopene-cyclase carotenoid enzymes; card row TERPENE_SYNTHASE. Rule file gives no example. (strict.txt:206) | no |
| AS-027 | `terpene-precursor` (relaxed) | 5: R008 R023 R031 G007 G049 | `TERPENE_PRECURSOR` | SKIP alone (not in roll-up) | relaxed: PT_FPPS_like and not PT_HPP = FPPS/GGPS-like prenyl diphosphate synthase; rule SUPERIORS = terpene, so it only survives when no terpene synthase is found nearby. Rule file gives no example. (relaxed.txt:76) | DECIDED 2026-10-08: SKIP (Q11, item 20) |
| AS-028 | `quinone_isoprenoid_chain` (loose-only, inactive at relaxed) | - | `PRIMARY_OR_ACCESSORY` | SKIP | loose: PT_HPP, the prenyltransferase of the CoQ/menaquinone side chain. Examples in the rule file: 1 Fungi (Saccharomyces cerevisiae). (loose.txt:42) | DECIDED 2026-10-08: SKIP (Q17, item 26) |

### saccharide category (2 rules)

| id | rule | host BGCs | canonical class | route (core level) | reason and source | Decision needed? |
|---|---|---|---|---|---|---|
| AS-029 | `oligosaccharide` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | three or more glycosyltransferases with one secondary-metabolite-related GT scoring >= 150 (MGT profile); no fungal example or citation in the rule. Rule file gives no example. (strict.txt:654) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-030 | `saccharide` (loose-only, inactive at relaxed) | - | `PRIMARY_OR_ACCESSORY` | SKIP | loose: clusterfinder glycosyltransferase/sugar-enzyme set; cell-wall and glycosylation genes are primary metabolism in fungi. Rule file gives no example. (loose.txt:6) | DECIDED 2026-10-08: SKIP (Q17, item 26) |

### RiPP category (33 rules)

| id | rule | host BGCs | canonical class | route (core level) | reason and source | Decision needed? |
|---|---|---|---|---|---|---|
| AS-031 | `atropopeptide` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | atropopeptide P450 (doi:10.1039/d4sc03469d). Examples in the rule file: 3 Bacteria. (strict.txt:216) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-032 | `lanthipeptide-class-i` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | LanB-type dehydratase + LanC-like cyclase (class I lanthipeptides). Examples in the rule file: 1 Bacteria. (strict.txt:230) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-033 | `lanthipeptide-class-ii` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | LanM-type (LANC_like + DUF4135). Examples in the rule file: 1 Bacteria. (strict.txt:246) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-034 | `lanthipeptide-class-iii` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | LanKC-type (micKC). Examples in the rule file: 1 Bacteria. (strict.txt:254) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-035 | `lanthipeptide-class-iv` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | LanL-type (LANC_like + Pkinase). Examples in the rule file: 1 Bacteria. (strict.txt:263) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-036 | `lanthipeptide-class-v` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | glycosylated lanthipeptide/linaridin hybrids (APH + HopA1). Examples in the rule file: 1 Bacteria. (strict.txt:273) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-037 | `lipolanthine` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | micKC + flavoprotein, lipolanthines (doi:10.1038/s41589-018-0068-6). Examples in the rule file: 1 Bacteria. (strict.txt:282) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-038 | `azole-containing-RiPP` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | YcaO-dependent thiopeptides and linear azol(in)e peptides. Examples in the rule file: 3 Bacteria. (strict.txt:294) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-039 | `thioamitides` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | YcaO + TfuA thioamitides (doi:10.1093/nar/gkz192). Examples in the rule file: 1 Bacteria. (strict.txt:319) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-040 | `linaridin` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | cypemycin-type linaridins. Examples in the rule file: 2 Bacteria. (strict.txt:328) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-041 | `cyanobactin` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | cyanobactin protease and precursor profiles. Examples in the rule file: 2 Bacteria. (strict.txt:337) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-042 | `glycocin` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | glycocin and sublancin profiles. Rule file gives no example. (strict.txt:348) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-043 | `lassopeptide` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | lasso peptide cyclase (Asn-synthetase-like), microcin J25 profiles. Rule file gives no example. (strict.txt:355) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-044 | `sactipeptide` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | subtilosin and thuricin radical SAM profiles. Rule file gives no example. (strict.txt:364) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-045 | `bottromycin` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | botH (bottromycin methyltransferase). Rule file gives no example. (strict.txt:373) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-046 | `microviridin` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | microviridin ATP-grasp ligases (mvd, mvnA). Rule file gives no example. (strict.txt:380) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-047 | `proteusin` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | polytheonamide-like rSAM or nitrile-hydratase-like leader peptide. Examples in the rule file: 2 Bacteria. (strict.txt:387) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-048 | `ranthipeptide` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | SCIFF precursors or rSAM-SPASM with an RRE. Examples in the rule file: 1 Bacteria. (strict.txt:412) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-049 | `redox-cofactor` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | rSAM-SPASM + RRE + a PQQ-C-like or mycofactocin-system profile (TIGR02111, TIGR03966): bacterial. Examples in the rule file: 2 Bacteria. (strict.txt:428) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-050 | `darobactin` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | darobactin precursor or rSAM. Examples in the rule file: 1 unresolved (?). (strict.txt:438) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-051 | `triceptide` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | rSAM triceptide maturases and precursors (doi:10.1021/jacs.2c00521). Examples in the rule file: 4 Bacteria. (strict.txt:446) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-052 | `archaeal-RiPP` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | rSAM_pep_methan + methano_modCys (doi:10.1021/jacs.2c00521, Fig S3). Examples in the rule file: 1 Archaea. (strict.txt:460) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-053 | `epipeptide` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | D-amino-acid-containing RiPPs (TIGR04078 + yydH). Examples in the rule file: 1 Bacteria. (strict.txt:469) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-054 | `cyclic-lactone-autoinducer` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | agrD-like precursors or AgrB. Examples in the rule file: 1 Bacteria. (strict.txt:477) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-055 | `spliceotide` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | plpX-type spliceases (TIGR04103 + TIGR03798). Examples in the rule file: 1 Bacteria. (strict.txt:485) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-056 | `RaS-RiPP` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | streptide-like thioether RiPPs (PF04055 + TIGR01716, doi:10.1021/jacs.8b11060). Examples in the rule file: 2 Bacteria. (strict.txt:493) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-057 | `fungal-RiPP` (strict) | - | `RIPP_FUNGAL` | A_PARTIAL (precursor ORF) else REVIEW | POP or UstH peptidase + p450 or TP_methylase (or DUF3328 + peptidase): fungal RiPP (ustiloxin/dikaritin) maturation enzymes; card row RIPP_FUNGAL. Rule file gives no example. (strict.txt:504) | DECIDED 2026-10-08: REVIEW when there is no precursor ORF (Q19, item 28) |
| AS-058 | `guanidinotides` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | pgm1 + pgm_amidino, RiPP fused with a non-ribosomal peptide. Rule file gives no example. (strict.txt:700) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-059 | `crocagin` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | PhyH + carbamoyltransferase of crocagins (doi:10.1002/anie.201612640). Examples in the rule file: 1 Bacteria. (strict.txt:772) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-060 | `methanobactin` (strict) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | DUF692 + MbnC (doi:10.1126/science.aap9437). Examples in the rule file: 1 Bacteria. (strict.txt:798) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-061 | `RiPP-like` (relaxed) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | relaxed fallback made of bacteriocin, DUF692, TIGR036xx and all_YcaO profiles. Rule file gives no example. (relaxed.txt:32) | DECIDED 2026-10-08: yes: RiPP-like is RIPP_BACTERIAL_TYPE, REVIEW (Q18, item 27) |
| AS-062 | `RRE-containing` (relaxed) | - | `RIPP_BACTERIAL_TYPE` | REVIEW | relaxed: any RiPP recognition element (ANY_RRE). Rule file gives no example. (relaxed.txt:53) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-063 | `fungal-RiPP-like` (loose-only, inactive at relaxed) | - | `RIPP_FUNGAL` | A_PARTIAL (precursor ORF) else REVIEW | loose: DUF3328 (UstYa/UstYb-like monooxygenase) alone; its SUPERIORS rule is fungal-RiPP. Rule file gives no example. (loose.txt:26) | DECIDED 2026-10-08: REVIEW when there is no precursor ORF (Q19, item 28) |

### other category (40 rules)

| id | rule | host BGCs | canonical class | route (core level) | reason and source | Decision needed? |
|---|---|---|---|---|---|---|
| AS-064 | `polyhalogenated-pyrrole` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | tetrabromopyrrole brominase pathway (doi:10.1073/pnas.1519695113). Examples in the rule file: 1 Bacteria. (strict.txt:63) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-065 | `leupeptin` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | leupeptin biosynthesis genes LeupA-D. Examples in the rule file: 2 Bacteria. (strict.txt:105) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-066 | `resorcinol` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | DarB (dialkyl)resorcinol-associated ketosynthase. Rule file gives no example. (strict.txt:131) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-067 | `blactam` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | BLS, CAS or tabtoxin profiles (clavulanic acid, carbapenem, tabtoxin-type beta-lactams); fungal penicillin comes from an ACV synthetase and is detected as NRPS. Rule file gives no example. (strict.txt:514) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-068 | `2dos` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | 2-deoxystreptamine aminoglycoside genes (DHQ_synthase_like, DegT_DnrJ_EryC1 ...). Examples in the rule file: 6 Bacteria. (strict.txt:523) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-069 | `amglyccycl` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | aminoglycoside/aminocyclitol genes (DOIS, ValA, strK ...). Rule file gives no example. (strict.txt:537) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-070 | `aminocoumarin` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | novobiocin-type aminocoumarin genes novH-K. Rule file gives no example. (strict.txt:548) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-071 | `azoxy-crosslink` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | azoxy pathway genes (doi:10.1021/acschembio.3c00632). Examples in the rule file: 1 Bacteria; 1 unresolved (?). (strict.txt:555) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-072 | `azoxy-dimer` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | azoxy pathway genes (doi:10.1021/acschembio.3c00632). Examples in the rule file: 1 Bacteria. (strict.txt:565) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-073 | `cytokinin` (strict) | - | `OTHER_FUNGAL_REPORTED` | B_CLASS | IPP transferase + lysine-decarboxylase-like (LOG); the rule cites a Fusarium pseudograminearum cytokinin (doi:10.1111/mpp.12593). Examples in the rule file: 1 Fungi (Fusarium pseudograminearum). (strict.txt:574) | DECIDED 2026-10-08: yes: class OTHER_FUNGAL_REPORTED added, B_CLASS (Q16, item 25) |
| AS-074 | `NI-siderophore` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | IucA/IucC-like NRPS-independent siderophore synthetase (doi:10.1111/1462-2920.14078); fungal NIS enzymes of the rhizoferrin type are not verified here. Examples in the rule file: 1 Bacteria. (strict.txt:584) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-075 | `ectoine` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | ectoine synthase (osmolyte). Rule file gives no example. (strict.txt:592) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-076 | `NAGGN` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | N-acetylglutaminylglutamine amide osmolyte (doi:10.1128/AEM.00686-10). Examples in the rule file: 1 Bacteria. (strict.txt:599) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-077 | `butyrolactone` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | AfsA-like gamma-butyrolactone autoinducer synthase. Rule file gives no example. (strict.txt:610) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-078 | `indole` (strict) | 1: G014 | `INDOLE_DMATS` | B_CLASS alone (not in roll-up with another core) | dmat (dimethylallyl tryptophan synthase) or indsynth (StaD-like) or indole_PTase (bacterial): in fungi it is the DMATS prenyltransferase (G014 co-occurs with FunBGCeX PT (DMATS)); card row INDOLE_DMATS. Rule file gives no example. (strict.txt:617) | DECIDED 2026-10-08: yes: DMATS is a tailoring core, left out of the roll-up when another scaffold-forming core exists; a DMATS-only locus is B_CLASS (Q02, item 18) |
| AS-079 | `lincosamides` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | lincosamide genes (SIS_2, GFO_IDH_MocA, PP-binding). Examples in the rule file: 1 Bacteria. (strict.txt:624) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-080 | `nucleoside` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | nucleoside antibiotic genes (LipM, LipV, TunD, pur6, nikJ ...). Rule file gives no example. (strict.txt:633) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-081 | `phosphoglycolipid` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | moenomycin-type genes (MoeO5, moeGT). Rule file gives no example. (strict.txt:640) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-082 | `melanin` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | MelC-like tyrosinase (melC); fungal melanins come from PKS (DHN) or laccase pathways. Rule file gives no example. (strict.txt:647) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-083 | `furan` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | MmyO-like protein or Pseudomonas avirulence D protein (mmyO, AvrD): methylenomycin-type furans. Rule file gives no example. (strict.txt:662) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-084 | `hserlactone` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | acyl-homoserine lactone synthase (quorum sensing). Rule file gives no example. (strict.txt:669) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-085 | `phenazine` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | phenazine gene phzB. Rule file gives no example. (strict.txt:676) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-086 | `phosphonate` (strict) | - | `PHOSPHONATE` | B_CLASS | PEP mutase (phosphonates profile) + a second pathway enzyme; fosfomycin-type rule (doi:10.1016/j.chembiol.2006.09.007); FunBGCeX PEPM is the fungal counterpart. Examples in the rule file: 1 Bacteria. (strict.txt:683) | DECIDED 2026-10-08: yes: class PHOSPHONATE added, B_CLASS (Q14, item 23) |
| AS-087 | `other` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | fallback for single profiles of pathways such as neocarzinostatin, frbD/fosfomycin, mitomycin, pyrrolnitrin and bacilysin. Rule file gives no example. (strict.txt:707) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-088 | `acyl_amino_acids` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | NasY N-acyl amino acid synthase. Examples in the rule file: 1 Bacteria. (strict.txt:715) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-089 | `PBDE` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | polybrominated diphenyl ether genes (FMO-like + p450 + DUF98). Examples in the rule file: 1 Bacteria. (strict.txt:724) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-090 | `polyyne` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | PP-binding + desaturases + FAAL + TE; both citations are about bacterial polyynes (doi:10.1038/s42003-022-03409-6, doi:10.1039/D3NP00059A). Examples in the rule file: 1 Bacteria. (strict.txt:732) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-091 | `betalactone` (strict) | 4: G015 G017 G031 G033 | `OTHER_BACTERIAL_TYPE` | REVIEW | HMGL-like + AMP-binding, 'beta-lactone protease inhibitor'; HMG-CoA-lyase-like plus acyl-CoA ligase also occur in primary metabolism, so on this host the 4 hits (G015 G017 G031 G033) carry no other core. Examples in the rule file: 1 Bacteria. (strict.txt:742) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-092 | `tropodithietic-acid` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | tropodithietic acid pathway (doi:10.1039/C4CC01924E). Examples in the rule file: 1 Bacteria. (strict.txt:751) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-093 | `pyrrolidine` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | anisomycin pathway (doi:10.1073/pnas.1701361114). Examples in the rule file: 1 Bacteria. (strict.txt:762) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-094 | `nitropropanoic_acid` (strict) | - | `OTHER_FUNGAL_REPORTED` | B_CLASS | NpaA (nitrosuccinic acid synthase) + NpaB; the rule cites 'How Fungi Biosynthesize 3-Nitropropanoic Acid' (doi:10.1021/acs.orglett.4c00758). Examples in the rule file: 1 Fungi (Aspergillus oryzae). (strict.txt:807) | DECIDED 2026-10-08: yes: class OTHER_FUNGAL_REPORTED added, B_CLASS (Q16, item 25) |
| AS-095 | `opine-like-metallophore` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | CntL/CntM staphylopine-type zincophores (doi:10.1128/mSystems.00554-20). Examples in the rule file: 1 Bacteria. (strict.txt:817) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-096 | `aminopolycarboxylic-acid` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | AesA, AesB and AesC aminopolycarboxylic acid siderophore genes (doi:10.1039/C8MT00009C). Examples in the rule file: 1 Bacteria. (strict.txt:826) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-097 | `isocyanide` (strict) | - | `ICS` | B_CLASS | cds(TauD and DIT1_PvcA): fungal isocyanide synthase cluster (rule cites doi:10.1093/nar/gkad573, 'fungal natural products'); card row ICS. Examples in the rule file: 1 Fungi (Aspergillus fumigatus). (strict.txt:835) | no |
| AS-098 | `hydrogen-cyanide` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | hcnABC (doi:10.1128/jb.182.24.6940-6949.2000). Examples in the rule file: 1 Bacteria. (strict.txt:854) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-099 | `hydroxytropolone` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | 7-hydroxytropolone-like genes (doi:10.1128/jb.00087-18); fungal tropolones are NR-PKS products. Examples in the rule file: 1 Bacteria. (strict.txt:864) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-100 | `deazapurine` (strict) | - | `OTHER_BACTERIAL_TYPE` | REVIEW | 7-deazapurine genes (GTP cyclohydrolase I, QueC, QueE; doi:10.1128/mmbr.00199-23). Examples in the rule file: 2 Bacteria. (strict.txt:875) | DECIDED 2026-10-08: REVIEW (Q10, item 19) |
| AS-101 | `phosphonate-like` (relaxed) | - | `PHOSPHONATE` | B_CLASS | relaxed: phosphonates-like PEP mutase profile (cutoff 275). Rule file gives no example. (relaxed.txt:67) | DECIDED 2026-10-08: yes: class PHOSPHONATE added, B_CLASS (Q14, item 23) |
| AS-102 | `fatty_acid` (loose-only, inactive at relaxed) | - | `PRIMARY_OR_ACCESSORY` | SKIP | loose: fatty acid synthase/FabH profiles. Rule file gives no example. (loose.txt:19) | DECIDED 2026-10-08: SKIP (Q17, item 26) |
| AS-103 | `halogenated` (loose-only, inactive at relaxed) | - | `PRIMARY_OR_ACCESSORY` | SKIP | loose: Trp_halogenase alone is a tailoring enzyme, not a scaffold. Rule file gives no example. (loose.txt:51) | DECIDED 2026-10-08: SKIP (Q17, item 26) |

## (b) FunBGCeX 1.0.1

The vocabulary is the `preference` dict of `BGfinder.py` / `CoreAnnotation.py` (32 labels, listed in upstream rank order, which is also the sort order of the output). The detection criteria are those of FunBGCeX's own 'Classification of Core Enzymes' page (`data/HTML/classification.html`). The repo parser reads the class from the `Core enzymes` column of `allBGCs.csv` and stores the whole string, not locus tags (`parsers/funbgcex.py:105-106`).

| id | label as written | host BGCs | canonical class | route (core level) | reason and source | Decision needed? |
|---|---|---|---|---|---|---|
| FB-01 | `PKS-NRPS` | 1: R007 | `PKS_NRPS_FUSED` | B_HOMOLOGY + A_PARTIAL (NRPS module) | KS + A on one protein, KS before A; last R domain is relabelled R/DKC (Rickiella RICKED_000925 KS-AT-DH-KR-ACP-C-A-T-R/DKC). Upstream criterion: PKS_KS + AA-adenyl-dom, KS before A | no |
| FB-02 | `NRPS-PKS` | - | `PKS_NRPS_FUSED` | B_HOMOLOGY + A_PARTIAL (NRPS module) | KS + A on one protein, A before KS; same split as PKS-NRPS (R1 marked this row inferred; 0 on this host). Upstream criterion: PKS_KS + AA-adenyl-dom, A before KS | no |
| FB-03 | `NR-PKS` | 3: R006 G012 G014 | `PKS_NR` | B_HOMOLOGY | KS + AT + ACP + PT without KR: iterative non-reducing PKS (SAT-KS-AT-PT-ACP-ACP-TE on RICKED_000722). Upstream criterion: PKS_KS + PKS_AT + ACP_PCP + fPKS_PT, without fPKS_KR and A | no |
| FB-04 | `PR-PKS` | - | `PKS_PR` | B_HOMOLOGY | KS + AT + ACP + TH: iterative partially reducing PKS (0 on this host). Upstream criterion: PKS_KS + PKS_AT + ACP_PCP + fPKS_TH, without A | no |
| FB-05 | `HR-PKS` | 12: D009 R003 R014 R016 R018 R019 R020 R022 R024 R026 R032 G038 | `PKS_HR` | B_HOMOLOGY | KS + AT + ACP + DH: iterative highly reducing PKS (AFUA_6G13930 KS-AT-DH-MT-KR-ACP). Upstream criterion: PKS_KS + PKS_AT + ACP_PCP + fPKS_DH, without A | no |
| FB-06 | `T3PKS` | 1: G045 | `PKS_T3` | B_HOMOLOGY | Chal_sti_synt_N or _C; same enzyme as antiSMASH T3PKS (G045 has both). Upstream criterion: Chal_sti_synt_N or Chal_sti_synt_C | no |
| FB-07 | `NRPS` | 5: D007 D008 R027 G019 G052 | `NRPS_MODULAR` | A_ASSEMBLE (gated G1-G6) | A with C or CT, no KS; nominates NRPS_MODULAR, gate decides (CT is the fungal terminal condensation domain, not a TE). Upstream criterion: AA-adenyl-dom + (NRPS_C or NRPS_CT), without PKS_KS | no |
| FB-08 | `chimeric TS` | 1: D007 | `TERPENE_SYNTHASE` | B_CLASS | Class I TC or PbcA TC + GGPS on one protein = bifunctional prenyltransferase-cyclase (D007, sesterfisherol locus). Upstream criterion: (Terpene_syn_C_2 or Terpene_synth_C or PbcA) + GGPS | no |
| FB-09 | `TC (Class1)` | 2: R012 R017 | `TERPENE_SYNTHASE` | B_CLASS | canonical class I terpene cyclase. Upstream criterion: Terpene_syn_C_2 or Terpene_synth_C, without GGPS | no |
| FB-10 | `TC (SHC/OSC)` | 6: D004 R001 R002 R039 G014 G059 | `TERPENE_SYNTHASE` | B_CLASS | squalene-hopene / oxidosqualene cyclase (triterpene scaffolds). Upstream criterion: SQHop_cyclase_N or _C | no |
| FB-11 | `TC (Tri5)` | 5: R011 R021 R029 R033 G035 | `TERPENE_SYNTHASE` | B_CLASS | Tri5-like (trichodiene-synthase-like) sesquiterpene cyclase. Upstream criterion: TRI5 | no |
| FB-12 | `TC (Pyr4)` | 3: D001 D009 R015 | `TERPENE_SYNTHASE` | B_CLASS | Pyr4-family membrane terpene cyclase of meroterpenoid pathways. Upstream criterion: Pyr4 | no |
| FB-13 | `TC (UbiA)` | - | `TERPENE_SYNTHASE` | B_CLASS | UbiA-like terpene synthase; NOT the prenyltransferase PT (UbiA) (0 on this host). Upstream criterion: UbiA_TC | no |
| FB-14 | `TC (PbcA)` | 1: R006 | `TERPENE_SYNTHASE` | B_CLASS | PbcA-like terpene synthase. Upstream criterion: PbcA, without GGPS | no |
| FB-15 | `TC (AstC)` | 1: G047 | `TERPENE_SYNTHASE` | B_CLASS | AstC-like terpene synthase. Upstream criterion: AstC (score > 250) | no |
| FB-16 | `TC (ABA3)` | - | `TERPENE_SYNTHASE` | B_CLASS | ABA3-like terpene synthase (0 on this host). Upstream criterion: ABA3 | no |
| FB-17 | `TC (AsR6)` | - | `TERPENE_SYNTHASE` | B_CLASS | AsR6-like terpene synthase (0 on this host). Upstream criterion: AsR6 | no |
| FB-18 | `TC (SalTPS)` | - | `TERPENE_SYNTHASE` | B_CLASS | SalTPS-like terpene synthase (0 on this host). Upstream criterion: SalTPS | no |
| FB-19 | `TC (VniA)` | - | `TERPENE_SYNTHASE` | B_CLASS | VniA-like terpene synthase (0 on this host). Upstream criterion: VniA (score > 50) | no |
| FB-20 | `TC (TriDTC)` | - | `TERPENE_SYNTHASE` | B_CLASS | TriDTC-like terpene synthase (0 on this host). Upstream criterion: TriDTC | no |
| FB-21 | `PT (UbiA)` | 7: D005 D009 R013 R036 R037 G005 G029 | `PT_TAILORING` | REVIEW alone (not in roll-up) | UbiA-like aromatic prenyltransferase; 7 BGCs here (D005 D009 R013 R036 R037 G005 G029); UbiA superfamily also holds the ubiquinone-pathway enzyme, so a lone hit is weak; not in the card. Upstream criterion: UbiA_PT | DECIDED 2026-10-08: REVIEW (Q12, item 21) |
| FB-22 | `PT (PaxC)` | - | `PT_TAILORING` | REVIEW alone (not in roll-up) | 'IPPS-type prenyltransferase' (FunBGCeX classification page); 0 on this host; not in the card. Upstream criterion: PaxC | DECIDED 2026-10-08: REVIEW (Q12, item 21) |
| FB-23 | `PT (DMATS)` | 1: G014 | `INDOLE_DMATS` | B_CLASS alone (not in roll-up with another core) | DMATS-type prenyltransferase (Trp_DMAT); card row INDOLE_DMATS; 1 BGC here (G014, with NR-PKS and TC). Upstream criterion: Trp_DMAT | DECIDED 2026-10-08: yes: DMATS is a tailoring core, left out of the roll-up when another scaffold-forming core exists; a DMATS-only locus is B_CLASS (Q02, item 18) |
| FB-24 | `PT (CosA)` | - | `PT_TAILORING` | REVIEW alone (not in roll-up) | CosA-like prenyltransferase (0 on this host); not in the card. Upstream criterion: CosA | DECIDED 2026-10-08: REVIEW (Q12, item 21) |
| FB-25 | `PPPS` | 1: G049 | `TERPENE_PRECURSOR` | SKIP alone (not in roll-up) | polyprenyl pyrophosphate synthase (GGPS hit without a terpene cyclase); FunBGCeX itself drops a BGC that consists of a single PPPS gene (`BGfinder.py`: `withPPPS and geneNum == 1`). Upstream criterion: GGPS, without Terpene_syn_C_2 / Terpene_synth_C / PbcA | DECIDED 2026-10-08: SKIP (Q11, item 20) |
| FB-26 | `RiPP PP` | 6: D002 R014 R035 G006 G043 G058 | `RIPP_FUNGAL` | A_PARTIAL (precursor ORF) else REVIEW | heuristic precursor peptide: predicted signal peptide, KexB-type repeats (KR/KK/RK/RR) and a UstY-like gene in the flank; the label IS the precursor ORF (6 BGCs here). Upstream criterion: signal peptide, repeats of >= 8-10 aa, UstY-like neighbour (classification page) | no |
| FB-27 | `RCDPS` | - | `CDPS` | B_CLASS | arginine-containing cyclodipeptide synthase (AnkA profile). Upstream criterion: AnkA | DECIDED 2026-10-08: yes: class CDPS added, B_CLASS (Q13, item 22) |
| FB-28 | `ICS` | 3: R038 G028 G056 | `ICS` | B_CLASS | isocyanide synthase (DIT1_PvcA); card row ICS. Upstream criterion: DIT1_PvcA | no |
| FB-29 | `PEPM` | 1: G037 | `PHOSPHONATE` | B_CLASS | phosphoenolpyruvate mutase (score > 100): first step of phosphonate pathways. Upstream criterion: PEP_mutase (score > 100) | DECIDED 2026-10-08: yes: class PHOSPHONATE added, B_CLASS (Q14, item 23) |
| FB-30 | `NRPS-like` | 14: D003 D006 R009 R010 R025 R028 R034 G010 G022 G024 G028 G039 G042 G054 | `NRPS_LIKE` | A_PARTIAL | A with R / TE / Transferase / ACP but no C, no KS: single A-T-R enzyme (14 BGCs here). Upstream criterion: AA-adenyl-dom + (fPKS_R or Thioesterase or Abhydrolase_3 or FSH1 or Transferase or ACP_PCP), without NRPS_C / NRPS_CT / PKS_KS | no |
| FB-31 | `PKS-like` | 2: R003 R030 | `PKS_T1_UNRESOLVED` | B_HOMOLOGY | KS + (AT or ACP) without DH/PT/TH: a type I PKS fragment or an unclassified one (R003, R030; R030 also carries an antiSMASH Iterative-KS); not the antiSMASH rule of the same name. Upstream criterion: PKS_KS + (PKS_AT or ACP_PCP), without fPKS_PT / fPKS_TH / fPKS_DH | no |
| FB-32 | `ePLS` | - | `NRPS_ITERATIVE` | B_HOMOLOGY | A + the terminal C-C-C domain, no KS: epsilon-poly-L-lysine synthetase, a processive polymerase (Epichloe festucae Epls, MIBiG BGC0002174). Upstream criterion: AA-adenyl-dom + NRPS_term_dom, without PKS_KS | DECIDED 2026-10-08: yes: NAPAA and ePLS are NRPS_ITERATIVE, B_HOMOLOGY (Q15, item 24) |

### Syntax of the label strings

| id | rule | example | consequence for the parser | source |
|---|---|---|---|---|
| FBS-1 | A BGC string has one label per core PROTEIN, joined by `, ` and sorted by the fixed upstream rank (the order of the table above). | `HR-PKS, TC (Pyr4), PT (UbiA)` | Split on commas outside parentheses; the order carries no meaning. | `BGfinder.py` (sort by `preference`, `", ".join`) |
| FBS-2 | Duplicates are kept: each is a different protein. | `NRPS, NRPS`, `HR-PKS, HR-PKS` | Count labels per string to count cores; do not de-duplicate before per-gene linking. | same |
| FBS-3 | Parentheses belong to the label. | `TC (Pyr4)`, `PT (UbiA)`, `TC (SHC/OSC)` | A split on `,` alone is safe here, a split on spaces is not; match the label whole. | `classification.html` |
| FBS-4 | One protein may carry two classes, joined by `,` WITHOUT a space in the per-protein file. | `ICS,NRPS-like` (G028, protein A1O5_05364: A-T-Transferase) | Split `,\s*` outside parentheses; the two classes belong to one gene. | `CoreAnnotation.py` (`",".join(coreList)`) |
| FBS-5 | The per-protein record is `<class>; <domain order>` (CDS qualifier `/core`, column `core` and `domain_organization` of `<genome>_analysis.csv`); the domain order exists only for proteins with KS or A. | `NRPS; A-T-C-A-T-E-C-A-T-CT` (AFUA_6G12080), `PKS-NRPS; KS-AT-DH-KR-ACP-C-A-T-R/DKC` | This is the architecture source for G1 and for NRPS vs NRPS-like; the repo does not parse it yet (phase 1). | R1 section 3(1) |
| FBS-6 | `chimeric TS` replaces `TC (Class1)` or `TC (PbcA)` plus `PPPS` when they sit on one protein; a BGC that consists of a single `PPPS` gene or a single `RiPP PP` gene is dropped by FunBGCeX itself. | `NRPS, chimeric TS` (D007) | No `PPPS` string can be a one-gene BGC. | `CoreAnnotation.py`, `BGfinder.py` |
| FBS-7 | `RiPP PP` is a heuristic: predicted signal peptide, KexB-type repeats (KR/KK/RK/RR) and a UstY-like gene in the flank; with no UstY-like gene the candidate is reset to `none` (default setting). | `RiPP PP` (6 BGCs here) | It is a precursor ORF, not an enzyme: RIPP_FUNGAL with the precursor condition met. | `BGfinder.py`, `classification.html` |
| FBS-8 | `--no_core` is accepted only with `-m target` or `-m pfam`; the repo runs mode `all`, so a BGC without a core cannot occur in `allBGCs.csv`. | - | NO_CORE never comes from FunBGCeX. | `main.py:57`; R1 section 3(1) |

### The 26 strings seen on this host

The 26 distinct strings of the 68 FunBGCeX entries of the 116 BGCs. `Locus (FunBGCeX alone)` applies D5 to the cores of that string only, with the exclusion of tailoring cores of section (e); the real locus route also takes antiSMASH and f-BGM into account.

| id | string | host BGCs | classes | core routes | locus (FunBGCeX alone) | Decision needed? |
|---|---|---|---|---|---|---|
| FBX-01 | `NRPS-like` | 13: D003 D006 R009 R010 R025 R028 R034 G010 G022 G024 G039 G042 G054 | `NRPS_LIKE` | NRPS-like: A_PARTIAL | A_PARTIAL | no |
| FBX-02 | `HR-PKS` | 8: R016 R018 R019 R020 R022 R026 R032 G038 | `PKS_HR` | HR-PKS: B_HOMOLOGY | B_HOMOLOGY | no |
| FBX-03 | `PT (UbiA)` | 6: D005 R013 R036 R037 G005 G029 | `PT_TAILORING` | PT (UbiA): REVIEW alone | REVIEW | DECIDED 2026-10-08: REVIEW (Q12, item 21) |
| FBX-04 | `RiPP PP` | 5: D002 R035 G006 G043 G058 | `RIPP_FUNGAL` | RiPP PP: A_PARTIAL (precursor ORF) else REVIEW | A_PARTIAL | no |
| FBX-05 | `TC (SHC/OSC)` | 5: D004 R001 R002 R039 G059 | `TERPENE_SYNTHASE` | TC (SHC/OSC): B_CLASS | B_CLASS | no |
| FBX-06 | `TC (Tri5)` | 5: R011 R021 R029 R033 G035 | `TERPENE_SYNTHASE` | TC (Tri5): B_CLASS | B_CLASS | no |
| FBX-07 | `NRPS` | 4: D007 R027 G019 G052 | `NRPS_MODULAR` | NRPS: A_ASSEMBLE (gated) | A_ASSEMBLE (gated) | no |
| FBX-08 | `ICS` | 2: R038 G056 | `ICS` | ICS: B_CLASS | B_CLASS | no |
| FBX-09 | `TC (Class1)` | 2: R012 R017 | `TERPENE_SYNTHASE` | TC (Class1): B_CLASS | B_CLASS | no |
| FBX-10 | `TC (Pyr4)` | 2: D001 R015 | `TERPENE_SYNTHASE` | TC (Pyr4): B_CLASS | B_CLASS | no |
| FBX-11 | `HR-PKS, HR-PKS` | 1: R024 | `PKS_HR` | HR-PKS: B_HOMOLOGY | B_HOMOLOGY | no |
| FBX-12 | `HR-PKS, PKS-like` | 1: R003 | `PKS_HR`; `PKS_T1_UNRESOLVED` | HR-PKS: B_HOMOLOGY; PKS-like: B_HOMOLOGY | B_HOMOLOGY | no |
| FBX-13 | `HR-PKS, RiPP PP` | 1: R014 | `PKS_HR`; `RIPP_FUNGAL` | HR-PKS: B_HOMOLOGY; RiPP PP: A_PARTIAL (precursor ORF) else REVIEW | B_HOMOLOGY | no |
| FBX-14 | `HR-PKS, TC (Pyr4), PT (UbiA)` | 1: D009 | `PKS_HR`; `TERPENE_SYNTHASE`; `PT_TAILORING` | HR-PKS: B_HOMOLOGY; TC (Pyr4): B_CLASS; PT (UbiA): REVIEW alone | B_CLASS | no |
| FBX-15 | `ICS, NRPS-like` | 1: G028 | `ICS`; `NRPS_LIKE` | ICS: B_CLASS; NRPS-like: A_PARTIAL | B_CLASS | no |
| FBX-16 | `NR-PKS` | 1: G012 | `PKS_NR` | NR-PKS: B_HOMOLOGY | B_HOMOLOGY | no |
| FBX-17 | `NR-PKS, TC (PbcA)` | 1: R006 | `PKS_NR`; `TERPENE_SYNTHASE` | NR-PKS: B_HOMOLOGY; TC (PbcA): B_CLASS | B_CLASS | no |
| FBX-18 | `NR-PKS, TC (SHC/OSC), PT (DMATS)` | 1: G014 | `PKS_NR`; `TERPENE_SYNTHASE`; `INDOLE_DMATS` | NR-PKS: B_HOMOLOGY; TC (SHC/OSC): B_CLASS; PT (DMATS): B_CLASS alone | B_CLASS | no |
| FBX-19 | `NRPS, NRPS` | 1: D008 | `NRPS_MODULAR` | NRPS: A_ASSEMBLE (gated) | A_ASSEMBLE (gated) | no |
| FBX-20 | `NRPS, chimeric TS` | 1: D007 | `NRPS_MODULAR`; `TERPENE_SYNTHASE` | NRPS: A_ASSEMBLE (gated); chimeric TS: B_CLASS | B_CLASS | no |
| FBX-21 | `PEPM` | 1: G037 | `PHOSPHONATE` | PEPM: B_CLASS | B_CLASS | no |
| FBX-22 | `PKS-NRPS` | 1: R007 | `PKS_NRPS_FUSED` | PKS-NRPS: B_HOMOLOGY + A_PARTIAL (NRPS module) | B_HOMOLOGY | no |
| FBX-23 | `PKS-like` | 1: R030 | `PKS_T1_UNRESOLVED` | PKS-like: B_HOMOLOGY | B_HOMOLOGY | no |
| FBX-24 | `PPPS` | 1: G049 | `TERPENE_PRECURSOR` | PPPS: SKIP alone | SKIP | DECIDED 2026-10-08: SKIP (Q11, item 20) |
| FBX-25 | `T3PKS` | 1: G045 | `PKS_T3` | T3PKS: B_HOMOLOGY | B_HOMOLOGY | no |
| FBX-26 | `TC (AstC)` | 1: G047 | `TERPENE_SYNTHASE` | TC (AstC): B_CLASS | B_CLASS | no |

## (c) f-BGM

f-BGM predicts, with one trained classifier per family, which proteins of a putative BGC are core enzymes. The 7 families are `core_enzyme_list.npy` (`model/f-BGM/`) and the default per-family thresholds of `f-bgm.py:25`. Its README does not define the families; the names parallel the FunBGCs classes of FunBGCeX, so the mapping is by name and flagged as such. `putative_BGC.csv` `putative_core_enzyme` is a per-peptide dict `{locus_tag: [labels]}`; the repo keeps it with real locus tags (`parsers/fbgm.py:139-141, 171`): f-BGM is the only tool whose per-core-gene labels reach the report today. Because it is a Pfam-context classifier it is not an architecture reading: it nominates, it never settles a gate.

| id | label as written | host BGCs | canonical class | route (core level) | reason and source | Decision needed? |
|---|---|---|---|---|---|---|
| FG-01 | `PKS` | 3: D009 G012 G014 | `PKS_T1_UNRESOLVED` | B_HOMOLOGY | no HR/NR/PR split in f-BGM; refine from FunBGCeX class or antiSMASH KS subtype (default threshold 0.98) | no |
| FG-02 | `NRPS` | 4: D007 G019 G052 G054 | `NRPS_MODULAR` | A_ASSEMBLE (gated G1-G6) | ML score on Pfam context (threshold 0.98), not an architecture reading: it nominates only. G054: f-BGM NRPS vs FunBGCeX NRPS-like A-T-R | no |
| FG-03 | `TC` | 1: D009 | `TERPENE_SYNTHASE` | B_CLASS | terpene cyclase family (threshold 0.76); name parallels FunBGCs 'TC'; definition not in the f-BGM README | no |
| FG-04 | `PT` | 1: G014 | `PT_TAILORING` | REVIEW alone (not in roll-up) | prenyltransferase family (threshold 0.97); which prenyltransferases it covers is not documented (G014 f-BGM PT vs FunBGCeX PT (DMATS)) | DECIDED 2026-10-08: REVIEW (Q12, item 21) |
| FG-05 | `PKS-NRPS` | - | `PKS_NRPS_FUSED` | B_HOMOLOGY + A_PARTIAL (NRPS module) | hybrid family (threshold 0.98); 0 on this host | no |
| FG-06 | `TS-chimeric` | - | `TERPENE_SYNTHASE` | B_CLASS | chimeric terpene synthase (threshold 0.97), the FunBGCeX 'chimeric TS' counterpart; 0 on this host | no |
| FG-07 | `PPPS` | - | `TERPENE_PRECURSOR` | SKIP alone (not in roll-up) | polyprenyl pyrophosphate synthase (threshold 0.83); 0 on this host | DECIDED 2026-10-08: SKIP (Q11, item 20) |
| FG-08 | `Other` | 17: D007 G008 G009 G018 G023 G025 G028 G030 G036 G038 G041 G044 G045 G050 G051 G053 G055 | `NO_CORE` | SKIP | f-BGM labels a predicted BGC 'Other' when none of the 7 core-enzyme classifiers passes its threshold; it adds no core and is not a vote against another tool's core (17 BGCs here) | no |

Host check: 24 BGCs carry an f-BGM entry (17 `Other`, 4 `NRPS`, 3 `PKS`, 1 `TC`, 1 `PT`; 11 BGCs have only an `Other` entry). The f-BGM `Other`, the CoreFinder `Other` and the antiSMASH rule `other` are three different things (table NM below).

## (d) Signals NOT used to route, and what they are used for

| id | signal | what it is | used for instead | source | Decision needed? |
|---|---|---|---|---|---|
| SG-01 | CoreFinder region product class (Alkaloid, NRP, Other, Polyketide, RiPP, Saccharide, Terpene) | A class vote from BGC Mining (path of the web job and of `--run-corefinder`); today `etl.py:1545-1549` replaces a consensus class `Other` with it, which made 5 GCF BGCs 'Tier A' without any architecture. | Conflict flag only (card G6): raise `core_class_conflict` when the vote's family has no counterpart among the routed classes of the locus. Pairing (approved with this mapping): NRP <-> `NRPS_*`, `NRPS_LIKE`, `CDPS`; Polyketide <-> `PKS_*`, `PKS_NRPS_FUSED`; Terpene <-> `TERPENE_*`; RiPP <-> `RIPP_*`; Alkaloid <-> `INDOLE_DMATS`, `NRPS_*`, `ICS`; Saccharide <-> `OTHER_BACTERIAL_TYPE`; Other never conflicts. | D10; R1 section 8 issue 4 | no |
| SG-02 | CoreFinder gene roles (biosynthetic, biosynthetic-additional, regulatory, transport, other) and `GeneFeature.is_core` / `is_tailoring` | Per-gene roles; `is_core` is also set by antiSMASH `gene_kind` and by EVERY tool's `core_genes` (`merger.py:357, 390-394`). | Display only. Not the card's 'scaffold-forming core' (section e). | R1 section 2 (A13 row) | no |
| SG-03 | BGC-MAC class vote | Produced in Chemical Classification, after structure prediction (CLI, Snakefile and web runner). | Cannot be a Chemical Structure input; a later Chemical Classification conflict flag is allowed (D10). | R1 section 8 issue 4 | no |
| SG-04 | SMIPS anchor class (entries on this host: `trans-AT` 24, `NRPS-like*` 9, `NRPS` 6, `DMATS` 5, `PKS` 4, `KS-only` 1, `NRPS-PKS hybrid` 1) | An anchor gene for CASSIS, found with InterProScan domain arrangements; it is a search seed, not a core-enzyme classification. `trans-AT` is the ONLY evidence for 20 GCF BGCs. | Display, and CASSIS seed. Never routes (D10). | R1 section 6.1 | no |
| SG-05 | CASSIS cluster boundaries | TF-motif boundaries; carries no class. | Boundaries only. | - | no |
| SG-06 | icsbgc (`Isocyanide`) | PF05141 anchor scan, single-gene loci, `boundary_method: not_computed` (legacy deviation of CLAUDE.md). antiSMASH `isocyanide` and FunBGCeX `ICS` use the same DIT1_PvcA profile. | Display; does not route. The only host BGC it alone describes is D2001 (a BGC Mining-only run). | D10 | DECIDED 2026-10-08: no: icsbgc does not nominate a core (Q21, item 11) |
| SG-07 | MIBiG KnownClusterBlast top hit and FunBGCeX 'Similar BGC' (`funbgcs_similar_bgc`) | Cluster-level hits with a compound NAME and no structure. | Analog record (D4) and the G3 iterative-risk match (section g); never a class. | R1 section 2 (A03 row) | no |
| SG-08 | FunBGCeX columns `Duplicated fungal proteins` and `Duplicated human homologues` | Present in `allBGCs.csv`, ignored by the parser. | Not routing signals. | R1 section 3(1) | no |
| SG-09 | antiSMASH `region_predictions` (predicted core structure) | Present in the JSON, unused today (HR-PKS region gives the wildcard fragment `C([*])C(-O)`). | `hint_smiles` only (decision D15), never scored (T113). | R1 section 2 | no |

### The 34 GCF loci that become SKIP (plus D2001)

A BGC with no core from antiSMASH, FunBGCeX or f-BGM has no routing core: SKIP (D14). On this host that is 35 BGCs: 24 with no entry of the three tools (23 GCF plus D2001, which only has icsbgc and stays SKIP by item 11) and 11 with an f-BGM `Other` entry only. Without D2001 these are the 34 GCF SKIP loci of R1. Five more BGCs are SKIP because their only core is a prenyl diphosphate synthase (item 20): Rickiella_edulis BGC_008, 023 and 031 and GCF_000585535.1 BGC_007 and 049 (the antiSMASH rule `terpene-precursor` and/or FunBGCeX `PPPS`), so the host has 40 SKIP loci in all. The five marked * are 'Tier A' today only because a CoreFinder vote replaced the class (G003, G023, G027, G041, G064).

| id | what the three routing tools say | what the other tools carry | BGCs | route |
|---|---|---|---|---|
| SK-01 | no routing tool entry | icsbgc:Isocyanide | 1: D2001 | SKIP (decided: icsbgc does not nominate a core, Q21, item 11) |
| SK-02 | no routing tool entry | SMIPS:trans-AT + CoreFinder:Other | 20: G001 G002 G011 G013 G016 G020 G021 G026 G032 G040 G046 G048 G057 G060 G061 G062 G063 G065 G066 G067 | SKIP |
| SK-03 | no routing tool entry | SMIPS:KS-only + CoreFinder:Polyketide | 1: G003 (G003*) | SKIP |
| SK-04 | no routing tool entry | SMIPS:trans-AT + CoreFinder:Polyketide | 1: G027 (G027*) | SKIP |
| SK-05 | no routing tool entry | SMIPS:PKS/trans-AT + CASSIS + CoreFinder:Other | 1: G064 (G064*) | SKIP |
| SK-06 | f-BGM `Other` only | CoreFinder:Terpene | 5: G008 G009 G018 G051 G053 | SKIP |
| SK-07 | f-BGM `Other` only | CoreFinder:NRP | 1: G023 (G023*) | SKIP |
| SK-08 | f-BGM `Other` only | CoreFinder:Other | 4: G030 G036 G044 G055 | SKIP |
| SK-09 | f-BGM `Other` only | CoreFinder:Polyketide | 1: G041 (G041*) | SKIP |

### Same word, different thing

| id | word | meanings | handling |
|---|---|---|---|
| NM-1 | `PKS-like` | antiSMASH (relaxed): a type II ketosynthase-2 or CerJ-like KSIII hit. FunBGCeX: KS + (AT or ACP) without DH/PT/TH, a type I PKS fragment. | Different classes: `PKS_BACTERIAL_TYPE` (decided, Q20, item 29) vs `PKS_T1_UNRESOLVED`. |
| NM-2 | `NRPS-like` | antiSMASH (relaxed): (PP-binding or NAD_binding_4) + (AMP-binding or A-OX) on one CDS. FunBGCeX: A + R/TE/Transferase/ACP with no C and no KS. | Same class `NRPS_LIKE`. |
| NM-3 | `Other` | f-BGM: no core passed its threshold. CoreFinder: a product class with no match. antiSMASH rule `other`: fallback for single profiles of bacterial pathways. | f-BGM `Other` = `NO_CORE`; CoreFinder `Other` never conflicts; antiSMASH `other` = `OTHER_BACTERIAL_TYPE`. |
| NM-4 | `PT (UbiA)` and `TC (UbiA)` | FunBGCeX: a UbiA-like aromatic prenyltransferase vs a UbiA-like terpene synthase. | `PT_TAILORING` vs `TERPENE_SYNTHASE`. |
| NM-5 | `TC`, `PT` of f-BGM and `TC (*)`, `PT (*)` of FunBGCeX | Same initials, different tool; f-BGM's families are not defined in its README. | Mapped by name (section c). |
| NM-6 | `HR-T2PKS` of antiSMASH and `HR-PKS` of FunBGCeX | A bacterial type II ketosynthase profile vs a fungal highly reducing type I PKS. | `PKS_BACTERIAL_TYPE` vs `PKS_HR`. |

## (e) Scaffold-forming versus tailoring cores

**What identifies a scaffold-forming core in this repo today: nothing.** `GeneFeature.is_core` is not it (SF-01), the FunBGCeX parser keeps no locus tags (SF-03), and only f-BGM carries per-gene labels (SF-04). Phase 1 has to build the field from the per-gene evidence below.

The card's section 7 rule 1 says scaffold-forming cores are PKS, NRPS, terpene synthase, ICS and RiPP precursor, and that tailoring cores (P450, DMATS, FMO, methyltransferases) are 'identified from CoreFinder gene roles and antiSMASH gene kinds' and excluded from the roll-up. Its section 4 row `INDOLE_DMATS` instead routes a DMATS to B_CLASS. Both cannot hold for a locus whose only core is a DMATS (demo D005 has SMIPS `DMATS` and FunBGCeX `PT (UbiA)`).

**Rule (approved, item 18).** Whether a core is scaffold-forming is a property of its canonical CLASS, fixed in the table 'Canonical classes' (column `scaffold`), never of a gene role. A gene is a scaffold-forming core when antiSMASH, FunBGCeX or f-BGM assigns it, from its own per-gene evidence, a class flagged `yes`. Non-scaffold classes (`INDOLE_DMATS`, `PT_TAILORING`, `TERPENE_PRECURSOR`, `PRIMARY_OR_ACCESSORY`, `NO_CORE`) are left out of the roll-up whenever a scaffold-forming core exists. A P450, FMO or methyltransferase is no class here: no routing tool nominates it as a core, so it never enters the roll-up (the card's example NRPS + DMATS + P450 stays A_ASSEMBLE with `tailoring_modelled=false`).

| id | field | what it holds | usable as the scaffold-forming core? |
|---|---|---|---|
| SF-01 | `GeneFeature.is_core` (`models.py:86`) | Union of every tool's `core_genes`, antiSMASH `gene_kind == biosynthetic` and CoreFinder `is_core` (`merger.py:357, 390-394`). Demo BGC_009: `is_core` = 6G13820 (a SMIPS trans-AT anchor), 6G13930 (HR-PKS), 6G13950 (Pyr4), 6G13980 (UbiA PT). | No: not the card's scaffold-forming core. |
| SF-02 | `GeneFeature.is_tailoring`, `function` | CoreFinder roles and antiSMASH `biosynthetic-additional` (`parsers/antismash.py:301-308`). | No: display only. |
| SF-03 | FunBGCeX `core_genes` | The parser stores the class string (`core_genes=[raw_class]`), not locus tags (`parsers/funbgcex.py:105-106`), so it cannot name a gene. | Not yet: phase 1 must read the per-protein `core` / `domain_organization` (FBS-5). |
| SF-04 | f-BGM `metadata.putative_core_enzyme` | A dict `{locus_tag: [labels]}` with real locus tags (`parsers/fbgm.py:139-141, 171`). | Yes, per gene, today. |
| SF-05 | antiSMASH per-gene evidence | `gene_kind`, `sec_met_domain` and the `aSDomain` / `aSModule` features of the region GenBank (which carry the rule's profile hits and the KS subtype). | Yes after phase 1 parses them; `gene_kind == biosynthetic` alone is only a candidate. |

Options for the DMATS contradiction (option A was chosen on 2026-10-08, item 18; B and C are rejected):

| id | option | rule | consequence | Decision needed? |
|---|---|---|---|---|
| SF-06 | A (CHOSEN, item 18) | DMATS is a tailoring core. It is left out of the roll-up whenever another scaffold-forming core exists; a locus whose only core is DMATS is B_CLASS. | Keeps both card rows and the card's own example (NRPS + DMATS + P450 = A_ASSEMBLE). The same treatment applies to `PT_TAILORING`, with REVIEW when alone (Q12, item 21), and to `TERPENE_PRECURSOR`, with SKIP when alone (Q11, item 20). | DECIDED 2026-10-08: yes: DMATS is a tailoring core, left out of the roll-up when another scaffold-forming core exists; a DMATS-only locus is B_CLASS (Q02, item 18) |
| SF-07 | B (rejected) | DMATS is always tailoring; a DMATS-only locus has no core and is SKIP. | Simplest, but loses the card's B_CLASS row and the DMATS-only loci (D005 G005 G029 and G014's DMATS when alone). | - |
| SF-08 | C (rejected) | DMATS is always a scaffold-forming B_CLASS core. | Breaks the card's example: with D5 a modular NRPS + DMATS locus becomes B_CLASS instead of A_ASSEMBLE. | - |

## (f) Disagreements between tools on the same gene or locus

The card's rule R3 sends 'tool disagreement' to REVIEW or Tier B. In the 116 BGCs the three routing tools disagree on far fewer loci than they differ in coverage. Counted on the label classes of this mapping: 116 BGCs = 39 where at least two tools speak and name the same families, 11 where at least two tools speak and differ, 66 where at most one tool speaks (24 none, 11 only an f-BGM `Other`, 31 exactly one tool with a core).

| id | pattern | host cases | outcome (approved) | Decision needed? |
|---|---|---|---|---|
| DP-01 | Same family, different granularity | T1PKS vs HR-PKS in 12 BGCs; T1PKS vs NR-PKS in R006, G012, G014; T1PKS vs PKS-like in R003, R030; NRPS vs `NRPS, NRPS`; terpene vs TC (*). | Not a disagreement. The most specific class wins (`PKS_HR` / `PKS_NR` / `PKS_PR` over `PKS_T1_UNRESOLVED`); the route is identical. | no |
| DP-02 | A core named by one tool, silence in another that covered the locus | D007 (f-BGM names no terpene core), D009 (FunBGCeX alone names PT (UbiA)), G014 (f-BGM PKS + PT, no TC), R014 (FunBGCeX alone names RiPP PP). | Union: a nominated core is routed; silence is not a vote against it. The locus follows D5. | DECIDED 2026-10-08: yes, union rule (Q01, item 1) |
| DP-03 | f-BGM `Other` while another tool names a core | G025, G028, G038, G045, G050 (and the second f-BGM entry of D007). | `Other` = no core: it adds nothing and vetoes nothing. | no |
| DP-04 | A product list against a single protein | R007: antiSMASH `['NRPS','T1PKS']`, FunBGCeX `PKS-NRPS` on one protein. | Gene-level evidence decides (KS and A on RICKED_000925): `PKS_NRPS_FUSED`, B_HOMOLOGY plus A_PARTIAL for the NRPS module. | no |
| DP-05 | Different classes on the SAME gene | G054: FunBGCeX NRPS-like (A-T-R, no C) against f-BGM NRPS; no antiSMASH region. | Architecture decides: NRPS_LIKE, A_PARTIAL, flag `tool_disagreement`; REVIEW only when no domain order exists. This is the only true conflict on the host. | DECIDED 2026-10-08: yes: the domain order decides, REVIEW only without one (Q22, item 2) |
| DP-06 | G1 module-count inputs differ (D7) | G052: antiSMASH counts 1 module with an A domain, FunBGCeX 2 A-T. The other multi-module loci agree: D007 3 and 3, D008 4 and 4, R027 4 and 4, G019 3 and 3. | D7 gives REVIEW. G052 is a SidD orthologue (section g), so G3 should decide first. | DECIDED 2026-10-08: yes: G3 decides, B_HOMOLOGY, the other failure codes are recorded (Q04, item 6) |
| DP-07 | Exactly one tool names a core | 31 BGCs: FunBGCeX PT (UbiA) x6, RiPP PP x5, TC x4, ICS x2, NRPS-like x1 (R034), PEPM x1; antiSMASH terpene x4, terpene-precursor x4, betalactone x4. | Union (above); the route is the class route. Single-tool support never raises a core to A_ASSEMBLE: G1 needs an architecture. | no |
| DP-08 | Two tools name the same non-core thing | G049: antiSMASH terpene-precursor and FunBGCeX PPPS (both a prenyl diphosphate synthase), plus a CoreFinder Terpene vote. | Agree: `TERPENE_PRECURSOR`; SKIP when alone (Q11, item 20); the Terpene vote only raises a conflict flag. | DECIDED 2026-10-08: SKIP (Q11, item 20) |
| DP-09 | No routing tool names a core | 24 BGCs with no entry plus 11 f-BGM-`Other`-only (table SK). | SKIP. | no |

## (g) The G3 list: iterative fungal NRPS (gate G3, D9)

**Status: APPROVED on 2026-10-08 (items 12 to 17).** Table G3a holds the MIBiG accessions: IT-01 to IT-07 are ACTIVE, IT-08 to IT-10 stay in the data file as INACTIVE until the shipped KnownClusterBlast database holds them, IT-11 and IT-12 are EXCLUDED, IT-13 and IT-14 have no MIBiG accession and are not in G3a. Table G3b holds the FunBGCs ids (all ACTIVE except FBGC00372). The antiSMASH label NRP-metallophore is a third nominator. The status of each row is in the column `status (approved 2026-10-08)`. The match is made as described in the next table (MP-1 to MP-8, all approved). GliP is not on the list (design E35).

Every accession below was read from the MIBiG 4.0 JSON dump on 2026-10-08. URLs used: `https://dl.secondarymetabolites.org/mibig/mibig_json_4.0.tar.gz` (3,013 entries; the site https://mibig.secondarymetabolites.org/ is a single-page app and its `/api/v1/...` and `/repository/...` paths returned 404), `https://dl.secondarymetabolites.org/mibig/mibig_json_4.0_all_jsons.tar.xz` and `https://dl.secondarymetabolites.org/mibig/mibig_json_5.0rc1.tar.bz2` (3,173 entries; compared for entries that are new, pending or retired). Papers were read as PubMed abstracts (E-utilities) or Europe PMC full text where open access (Bushley 2008, Hai 2020, Purev 2020). Sequence statements come from local DIAMOND 2.2.8 runs (funsuite-mibig-blast env) against the shipped KnownClusterBlast 4.0 database and a hmmsearch with antiSMASH's own profiles. 'In shipped DB' means present in `third_party/antismash/databases/knownclusterblast/4.0/clusters.txt` (2,432 clusters, built from MIBiG 4.0 entries that were active at the time).

Confidence: `shown biochemically` = an in vitro enzyme experiment shows reuse of domains; `shown in vivo` = one gene/enzyme makes a product with more building-block units than the enzyme has modules (knock-out or heterologous expression), reuse inferred from that stoichiometry; `proposed` = inferred from architecture or homology; `unverified` = cannot be confirmed.

### How the match is made

| id | step | rule | why | Decision needed? |
|---|---|---|---|---|
| MP-1 | Hit read | `mibig_top_hit` of the consolidated BGC. Reports older than T134 can hold FunBGCs ids (`FBGC#####`) in this field; only accessions starting `BGC` count. | real accessions look like `BGC0002162.3` | no |
| MP-2 | Accession compared | Strip the version suffix (`BGC0000342.4` to `BGC0000342`); the list holds bare accessions. | the shipped DB writes `BGC0000342.4`, MIBiG's JSON `BGC0000342` | no |
| MP-3 | Which gene | The routed NRPS core's own locus tag must appear in the hit's `synteny_genes[].source_locus` (the repo already stores it, with the per-gene identity). A cluster-level match alone is not a match. | D007 matches a terpene cluster at 100% that has nothing to do with its NRPS; G052's hit is metachelin at 25% with `core_gene_hits` 0 although its NRPS is 63-65% identical to a SidD/ferrichrome-entry NRPS (Q05, item 12) | DECIDED 2026-10-08: yes: the routed core's own locus tag in the hit's synteny_genes, no cluster-similarity threshold (Q05, item 12) |
| MP-4 | Numbers | No cluster-similarity threshold. The only numbers are the search's own floor (identity > 45, query coverage > 40, already applied by `mibig_blast`). The card's 60 / 80 are placeholders, not literature-derived. | see the threshold evidence below | DECIDED 2026-10-08: yes: the routed core's own locus tag in the hit's synteny_genes, no cluster-similarity threshold (Q05, item 12) |
| MP-5 | Output | Match: `iterative_risk = matched:<accession>` (or `label:NRP-metallophore`, or `funbgcs:<id>`), G3 fails, D6 gives B_HOMOLOGY (analog = the hit, D4); when another gate fails too, G3 decides and the other codes are only recorded (item 6). No match: G3 passes with `iterative_risk = unknown`. | D6, D9 | no |
| MP-6 | Second source | Approved (item 14): also compare `funbgcs_similar_bgc` (in an older report, a FunBGCs id kept in `mibig_top_hit`, `is_funbgcs_accession`) with the FunBGCs ids of table G3b. FunBGCeX's Similar BGC is a cluster-level hit with no gene list, so the match applies to the NRPS cores of that cluster. | reaches SidD (shown iterative), which MIBiG 4.0 lacks | DECIDED 2026-10-08: yes: also match FunBGCs ids (table G3b) (Q06, item 14) |
| MP-7 | Label nominator | Approved (item 13): the antiSMASH label `NRP-metallophore` on the region's NRPS cores fails G3 by label (`iterative_risk = signature`, reason `label:NRP-metallophore`). | reaches R027 and G019 | DECIDED 2026-10-08: yes: NRP-metallophore on a fungal NRPS fails G3 by label (B_HOMOLOGY) (Q03, item 13) |
| MP-8 | List as data | The list is a data file with accession, compound, enzyme, evidence, confidence and an `active` flag; a unit test requires every active accession to exist in the shipped `clusters.txt` (it would have rejected the three pending entries). | design document | DECIDED 2026-10-08: yes: only accessions of the shipped DB are active, IT-08 to IT-10 stay in the data file as inactive (Q08, item 16) |

### Threshold evidence from the 116 BGCs

The ten BGCs whose `mibig_top_hit` is a real MIBiG accession have cluster similarities of 100 (x6: D007, D008, D009, R002, G012, G042), 40 (G004), 33 (G014), 25 (G052) and 12 (G028): nothing lies between 41 and 99, so any cluster threshold in that range gives the same decisions. The NRPS-bearing loci:

| BGC | NRPS core | MIBiG top hit | similarity % | core hits and synteny genes | FunBGCs hit (similarity %) | best hit of the NRPS gene itself (DIAMOND, identity / query coverage) |
|---|---|---|---|---|---|---|
| D008 | NRPS (AFUA_6G12050, 6G12080) | BGC0000355 fumiquinazoline | 100 | core_gene_hits 2; synteny AFUA_6G12050 100%, AFUA_6G12080 100% | - | BGC0000355 100% / 100% coverage (collinear, NC-09) |
| D007 | NRPS (AFUA_6G09610, 6G09660) + chimeric TS | BGC0002162 sesterfisherol (terpene) | 100 | core_gene_hits 1 (the terpene gene); NRPS genes not among the 2 synteny genes | - | 6G09610: BGC0000293 acetylaszonalenin 76.9% / 99.9%; 6G09660: BGC0001609 gliovirin 44.3% / 94.1% |
| G052 | NRPS A1O5_12947 (A-T-C-A-T-CT) | BGC0002710 metachelin / dimerumic acid | 25 | core_gene_hits 0; synteny A1O5_12943 61%, A1O5_12946 52% | FBGC00374 SidD 52.5 | BGC0000900 'ferrichrome' 65.2% / 88.8%; BGC0002710 42.7% / 56.8%; FunBGCs SidD 63.0% / 99.8% |
| G019 | NRPS A1O5_02287 (3 A-T modules, NRP-metallophore) | none | - | - | FBGC00372 53.1 (SidA only) | best MIBiG hit 24.2% (fumiquinazoline); FunBGCs SidC 26.1% / 54.5% |
| R027 | NRPS RICKED_008325 (4 A-T modules, NRP-metallophore) | pre-T134 report stored FBGC00372 in the MIBiG field; a MIBiG hit is unknown | - | - | FBGC00372 50.9 (SidA only; stored in mibig_top_hit before T134) | best MIBiG hit 25.8% (epichloenin A synthetase, SidN); FunBGCs SidC 28.1% / 55.1% |
| G054 | NRPS-like A1O5_11141 (A-T-R) / f-BGM NRPS | none | - | - | - | best MIBiG hit 27.3% (nostocyclopeptide) |
| G042 | NRPS-like A1O5_08999 (A-T-R-KR) | BGC0002276 choline | 100 | core_gene_hits 1; synteny A1O5_08999 74% | FBGC00338 choline 73.5 | BGC0002276 73.5% / 100% |
| G028 | ICS + NRPS-like A1O5_05364 | BGC0001122 isoflavipucine | 12 | core_gene_hits 0 | FBGC00541 68.5 | best MIBiG hit 25.5% over 40% coverage (orsellinic acid synthase entry) |

Separation between families, measured with DIAMOND on the proteins of the shipped database (identity %, query / subject coverage %):

| family | pairs | reading |
|---|---|---|
| cyclooligomer depsipeptide synthetases | BEAS vs BSLS 65.4 (100 / 100); BEAS vs ESYN1 61.3 (99 / 99); BSLS vs ESYN1 61.0 (100 / 100); FpBEAS, BEA1 vs ESYN1 64.7 and 65.7 | all >= 61% and >= 99% of both sequences |
| nearest collinear NRPS to BEAS / BSLS / ESYN1 | AbT1 (aureobasidin) 51-52 (75 / 20); cyclosporin 33-51 (52-83 / 11-24); destruxin 40 (81 / 31); KK-1 37 (75 / 26) | identity up to 52%, but only 11-31% of the subject covered |
| fungal siderophore NRPS | AaNPS6 vs MrSidD 47.3 (96 / 97); SidD vs AaNPS6 37.6 (90 / 97); SidD vs MrSidD 44.2 (57 / 66); SidC vs SidN 34.4 (95 / 96); G052 NRPS vs SidD 63.0 (99.8 / 99.6) | 35-63%, high coverage in the best pairs |
| nearest non-siderophore NRPS to AaNPS6 | destruxin 37.1 (62 / 14); peramine 36.1 (62 / 39) | similar identity, subject coverage 14-39% |

So identity alone does not separate the families; coverage of the SUBJECT does (iterative family members >= 57%, collinear partial hits <= 39%). A numeric floor can be set once the data file exists; the proposal here is to keep the search's floor and ask for the core gene's own hit (MP-3), and to add 'subject coverage >= 50%' only if the user wants a number (the search does not store subject coverage today).

### Candidates: iterative fungal NRPS (table G3a)

| id | compound | enzyme | organism | MIBiG accession (verified in the 4.0 JSON) | in shipped DB | evidence that the synthetase is iterative | confidence | status (approved 2026-10-08) | Decision needed? |
|---|---|---|---|---|---|---|---|---|---|
| IT-01 | enniatin | ESYN1 (esyn1, CAA79245.2, 3,131 aa; 2 modules for a 6-residue ring) | Fusarium equiseti (MIBiG taxonomy; the cited gene paper, PMID 8483420, is titled Fusarium scirpi) | BGC0000342 | yes (BGC0000342.4, 1 protein) | PMID 12209259, doi:10.1007/s00203-002-0451-1 (Arch Microbiol 2002): 'Esyn exists in solution as a monomer ... all three reaction cycles are catalyzed by a single Esyn molecule. This confirms our previous assumption of an iterative reaction mechanism similar to that for fatty acid synthase.' Gene: PMID 8483420, doi:10.1111/j.1365-2958.1993.tb01181.x (two domains EA, EB). | shown biochemically | ACTIVE (the textbook case; MIBiG status active, quality questionable) | no |
| IT-02 | beauvericin | BbBEAS (ACI30655.1, 3,189 aa; 2 modules for a 6-residue ring) | Beauveria bassiana | BGC0000313 | yes (BGC0000313.4, 10 proteins) | PMID 18804027, doi:10.1016/j.chembiol.2008.07.011 (Chem Biol 2008): 'BbBEAS utilizes D-2-hydroxyisovalerate and L-phenylalanine for the iterative synthesis of a predicted N-methyl-dipeptidol intermediate, and forms the cyclic trimeric ester beauvericin from this intermediate in an unusual recursive process'; E. coli expressing bbBeas made beauvericin. Abstract only (not open access). | shown in vivo (knock-out + heterologous expression); recursion inferred from 2 modules vs 6 ring residues | ACTIVE | no |
| IT-03 | bassianolide | BbBSLS (ACR78148.1, 3,146 aa; 2 modules for an 8-residue ring) | Beauveria bassiana | BGC0000312 | yes (BGC0000312.4, 15 proteins) | PMID 19285149, doi:10.1016/j.fgb.2009.03.001 (Fungal Genet Biol 2009): 'domains for the iterative synthesis of an enzyme-bound dipeptidol monomer intermediate from D-2-hydroxyisovalerate and L-leucine. Further BbBSLS domains are predicted to catalyze the formation of the cyclic tetrameric ester bassianolide by recursive condensations of this monomer.' Abstract only. | shown in vivo (knock-out); recursion inferred / predicted | ACTIVE | no |
| IT-04 | epsilon-poly-L-lysine | Epls (BBU42014.1, 1,297 aa; one A domain + terminal C-C-C) | Epichloe festucae | BGC0002174 | yes (BGC0002174.2, 1 protein) | PMID 32106587, doi:10.3390/molecules25051032 (Molecules 2020): the product 'consisted of 28-34 lysine units'; overexpression of epls in strain Fl1 gave 'shorter epsilon-PL with 8-20 lysine'. One adenylation domain makes a 28-mer, so the enzyme is a processive polymerase. Also reached by the labels NAPAA / ePLS (Q15, item 24). | shown in vivo (product length vs architecture); mechanism not tested in vitro | ACTIVE | no |
| IT-05 | dimethylcoprogen | AaNPS6 (AFN69082.1, 1,776 aa) | Alternaria alternata | BGC0001249 | yes (BGC0001249.5, 1 protein) | PMID 23438010, doi:10.1111/mpp.12021 shows the gene is required for the siderophore. Iteration is inferred: Hai 2020 (Chem Sci, PMID 34094397, doi:10.1039/d0sc03627g) writes that Nps6 and SidD 'adopt almost identical domain architectures' and 'the C2 domain must be iteratively used to account for the extra chain elongation in this bimodular NRPS' (an assumption there). AaNPS6 is 37.6% identical (90% / 97% coverage) to SidD (FBGC00374) in my DIAMOND run. | proposed | ACTIVE, flagged `proposed` (item 15) | DECIDED 2026-10-08: yes: the proposed entries IT-05, IT-06, IT-07 are included (Q07, item 15) |
| IT-06 | metachelin A/B/C, dimerumic acid (+ 11-mannoside) | MrSidD (MAA_05334, 1,800 aa) | Metarhizium robertsii | BGC0002710 | yes (BGC0002710.2, 8 proteins) | PMID 34899665, doi:10.3389/fmicb.2021.783609 (Front Microbiol 2021): 'NRPS gene mrsidD is responsible for biosynthesis of both coprogen and dimerumic acid'. Iteration inferred as for IT-05; MrSidD is 47.3% identical (96% / 97% coverage) to AaNPS6 and 44.2% (57% / 66% coverage) to SidD. | proposed | ACTIVE, flagged `proposed` (item 15) | DECIDED 2026-10-08: yes: the proposed entries IT-05, IT-06, IT-07 are included (Q07, item 15) |
| IT-07 | epichloenin A (two entries) | SidN (AET13875.1 / AET13879.1, 4,690 aa; MIBiG lists 3 modules: Gly, Gln, AMHO) | Epichloe festucae | BGC0001250 and BGC0001251 | yes (BGC0001250.4, BGC0001251.4; the two proteins are 99.3% identical) | PMID 23658520, doi:10.1371/journal.ppat.1003332 (PLoS Pathog 2013): sidN encodes the siderophore synthetase of epichloenin A, 'related to ferrirubin from the ferrichrome family'. Iteration is inferred only from the stoichiometry: 3 modules in MIBiG against 8 ring residues (RDKit, MIBiG SMILES). | proposed | ACTIVE, flagged `proposed` (item 15) | DECIDED 2026-10-08: yes: the proposed entries IT-05, IT-06, IT-07 are included (Q07, item 15) |
| IT-08 | ferricrocin (SidC) | SidC / A. nidulans ferricrocin synthetase | Aspergillus nidulans | BGC0002884 | NO (MIBiG status 'pending', quality high, not in the shipped DB) | PMID 12828635, doi:10.1046/j.1365-2958.2003.03586.x (sidC disruption removes ferricrocin). Bushley et al. 2008 (BMC Evol Biol 8:328, doi:10.1186/1471-2148-8-328, PMID 19055762, PMC2644324): 'Several authors have suggested that T-C repeats can be used iteratively' and 'The mechanisms controlling iterative use of NRPS domains are, to our knowledge, unknown.' The ferrichrome-type iteration is a proposal, not shown. | proposed | INACTIVE: in the data file, not matched, until the shipped DB holds it (item 16) | DECIDED 2026-10-08: INACTIVE: the proposed IT-05, IT-06 and IT-07 are included but IT-08 is not in the shipped DB, so it stays in the data file as inactive (Q07, item 15; Q08, item 16) |
| IT-09 | desferriferrichrome | ferrichrome synthetase | Arthrobotrys oligospora | BGC0003130 | NO (MIBiG 'pending', high, not in the shipped DB) | MIBiG evidence: knock-out and homology (doi:10.1007/s11274-023-03840-9). Iteration is the same proposal as IT-08. | proposed | INACTIVE: in the data file, not matched, until the shipped DB holds it (item 16) | DECIDED 2026-10-08: yes: only accessions of the shipped DB are active, IT-08 to IT-10 stay in the data file as inactive (Q08, item 16) |
| IT-10 | beauvericin (F. fujikuroi) | BEA1 (3,135 aa; 61.6% identical to BbBEAS) | Fusarium fujikuroi IMI 58289 | BGC0003047 | NO (MIBiG 'pending', high, not in the shipped DB) | MIBiG evidence: knock-out (doi:10.1111/1462-2920.13576). Same family as IT-02. | shown in vivo (knock-out); same family as IT-02 | INACTIVE: in the data file, not matched, until the shipped DB holds it (item 16); IT-01 and IT-02 already cover the family | DECIDED 2026-10-08: yes: only accessions of the shipped DB are active, IT-08 to IT-10 stay in the data file as inactive (Q08, item 16) |
| IT-11 | ferrichrome (A. oryzae) | ORF ctg1_orf000000 (1,825 aa, from patent JP2003125779A) | Aspergillus oryzae | BGC0000900 | yes (BGC0000900.5) | UNVERIFIED: no gene name, patent-derived sequence (BD306272.1). The ORF is 65.2% identical (88.8% coverage) to the NRPS of host locus G052, which is 63% identical to SidD, so the compound label 'ferrichrome' and the sequence disagree. | unverified | EXCLUDED (item 17) | DECIDED 2026-10-08: yes: BGC0000900 and BGC0000901 are excluded (Q09, item 17) |
| IT-12 | ferrichrome (A. niger) | ORFs ctg1_orf000000 / ctg1_orf00001 (3,146 and 3,183 aa, from patent sequence DJ389528.1) | Aspergillus niger | BGC0000901 | yes (BGC0000901.5) | UNVERIFIED: PMID 25062661, doi:10.1093/bfgp/elu026 reports ferrichrome as the main A. niger siderophore, but the MIBiG entry has no gene names and its two ORFs hit only depsipeptide/other NRPS at 27-31% identity. | unverified | EXCLUDED (item 17) | DECIDED 2026-10-08: yes: BGC0000900 and BGC0000901 are excluded (Q09, item 17) |
| IT-13 | PF1022A (cyclooctadepsipeptide) | PFSYN, 350 kDa | Mycelia sterilia (as named in the paper) | none in MIBiG 4.0 or 5.0rc1 | no entry | PMID 10751395, doi:10.1074/jbc.M001084200 (J Biol Chem 2000): PFSYN 'is an enzyme with two peptide synthetase domains and forms CODP by repeated condensation of dipeptidol building blocks'; in vitro products include 'di-, tetra-, and hexa-PF1022 homologs'. | shown biochemically | NOT LISTED: no MIBiG accession (UNVERIFIED as MIBiG) | no |
| IT-14 | fusarinine C / triacetylfusarinine C | SidD (FunBGCs PROT003271, 2,083 aa) | Aspergillus fumigatus Af293 | none in MIBiG 4.0 or 5.0rc1 (FunBGCs FBGC00374) | no entry | PMID 34094397, doi:10.1039/d0sc03627g (Chem Sci 2020, PMC8162485): 'The adenylation and condensation domain of SidD can iteratively load and condense the amino acid building block cis-AMHO, respectively, to synthesize fusarinine C.' G052's NRPS is 63.0% identical to SidD over 99.8% of its length. | shown biochemically | NOT in G3a (no MIBiG accession); ACTIVE in table G3b as FBGC00374 (item 14) | DECIDED 2026-10-08: yes: also match FunBGCs ids (table G3b) (Q06, item 14) |

Searched and not found as MIBiG entries (4.0 and 5.0rc1, by compound name): PF1022A, verticilide, fusarinine C / triacetylfusarinine C, coprinoferrin, basidioferrin NRPS (only as an NRPS-independent siderophore entry), rhizoferrin of fungi. These are not guessed.

Module-to-residue count as a second, accession-free signature (MIBiG 4.0 modules against the ring size of the MIBiG structure, RDKit): enniatin 2 modules / 6 residues, beauvericin 2 / 6, bassianolide 2 / 8, epichloenin A 3 / 8 (iterative); HC-toxin 4 / 4, AM-toxin 0 listed / 4, destruxin A 6 / 6, cyclosporin A 11 / 11 (collinear). It needs the structure, which the shipped DB does not hold; mentioned only as a possible later check.

### NOT iterative (collinear), for contrast (table G3c)

These are listed so that the G3 list is not read as exhaustive for cyclic peptides: a cyclic or depsipeptide product does not make a synthetase iterative.

| id | compound | enzyme | organism | MIBiG accession | in shipped DB | evidence of collinearity |
|---|---|---|---|---|---|---|
| NC-01 | HC-toxin | HTS1 (AGQ43600.1, 5,207 aa) | Alternaria jesenskae (entry BGC0000370, Bipolaris zeicola, is 'retired') | BGC0001166 | yes | PMID 1281482 (J Biol Chem 1992; PubMed lists no DOI): the synthetase 'contains four amino acid-binding (adenylate-forming) domains' for the cyclic tetrapeptide HC-toxin; MIBiG lists 4 modules and RDKit counts 4 ring residues. |
| NC-02 | AM-toxin | AMT (AAF01762.1, 4,360 aa) | Alternaria alternata | BGC0001261 | yes | PMID 10875335, doi:10.1094/MPMI.2000.13.7.742: 13.1-kb intronless gene, required for AM-toxin; the abstract does not give a module count (MIBiG lists none). 4,360 aa fits 4 modules and RDKit counts 4 ring residues: UNVERIFIED as a module count. |
| NC-03 | cyclosporin A / C | SimA (simA, 15,281 aa) | Tolypocladium inflatum; Beauveria felina (C) | BGC0000334 and BGC0001565 | yes | PMID 8001164, doi:10.1007/BF00313798 (Curr Genet 1994): 'The predicted gene product contains 11 amino-acid-activating domains' for the 11-residue cyclosporin; MIBiG 11 modules, RDKit 11 ring residues. |
| NC-04 | destruxin A | DtxS1 (MAA_10043, 7,898 aa) | Metarhizium robertsii | BGC0000337 | yes | PMID 22232661, doi:10.1073/pnas.1115983109 (PNAS 2012): 'The nonribosomal peptide synthetase DtxS1 has six adenylation domains'; MIBiG 6 modules, RDKit 6 ring residues. |
| NC-05 | aureobasidin A | Aba1 / AbT1 (ACJ04424.1, 11,659 aa) | Aureobasidium pullulans | BGC0000307 | yes | PMID 19084058, doi:10.1016/j.gene.2008.11.011 (Gene 2009): 'As predicted by the structure of AbA, the aba1 gene encodes an enzyme composed of nine biosynthetic modules'. |
| NC-06 | apicidin | APS1 (ACZ66258.1, 5,143 aa) | Fusarium incarnatum / F. semitectum | BGC0000304 | yes | PMID 20233305, doi:10.1111/j.1365-2958.2010.07109.x (Mol Microbiol 2010): the NRPS gene APS1 makes the cyclic tetrapeptide; MIBiG lists 4 modules. |
| NC-07 | gliotoxin scaffold (cyclo-Phe-Ser) | GliP (AAW03307.1) | Aspergillus fumigatus Af293 | BGC0000361 | yes | PMID 17154540, doi:10.1021/bi061845b (Biochemistry 2006): 'a three module (A1-T1-C1-A2-T2-C2-T3) 236 kDa protein' that 'activates and tethers L-Phe on T1 and L-Ser on T2' and releases the dipeptide as the diketopiperazine. |
| NC-08 | delta-(L-alpha-aminoadipyl)-L-cysteine-D-valine (penicillin precursor) | AcvA (ABR12615.1, 3,791 aa) | Penicillium chrysogenum | BGC0000404 and BGC0000405 | yes | MIBiG BGC0000405 lists 3 modules (2-aminoadipic acid, cysteine, valine) for the tripeptide; BGC0000404 is a second entry of the same enzyme (99.9% identical). |
| NC-09 | fumiquinazoline A/C/D | Fmq (EAL89049.1 + EAL89046.1) | Aspergillus fumigatus Af293 | BGC0000355 | yes | MIBiG BGC0000355 lists 3 modules (anthranilate, Trp, Ala) over 2 genes. This is the 100% hit of host locus D008, the one A_ASSEMBLE candidate that no iterative-family evidence touches. |

### FunBGCs ids for the optional second source (table G3b)

Verified in FunBGCeX's own table `data/proteins.csv` (columns protein ID, protein, source, FBGC or FPROT ID, metabolite, sequence): the ids are real entries with the named NRPS. They are not MIBiG accessions; the user approved the list on 2026-10-08 (item 14), with FBGC00372 (SidA only) left out as recommended: every row is ACTIVE in G3b except FBGC-08.

| id | FunBGCs id | compound | enzyme | organism | protein id | length | note | Decision needed? |
|---|---|---|---|---|---|---|---|---|
| FBGC-01 | FBGC00379 | enniatin | ESYN | Fusarium oxysporum f. sp. cucumerinum | PROT003291 | 3132 aa | same family as IT-01 (98.9% identical to BGC0000342) | DECIDED 2026-10-08: yes: also match FunBGCs ids (table G3b) (Q06, item 14) |
| FBGC-02 | FBGC00384 | beauvericin | BEA1 | Fusarium fujikuroi IMI 58289 | PROT003309 | 3135 aa | same family as IT-02 (61.6% identical to BbBEAS) | DECIDED 2026-10-08: yes: also match FunBGCs ids (table G3b) (Q06, item 14) |
| FBGC-03 | FBGC00075 | beauvericin | FpBEAS | Fusarium proliferatum LF061 | PROT000780 | 3092 aa | same family as IT-02 | DECIDED 2026-10-08: yes: also match FunBGCs ids (table G3b) (Q06, item 14) |
| FBGC-04 | FBGC00391 | beauvericin | BbBeas | Beauveria bassiana ATCC 7159 | PROT003344 | 3189 aa | identical to IT-02 (100%) | DECIDED 2026-10-08: yes: also match FunBGCs ids (table G3b) (Q06, item 14) |
| FBGC-05 | FBGC00390 | bassianolide | BbBSLS | Beauveria bassiana ATCC 7159 | PROT003342 | 3146 aa | identical to IT-03 (100%) | DECIDED 2026-10-08: yes: also match FunBGCs ids (table G3b) (Q06, item 14) |
| FBGC-06 | FBGC00374 | triacetylfusarinine C / hydroxyferricrocin | SidD | Aspergillus fumigatus Af293 | PROT003271 | 2083 aa | shown iterative (IT-14); host G052 NRPS is 63.0% identical, FunBGCs 'Similar BGC' of G052 is this entry (52.5%) | DECIDED 2026-10-08: yes: also match FunBGCs ids (table G3b) (Q06, item 14) |
| FBGC-07 | FBGC00373 | triacetylfusarinine C / hydroxyferricrocin | SidC | Aspergillus fumigatus Af293 | PROT003267 | 4763 aa | ferricrocin synthetase, iteration proposed (Bushley 2008); host R027 / G019 NRPS are 28.1% / 26.1% identical over 55% of SidC (a different branch of the family) | DECIDED 2026-10-08: yes: also match FunBGCs ids (table G3b) (Q06, item 14) |
| FBGC-08 | FBGC00372 | triacetylfusarinine C / hydroxyferricrocin | SidA only (L-ornithine N5-monooxygenase, PROT003265, 501 aa; no NRPS) | Aspergillus fumigatus Af293 | PROT003265 | 501 aa | NOT LISTED in G3b (Q06's recommendation, approved): it is the id that host loci R027 and G019 hit (50.9% and 53.1%) because every hydroxamate siderophore locus carries sidA; it is the same signal as the antiSMASH NRP-metallophore label, which has its own nominator (Q03, item 13) | DECIDED 2026-10-08: FBGC00372 is left out of G3b (Q06, item 14) |
| FBGC-09 | FBGC00604 | basidioferrin | CsNPS2 | Gelatoporia subvermispora B | PROT004603 | 2464 aa | siderophore NRPS, iteration proposed (same class as IT-08) | DECIDED 2026-10-08: yes: also match FunBGCs ids (table G3b) (Q06, item 14) |
| FBGC-10 | FBGC00613 | coprinoferrin | Cpf1 | Coprinopsis cinerea okayama7#130 | PROT004655 | 2410 aa | siderophore NRPS, iteration proposed | DECIDED 2026-10-08: yes: also match FunBGCs ids (table G3b) (Q06, item 14) |
| FBGC-11 | FBGC00614 | epsilon-poly-L-lysine | Epls | Epichloe festucae Fl1 | PROT004657 | 1297 aa | same as IT-04 (100% identical to BGC0002174) | DECIDED 2026-10-08: yes: also match FunBGCs ids (table G3b) (Q06, item 14) |

### What the approved list does on this host (recomputed in the impact appendix)

| BGC | enzyme | effect |
|---|---|---|
| D008 | collinear fumiquinazoline NRPS (3 modules, 100% hit) | no listed accession or FunBGCs id matches; `iterative_risk = unknown`; stays A_ASSEMBLE (the right outcome; its stored SMILES is a fragment, a CT module drawn as `[*]`) |
| D007 | NRPS cores + chimeric TS | hit is a terpene cluster, no NRPS gene in it: no match, `iterative_risk = unknown`; the NRPS cores are A_ASSEMBLE candidates but the locus is B_CLASS by the terpene core (D5), so no engine runs on it (item 5) |
| G052 | SidD orthologue, A-T-C-A-T-CT | MIBiG list alone: the top hit BGC0002710 (IT-06) is metachelin at 25%, but the NRPS gene is not in the hit's synteny genes: NO match. The FunBGCs source matches: FBGC00374 (SidD) is in G3b, so G3 fails, the route is B_HOMOLOGY (item 14) and the G1 disagreement (`module_count_sources_disagree`, 1 against 2) is only recorded (item 6). |
| R027, G019 | sidA-containing siderophore NRPS (NRP-metallophore label) | no listed accession or FunBGCs id matches (best MIBiG hits 24-26%; their FunBGCs hit FBGC00372 is not in G3b); the label nominator (item 13) flags them: B_HOMOLOGY. |
| G054 | NRPS-like (A-T-R) | not an NRPS_MODULAR candidate: the domain order A-T-R decides (item 2); A_PARTIAL with a `tool_disagreement` flag. |

## (h) Questions for you: ANSWERED on 2026-10-08

**The user answered "Approve all 29 recommendations": every question below is answered as recommended.** The answer is written under each question as `ANSWER`, with the item number of the 29-answer list of card T226 (items 3, 4, 5, 7, 8, 9 and 10 of that list answer questions of the design document and are recorded there). The questions are kept as they were asked. `Rows` lists the ids whose `Decision needed?` cell pointed here.

1. **Q01** (recommend: **yes**) Union rule: a core nominated by ANY of the three routing tools (antiSMASH, FunBGCeX, f-BGM) is routed, and another tool's silence is not a vote against it (card rule R3 would otherwise send to REVIEW the 31 of 116 BGCs in which exactly one routing tool names a core)? *Why:* a real conflict is only two different classes on the same gene, pattern DP-05. *Rows:* DP-02, DP-07, section f.
   **ANSWER (2026-10-08, item 1): yes, union rule.**

2. **Q02** (recommend: **yes**) Resolve the card's contradiction on DMATS (row INDOLE_DMATS = B_CLASS, section 7 rule 1 = tailoring core excluded from the roll-up): DMATS is a tailoring core, excluded from the roll-up whenever another scaffold-forming core exists, and a locus whose only core is DMATS is B_CLASS? *Why:* keeps the card's own example NRPS + DMATS + P450 = A_ASSEMBLE and gives the DMATS-only locus a route. *Rows:* AS-078, FB-23, SF-06.
   **ANSWER (2026-10-08, item 18): yes: DMATS is a tailoring core, left out of the roll-up when another scaffold-forming core exists; a DMATS-only locus is B_CLASS.**

3. **Q03** (recommend: **yes**) Treat the antiSMASH label NRP-metallophore on a fungal NRPS as an iterative-risk nominator (G3 fails by label, so by D6 the core goes to B_HOMOLOGY) in addition to the accession list? *Why:* R027 and G019 carry the label, nothing else flags them: their FunBGCs hit FBGC00372 is only the SidA gene; without the label they are A_ASSEMBLE candidates. *Rows:* AS-022, MP-7.
   **ANSWER (2026-10-08, item 13): yes: NRP-metallophore on a fungal NRPS fails G3 by label (B_HOMOLOGY).**

4. **Q04** (recommend: **yes**) When G3 (iterative) and another gate fail on the same core, G3 decides: the route is B_HOMOLOGY and the other failures are only recorded (instead of REVIEW winning by the D5 precedence)? Example: G052 fails G1 by a tool disagreement and is a SidD orthologue. *Why:* module counts mean nothing for an iterative enzyme. *Rows:* DP-06.
   **ANSWER (2026-10-08, item 6): yes: G3 decides, B_HOMOLOGY, the other failure codes are recorded.**

5. **Q05** (recommend: **yes**) Make the G3 match on the routed core gene itself (its locus tag appears in the hit's synteny_genes, accession compared without the .N version suffix) with no cluster-similarity threshold, instead of 'top hit with similarity >= T'? The real cluster similarities are 12, 25, 33, 40 or 100 and miss the core (G052: 25%, core_gene_hits 0, while its NRPS is 63-65% identical to a SidD/ferrichrome-entry NRPS). *Why:* keeping the search's own floor (identity > 45, query coverage > 40) as the only number; if you want a cluster threshold anyway, 40 (nothing real lies between 41 and 99). *Rows:* MP-3, MP-4.
   **ANSWER (2026-10-08, item 12): yes: the routed core's own locus tag in the hit's synteny_genes, no cluster-similarity threshold.**

6. **Q06** (recommend: **yes**) Also match the FunBGCeX 'Similar BGC' field (funbgcs_similar_bgc) against a second curated list of FunBGCs ids (table G3b, verified in FunBGCeX's own proteins.csv)? SidD (fusarinine C, shown iterative) and SidC are not in MIBiG 4.0, only in FunBGCs; host locus G052 has FBGC00374 (the SidD entry) as its FunBGCs hit (52.5%) and its NRPS is 63% identical to SidD. *Why:* listing FBGC00373, FBGC00374 and the cyclooligomer ids but not FBGC00372 (SidA only); no other source reaches SidD, which is the only shown-iterative siderophore synthetase. *Rows:* MP-6, IT-14, FBGC-01 to FBGC-11.
   **ANSWER (2026-10-08, item 14): yes: also match FunBGCs ids (table G3b).**

7. **Q07** (recommend: **yes**) Include in the MIBiG list the entries whose iteration is only proposed (not shown): dimethylcoprogen BGC0001249 (AaNPS6), metachelin/dimerumic acid BGC0002710 (MrSidD), epichloenin A BGC0001250 and BGC0001251 (SidN)? *Why:* flagged 'proposed' in the data file; a wrong inclusion costs a B_HOMOLOGY instead of an A_ASSEMBLE, a missing one costs a false assembled structure. *Rows:* IT-05 to IT-08.
   **ANSWER (2026-10-08, item 15): yes: the proposed entries IT-05, IT-06, IT-07 are included.**

8. **Q08** (recommend: **yes**) The G3 list holds only accessions that exist in the shipped KnownClusterBlast 4.0 database (a test enforces it); the three high-quality entries that are still 'pending' in MIBiG (ferricrocin BGC0002884, desferriferrichrome BGC0003130, beauvericin BGC0003047) stay in the data file as inactive until the database is updated? *Why:* otherwise a test would accept accessions that can never match. *Rows:* MP-8, IT-08 to IT-10.
   **ANSWER (2026-10-08, item 16): yes: only accessions of the shipped DB are active, IT-08 to IT-10 stay in the data file as inactive.**

9. **Q09** (recommend: **yes**) Exclude BGC0000900 and BGC0000901 (both named 'ferrichrome', from patent sequences, no gene names; the 1,825-aa ORF of BGC0000900 is 65% identical to a SidD-type NRPS, which contradicts the compound label)? *Why:* exclude until a curator checks them. *Rows:* IT-11, IT-12.
   **ANSWER (2026-10-08, item 17): yes: BGC0000900 and BGC0000901 are excluded.**

10. **Q10** (recommend: **REVIEW**) Extend the card's rule for PKS_BACTERIAL_TYPE (a bacterial-only profile that fires in a fungal genome goes to REVIEW: false positive, contamination or HGT) to the bacterial-type RiPP, NRPS-adjacent and other-pathway rules (65 rules here; RiPP-like is Q18)? Four host BGCs depend on it through the antiSMASH rule betalactone alone (G015 G017 G031 G033). *Why:* consistent with the card; alternative SKIP hides them. *Rows:* AS-019, AS-021, AS-029, AS-031 to AS-056, AS-058 to AS-060, AS-062, AS-064 to AS-072, AS-074 to AS-077, AS-079 to AS-085, AS-087 to AS-093, AS-095, AS-096, AS-098 to AS-100.
   **ANSWER (2026-10-08, item 19): REVIEW.**

11. **Q11** (recommend: **SKIP**) A locus whose only terpene-related core is a prenyl diphosphate synthase (antiSMASH terpene-precursor, FunBGCeX PPPS, f-BGM PPPS) gets SKIP (no scaffold-forming core; BGC-level tools still run) instead of REVIEW or B_CLASS? (5 BGCs here: R008 R023 R031 G007 G049) *Why:* a lone FPPS/GGPS-like gene is also primary metabolism; the CoreFinder Terpene vote stays a conflict flag. *Rows:* AS-027, FB-25, FBX-24, FG-07, DP-08.
   **ANSWER (2026-10-08, item 20): SKIP.**

12. **Q12** (recommend: **REVIEW**) Lone tailoring prenyltransferase cores (FunBGCeX PT (UbiA), PT (PaxC), PT (CosA); f-BGM PT; no other scaffold-forming core): REVIEW or B_CLASS? (6 BGCs here: D005 R013 R036 R037 G005 G029) *Why:* UbiA-type hits include ubiquinone-pathway enzymes, so a class label would be unsafe. *Rows:* FB-21, FB-22, FB-24, FBX-03, FG-04.
   **ANSWER (2026-10-08, item 21): REVIEW.**

13. **Q13** (recommend: **yes**) Add the class CDPS (tRNA-dependent cyclodipeptide synthases: antiSMASH CDPS, fungal_CDPS, RCDPS; FunBGCeX RCDPS) with route B_CLASS? *Why:* none fired on this host; the two amino acids are not predicted by any tool here. *Rows:* AS-016 to AS-018, FB-27.
   **ANSWER (2026-10-08, item 22): yes: class CDPS added, B_CLASS.**

14. **Q14** (recommend: **yes**) Add the class PHOSPHONATE (antiSMASH phosphonate and phosphonate-like, FunBGCeX PEPM) with route B_CLASS? *Why:* PEP mutase defines the scaffold class; 1 BGC here: G037. *Rows:* AS-086, AS-101, FB-29.
   **ANSWER (2026-10-08, item 23): yes: class PHOSPHONATE added, B_CLASS.**

15. **Q15** (recommend: **yes**) Map the poly-amino-acid polymerase labels (antiSMASH NAPAA, FunBGCeX ePLS) to NRPS_ITERATIVE (route B_HOMOLOGY, analog = the epsilon-poly-L-lysine entry BGC0002174 of the G3 list)? *Why:* verified here: the fungal Epls protein scores 532 on the NAPAA profile TIGR02353, cutoff 423, and 251 on AMP-binding, so NAPAA fires on it. *Rows:* AS-020, FB-32.
   **ANSWER (2026-10-08, item 24): yes: NAPAA and ePLS are NRPS_ITERATIVE, B_HOMOLOGY.**

16. **Q16** (recommend: **yes**) Add the class OTHER_FUNGAL_REPORTED (rules whose own cited paper is about fungi: nitropropanoic_acid, cytokinin) with route B_CLASS instead of the REVIEW of bacterial-type rules? *Why:* the rules' own papers are about fungal pathways. *Rows:* AS-073, AS-094.
   **ANSWER (2026-10-08, item 25): yes: class OTHER_FUNGAL_REPORTED added, B_CLASS.**

17. **Q17** (recommend: **SKIP**) The five loose-only rules for primary-metabolism-adjacent or accessory enzymes (fatty_acid, lysine, quinone_isoprenoid_chain, halogenated, saccharide) get SKIP? They are inactive at the default relaxed level. *Why:* no secondary-metabolite scaffold; inactive at relaxed anyway. *Rows:* AS-025, AS-028, AS-030, AS-102, AS-103.
   **ANSWER (2026-10-08, item 26): SKIP.**

18. **Q18** (recommend: **yes**) The card maps antiSMASH RiPP-like (relaxed fallback) to RIPP_FUNGAL. Its profiles are bacteriocin, DUF692 and YcaO profiles: map it to RIPP_BACTERIAL_TYPE (REVIEW) instead? *Why:* it never fired on this host. *Rows:* AS-061.
   **ANSWER (2026-10-08, item 27): yes: RiPP-like is RIPP_BACTERIAL_TYPE, REVIEW.**

19. **Q19** (recommend: **REVIEW**) RIPP_FUNGAL needs a precursor ORF for A_PARTIAL (card section 4). When only the modifying enzymes are detected (antiSMASH fungal-RiPP or fungal-RiPP-like, no FunBGCeX RiPP PP), route REVIEW instead of A_PARTIAL? *Why:* no precursor means no core-peptide candidates to report. *Rows:* AS-057, AS-063.
   **ANSWER (2026-10-08, item 28): REVIEW when there is no precursor ORF.**

20. **Q20** (recommend: **REVIEW**) antiSMASH PKS-like (relaxed) fires on a type II ketosynthase-2 or CerJ-like KSIII profile, not on type I PKS: map it to PKS_BACTERIAL_TYPE (REVIEW) rather than PKS_T1_UNRESOLVED (B_HOMOLOGY)? (It is a different thing from FunBGCeX PKS-like; 0 hits here.) *Why:* a lone KSIII or type II KS hit is not evidence of a fungal type I PKS. *Rows:* AS-013.
   **ANSWER (2026-10-08, item 29): yes: PKS-like (antiSMASH) is PKS_BACTERIAL_TYPE, REVIEW.**

21. **Q21** (recommend: **no**) Let icsbgc (the PF05141 anchor scan) nominate an ICS core when neither antiSMASH nor FunBGCeX does (only D2001 here, a BGC Mining-only run)? D10 limits routes to antiSMASH, FunBGCeX and f-BGM. *Why:* D10 holds; both core-enzyme tools use the same DIT1_PvcA profile, so on a default run icsbgc adds nothing. *Rows:* SG-06.
   **ANSWER (2026-10-08, item 11): no: icsbgc does not nominate a core.**

22. **Q22** (recommend: **yes**) Same gene, two routing tools, NRPS against NRPS-like (G054: f-BGM NRPS, FunBGCeX NRPS-like A-T-R): the domain order decides (here NRPS_LIKE, A_PARTIAL, with a tool_disagreement flag), and REVIEW only when no domain order exists, instead of REVIEW always (card rule R3)? *Why:* R2: architecture decides, labels only nominate; f-BGM is a Pfam-context classifier, not an architecture reading. *Rows:* DP-05.
   **ANSWER (2026-10-08, item 2): yes: the domain order decides, REVIEW only without one.**

## Counts per canonical class

| id | class | antiSMASH | FunBGCeX | f-BGM | total |
|---|---|---|---|---|---|
| CC-01 | `NRPS_MODULAR` | 2 | 1 | 1 | 4 |
| CC-02 | `NRPS_ITERATIVE` | 1 | 1 | 0 | 2 |
| CC-03 | `NRPS_LIKE` | 1 | 1 | 0 | 2 |
| CC-04 | `NRPS_BACTERIAL_TYPE` | 1 | 0 | 0 | 1 |
| CC-05 | `PKS_HR` | 0 | 1 | 0 | 1 |
| CC-06 | `PKS_PR` | 0 | 1 | 0 | 1 |
| CC-07 | `PKS_NR` | 0 | 1 | 0 | 1 |
| CC-08 | `PKS_T1_UNRESOLVED` | 1 | 1 | 1 | 3 |
| CC-09 | `PKS_NRPS_FUSED` | 0 | 2 | 1 | 3 |
| CC-10 | `PKS_NRPS_MODULAR` | 0 | 0 | 0 | 0 |
| CC-11 | `PKS_T3` | 1 | 1 | 0 | 2 |
| CC-12 | `PKS_BACTERIAL_TYPE` | 12 | 0 | 0 | 12 |
| CC-13 | `TERPENE_SYNTHASE` | 1 | 13 | 2 | 16 |
| CC-14 | `TERPENE_PRECURSOR` | 1 | 1 | 1 | 3 |
| CC-15 | `INDOLE_DMATS` | 1 | 1 | 0 | 2 |
| CC-16 | `PT_TAILORING` | 0 | 3 | 1 | 4 |
| CC-17 | `RIPP_FUNGAL` | 2 | 1 | 0 | 3 |
| CC-18 | `RIPP_BACTERIAL_TYPE` | 31 | 0 | 0 | 31 |
| CC-19 | `ICS` | 2 | 1 | 0 | 3 |
| CC-20 | `CDPS` | 3 | 1 | 0 | 4 |
| CC-21 | `PHOSPHONATE` | 2 | 1 | 0 | 3 |
| CC-22 | `OTHER_FUNGAL_REPORTED` | 2 | 0 | 0 | 2 |
| CC-23 | `OTHER_BACTERIAL_TYPE` | 34 | 0 | 0 | 34 |
| CC-24 | `PRIMARY_OR_ACCESSORY` | 5 | 0 | 0 | 5 |
| CC-25 | `NO_CORE` | 0 | 0 | 1 | 1 |
| CC-26 | `OTHER` | 0 | 0 | 0 | 0 |

Total: 143 rows (103 + 32 + 8).

