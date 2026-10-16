# Step 2 structure routing: design

**Status:** decided and **approved** on 2026-10-08. Phase 1a (card T227, the per-core evidence and its data model), phase 1b (card T228: the classes, gates G1 to G6 and the roll-up, recorded beside the old gate in shadow) phase 1c (card T229: the analog hit and `hint_smiles`, two separate records) and phase 1d (card T233: the route drives the engines, `tractability_tier` is its derived alias, `structure_source` is carried, T204's rule is retired as a gate) and phase 1e (card T234: where the A-domain predictors disagree, the other assemblies up to the cap of 8), phase 1f (card T237: the A-domain calls of a fused PKS-NRPS's NRPS module) and phase 1g (card T238: the user's three answers on T234, decision D19 - the recorded top-k only while the combinations fit the cap, and the first call RAIChU can draw as the headline's substrate for an A domain whose top call it cannot) are implemented, and so is phase 2a (card T230: Steps 3 and 4 carry the route into their records and TSVs); the `structure_routes.tsv`, the CLI summary, the web runner's job parameters and the interface are not (T235, T231, T236). On 2026-10-08 the user approved the label mapping, the iterative-NRPS lists and the open questions of section 11 ("Approve all 29 recommendations": decision block D18, section 2.2, recorded in card T226, now `done`). Cards T227 to T236 carry the work and are ready, in the merge order of section 8 (T227, T228, T229, T233, T234, T237, T238, T230, T235, T231, T236); T232 waits for the user's go.

**Written against** `origin/main` 08f2f0b (2026-10-08, after PR #191). Every `file:line` below is at that commit.

| Companion | What it is | State |
| :-- | :-- | :-- |
| [`remediation/references/STARSHIPHGT_Structure_routing_TierA_TierB_card_20261007.md`](remediation/references/STARSHIPHGT_Structure_routing_TierA_TierB_card_20261007.md) | The reference card the user supplied on 2026-10-07, unchanged | Superseded wherever this document says so (section 9 lists every place) |
| [`step_02_structure_routing_mapping.md`](step_02_structure_routing_mapping.md) | The label-to-class tables (antiSMASH rules, FunBGCeX labels, f-BGM families) and the iterative-NRPS list of gate G3 | **Approved by the user on 2026-10-08** (card T226) and authoritative for the class names and the route of every class; where this document used a working name, it now uses the mapping's |
| [`step_02_structure_routing_impact.md`](step_02_structure_routing_impact.md) | The route of each of the 116 BGCs of this host under the approved mapping and decisions D5 to D18, with counts | Recomputed on 2026-10-08 from stored reports under the approved mapping (no more strict and lenient readings) |
| [`remediation/tasks/T226-...`](remediation/tasks/) to `T236-...` | The cards, listed in section 8 | T226 `done`; T227, T228, T229, T230, T231, T233, T234, T235, T236 `todo` (ready, T227 to T229, T233 and T234 implemented on their branches); T232 `todo` (later, on the user's go) |

## 1. Purpose and status

### 1.1 Purpose

Step 2 predicts a chemical structure only where the biosynthetic logic of the core enzyme allows one. Today one gate, `TractabilityGate` (`src/funsuite_bgc_np/step2_structure_predictor.py:158`), decides per BGC, from the consolidated class and from the raw classes of the tools (T204), between "Tier A" (run the engines) and "Bypassed" (run nothing, record a reason). The gate has three limits that the routing replaces:

1. **It decides per BGC, not per core enzyme.** One locus can hold an NRPS and an HR-PKS, and the Step 2 record has no per-core field (`TierAStructurePrediction`, `consolidation/models.py:324`).
2. **It reads labels, not architecture.** It never reads antiSMASH's `aSModule` records, the KS subtype, `contig_edge` or the active-site checks, nor FunBGCeX's per-protein `core` and `domain_organization`, although all of them are on disk. `AntiSmashHarvester.harvest_domains` keeps only `AMP-binding` and `PKS_AT` domains (`step2_structure_predictor.py:556`, `:614`).
3. **It has two outcomes.** A bypassed cluster records only that it was bypassed; a Tier A cluster gets a SMILES even when it is one residue (13 NRPS-like loci of the 116 BGCs on this host) or a fragment with a wildcard atom (6 of the 22 Tier A SMILES).

The routing gives each core enzyme a **route** from the evidence on disk, rolls the routes up to one route for the locus, records why, and runs an engine only where the route says. The vocabulary of the routes comes from the reference card; the decisions in section 2 fix everything the card left open or got wrong.

### 1.2 What does not change

- **Step 1 is untouched** (D2). No new Step 1 field, no Step 1 tool option, no new mining run. Step 2 reads files Step 1 already wrote.
- **Routing never changes `bgc_type`, boundaries or `consensus_class`.** The consolidated class stays what the consolidation resolved; routing ignores it (D10).
- **No new structure predictor.** RAIChU stays the only assembler (it assembles a collinear NRPS and nothing else after this design), BGC-MAP stays a scorer of one whole SMILES, and no code reimplements a wrapped tool. PARAS/PARASECT is a later, separate card (D13); DeepSeMS and PRISM 4 are not adopted.
- **BGC-level tools run on every route, `SKIP` included** (D14).
- **Nothing downloads at run time.** A missing file is an actionable `step2_warnings` entry and a `REVIEW` reason, never a fetch (`AGENTS.md`, Mandatory Rule).

### 1.3 Status

| Item | State on 2026-10-08 |
| :-- | :-- |
| Decisions D1 to D17, D19 | Made by the user (section 2); D19 (2026-10-08) refines D17 after T234 |
| Label mapping: 97 active antiSMASH rules, 32 FunBGCeX labels, 7 f-BGM families | **Approved** on 2026-10-08 in the companion file (D8, T226, items 18 to 29 of D18) |
| Iterative-NRPS lists (G3: MIBiG accessions, FunBGCs ids, the `NRP-metallophore` label) | **Approved** on 2026-10-08 in the companion file (D9, T226, items 12 to 17) |
| Open questions of this design | Section 11 (Q1 to Q10): **decided** on 2026-10-08 (D18, items 1 to 10) |
| Code | Phase 1a (T227) is implemented on the branch `t227-step2-per-core-evidence-harvest`: the per-core evidence (`routing_evidence.py`, `TierAStructurePrediction.cores`, `ADomainFeature.predictor_calls`; guide §4.9, dictionary §7.H to §7.O). Phase 1b (T228) is implemented on the branch `t228-step2-routing-classes-gates-rollup-shadow`: the mapping as code (`routing_mapping.py`), the classes, gates and roll-up (`structure_routing.py`), `structure_route`, `route_reasons`, `mixed_locus` and the route of each core recorded **beside** the old gate (guide §2.4, dictionary §7.P to §7.R); on the 116 real BGCs the recorded routes equal section 10 of the impact appendix. Phase 1c (T229) is implemented on the branch `t229-step2-analog-hit-and-hint-smiles`: `analog_hit` (the MIBiG KnownClusterBlast top hit and FunBGCeX's Similar BGC, by name only, `structure_routing.analog_hits`) and `hint_smiles` (antiSMASH's `region_predictions` core structure from its JSON, `routing_evidence.region_hints`), recorded on every record that has one and never used (guide §4.10, dictionary §7.S and §7.T); on the 116 real BGCs 23 carry an analog hit (17 of the 45 on a `B_*` route) and 33 a hint (25 wildcard-only). The engines followed the old gate until T233. Phase 1d (T233) is implemented on the branch `t233-step2-the-route-drives-the-engines`: RAIChU runs only for a locus whose route is `A_ASSEMBLE`, the A-domain calls are recorded for an `A_ASSEMBLE` locus and for the NRPS-like cores of an `A_PARTIAL` one (flagged `low_confidence`, no SMILES), the RiPP hunter reports core-peptide candidates only, MASPR is asked about the cores the route allows (`funsuite maspr` and `--engine maspr`), the other routes run no engine; on the 116 real BGCs the alias is `Tier A` for 21 (35 before) and 1 of the 33 stored SMILES survives (guide §2, impact appendix section 11). Phase 1e (T234) assembles the alternatives where the predictors of an `A_ASSEMBLE` locus disagree (guide 4.11). Phase 1f (T237) is implemented on the branch `t237-step2-a-domain-calls-for-the-fused-pks-nrps-nrps-module`: T233 recorded the `A_PARTIAL` contribution of a fused PKS-NRPS protein and ran nothing for it; now the A domain(s) of that NRPS module are called by the same predictors and recorded (`low_confidence`, no SMILES, no RAIChU, no AT domain) in a `B_HOMOLOGY` locus; on the 116 real BGCs that is `Rickiella_edulis` BGC_007 only (guide §2.2). Phase 1g (T238) is implemented on the branch `t238-step2-top-k-within-the-cap-and-first-drawable-headline`: the predictors' own calls are the options of a disagreeing A domain and the recorded top-k is added only while the combinations fit the cap, and the headline assembly uses, for an A domain whose top call RAIChU cannot draw, the first call in `predictor_calls` order that it can (decision D19); on the 116 real BGCs only demo BGC_008 changes: its headline is now a whole cyclic tetrapeptide (guide 4.11) Phase 2a (T230) is implemented on the branch `t230-steps-3-and-4-carry-the-structure-route`: Steps 3 and 4 copy `structure_route`, `structure_source` and the first of `route_reasons` into their records and the last two columns of their TSVs (`null` / `N/A` for an older Step 2 report), say `route <name>: no structure is predicted for this route` in `metadata.withheld` where the route holds no structure (115 of the 116 BGCs), and run the BGC-level tools for every route, `SKIP` included; what is scored is unchanged (impact appendix section 14) |

### 1.4 Vocabulary: "tier" already has three meanings and a stale glossary entry

The reference card uses "Tier A / Tier B" for how predictable a product is. The repository already uses the word for three other things (the MASPR wording is the second one again), and a glossary entry describes a tier that no code produces:

| Meaning | Values | Where |
| :-- | :-- | :-- |
| Consensus agreement (Step 1) | `High` (4 or more distinct tools), `Medium` (2 or more), `Low` | `consolidation/consolidator.py:40-44`, `models.py`, `docs/data_dictionary.md` §10.B, `web/src/pages/HelpPage.tsx:188` |
| Tractability tier (Step 2) | `"Tier A"`, `"Bypassed"` | `models.py:337`, the gate, five hard-coded web comparisons: `TractabilityFunnel.tsx:21`, `BgcDataGrid.tsx:121`, `ChemicalStructureViewer.tsx:82`, `DiscoveryPage.tsx:129`, `VisualizerPage.tsx:144`; `isBypassed()` at `web/src/utils/bypassReason.ts:114` |
| MASPR wording "Tier A BGC / A-domains" | same meaning as the previous row | `maspr.py`, `cli.py`, `docs/step_02_structure_prediction.md` §4.3 |
| Test tiers | `unit`, `heuristic`, `integration` | `tests/conftest.py`, `pyproject.toml`, `.github/workflows/ci.yml` |
| Glossary entry "Tractability Tier B & C" (badge "Iterative / Non-Modular") | none: **no code ever produced a Tier B or C** | `web/src/pages/HelpPage.tsx:212` |

Decision D3 settles the collision: the code says `structure_route`, the interface says plain words, and `tractability_tier` survives until the next minor version as a derived alias (section 7.3, item 9). The stale Help entry is fixed by T231.

## 2. Decisions D1 to D19

D1 to D17 were made by the user on 2026-10-08, in five rounds of questions; D18 is the approval of the mapping, the lists and the open questions, given the same day; D19 is the user's answer, the same day, to the three questions card T234 left open. The wording below follows the user's. Every one is binding. The last two columns say where the decision lands.

| # | Decision (the user, 2026-10-08) | Lands in | Card |
| :-- | :-- | :-- | :-- |
| D1 | **Adoption: phased, backend first.** Phase 1 = per-core classification and routes in Step 2, keeping `tractability_tier` as a derived alias. Phase 2 = carry the route into Steps 3 and 4, the exports, the CLI, Snakemake and the web runner. Phase 3 = the web UI. Separate cards, merged separately; nothing half-wired. | Section 8 | all |
| D2 | **Where: Step 2 reads files already on disk**: the antiSMASH region GenBank (`aSModule`, `aSDomain` including the KS subtype, and `contig_edge`), the antiSMASH JSON (`active_site_finder` and `region_predictions`), FunBGCeX per-protein `core` and `domain_organization` (`<genome>_analysis.csv`, and `/core` in the cluster GenBank) and f-BGM per-gene labels. **No new Step 1 field.** Each BGC record gains per-core routes and a locus route. | Sections 4, 5, 7 | T227 |
| D3 | **Naming.** `structure_route` in code (`A_ASSEMBLE`, `A_PARTIAL`, `B_HOMOLOGY`, `B_CLASS`, `REVIEW`, `SKIP`). The interface says plain words (Assembled, Partial, Homology analog, Class only, Needs review, Skipped), not "Tier". `tractability_tier` stays one release as a derived alias (Tier A = assembled or partial; Bypassed = the rest); "one release" is the next minor version (D18, item 9). Fix the stale Help entry "Tractability Tier B & C" (`HelpPage.tsx:212`). | Sections 1.4, 3.1, 7.3 | T228, T233, T231 |
| D4 | **Analog: record the hit only, no analog SMILES.** A separate object with the reference accession, name and similarity from the MIBiG KnownClusterBlast top hit and the FunBGCeX Similar BGC (both are names only; `funsuite setup` downloads no MIBiG structures). A later card may add structures. BGC-MAP candidate ranking for Tier B is therefore deferred. | Sections 3.2, 7.2 | T229 |
| D5 | **Roll-up precedence (locus route):** `REVIEW` > `B_CLASS` > `B_HOMOLOGY` > `A_PARTIAL` > `A_ASSEMBLE`. `A_PARTIAL` cores never raise the locus; tailoring cores are excluded; export the per-core routes and `mixed_locus`. | Section 6 | T228 |
| D6 | **NRPS gate failure:** an iterative signature (G3) gives `B_HOMOLOGY`; every other failure gives `REVIEW`. | Section 5.3 | T228 |
| D7 | **G1 = at least 2 A-T modules, the initiation module counted** (the card's "2 complete C-A-T" would reject a dipeptide NRPS). Source: antiSMASH `aSModule` when the region exists, else the FunBGCeX per-protein domain order; if the two disagree, `REVIEW`. | Section 5.1 | T227, T228 |
| D8 | **Unmapped labels.** The table is completed (all 97 active antiSMASH rules, the 32 FunBGCeX labels, f-BGM's 7 families) and **the user approves the mapping before any code**. A test requires every rule to be *classified*; it replaces the card's "fail the build on any rule missing", which would fail on day one. | Section 4.4 | T226, T228 |
| D9 | **G3 = a curated list of MIBiG accessions of iterative fungal NRPS** (enniatin, beauvericin, bassianolide, ferricrocin-type, ...), every accession verified from the literature and **shown to the user for approval**, matched against the cluster's MIBiG top hit. No match: the gate passes with `iterative_risk = 'unknown'`. | Section 5.1 | T226, T228 |
| D10 | **Votes.** CoreFinder and BGC-MAC product-class votes only raise a conflict; routes come from the core-enzyme tools (antiSMASH, FunBGCeX, f-BGM). BGC-MAC is not used by the gate (Step 3 runs after Step 2; it may add a conflict flag in Step 3 later). The five GCF BGCs that are Tier A only through a CoreFinder class replacing `Other` (`consolidation/etl.py:1544`) become `SKIP`; `consensus_class` display is unchanged and routing ignores it. | Sections 4.2, 5.1 | T228 |
| D11 | **RiPP: `A_PARTIAL`, core-peptide candidates only, no SMILES** (a SMILES only for a future curated table of fungal RiPP chemistries). | Section 3.2 | T233 |
| D12 | **NRPS-like: `A_PARTIAL`, substrate only, no SMILES** (the 13 stored one-residue SMILES disappear). | Section 3.2 | T233 |
| D13 | **Tools.** PARAS/PARASECT as a later, separate card only (a local A-domain predictor; AGPL-3.0 code, CC BY 4.0 models on Zenodo 18682178, its own env, a licence record, scikit-learn 1.8 against Python 3.9 to test, `--model_dir` pre-filled at setup so nothing downloads at run time). **Not** DeepSeMS, **not** PRISM 4 (web app only). | Section 8 | T232 |
| D14 | **`SKIP` means no structure routing only.** BGC-level tools (BGC-MAC, CHAMOIS, bioactivity) still run on `SKIP` loci. | Section 3.2 | T230 |
| D15 | **`hint_smiles`.** The antiSMASH `region_predictions` core structure is recorded as `hint_smiles` with `collinearity_assumed = true`; never scored, never shown as predicted; wildcard fragments flagged (T113); not given to BGC-MAP, NPClassifier, ClassyFire or ADMET-AI. | Section 7.2 | T229 |
| D16 | **G2 for NRPS: pass with `integrity_flag = not_assessed`**, shown as a visible route reason (antiSMASH `--asf` covers PKS, thioesterase and p450 only). A deviation from the card's rule R3 for this one gate. PKS integrity from `active_site_finder` is recorded, but a PKS never assembles. | Section 5.1 | T227, T228 |
| D17 | **G5: any predictor call counts** (antiSMASH non-`X` consensus, a Stachelhaus-NN match, a MASPR ranking). Confidence is stored as given, `null` allowed. Keep the top-k alternatives and the assembly cap of 8; record which predictors called each domain. | Section 5.1 | T227, T228, T234 |
| D18 | **The 29 answers of 2026-10-08** ("Approve all 29 recommendations"): the approval of the label mapping and of the G3 lists (items 11 to 29), and the answers to the ten open questions of section 11 (items 1 to 10). The full list, with where each lands, is section 2.2 and card T226. | Sections 2.2, 4 to 8, 11 | [T226](remediation/tasks/T226-the-user-approves-the-label-mapping-and-the-iterative-nrps-list.md), then all |
| D19 | **After T234 (2026-10-08).** (A) **Top-k against the cap:** the alternatives are built from the predictors' own calls first, and each recorded top-k substrate is added one by one, in a fixed order, only while the number of combinations still fits within `assembly_cap` (8); one that would push it past 8 is skipped. (B) **The cap counts 8 assemblies in total, the headline included** (as implemented). (C) **The headline prefers the first RAIChU-drawable call:** where the top call of an A domain is a substrate RAIChU cannot draw, the headline uses the first call, in `predictor_calls` order, that it can (the user chose this knowingly: a FunSuite heuristic overrides a tool's top call for that domain), so more `A_ASSEMBLE` records carry a whole structure. The choice is recorded openly and the top-call combination stays a ranked alternative. | Sections 2.2, 5.1, 7.2 | T238 |

### 2.1 Settled together with the decisions D1 to D17

- **T204's iterative-PKS rule is subsumed.** HR-PKS, NR-PKS and PR-PKS cores, and the PKS part of a fused PKS-NRPS, go to `B_HOMOLOGY`; the NRPS module of a fused PKS-NRPS adds an `A_PARTIAL` contribution. T204's raw-class rule (`TractabilityGate.iterative_pks_evidence`, `step2_structure_predictor.py:245`) and its record (`IterativePksEvidence`, `models.py:301`) are replaced by per-core evidence in T233; the documented limits of T204 (PR-PKS and the hybrids left Tier A "until the user opens a card", `docs/step_02_structure_prediction.md` §2.1 last bullet) end here.
- **"The catalog is immutable" (card rules R4 and N2) is read as "routing never changes `bgc_type`, boundaries or `consensus_class`".** The literal reading is false in this repository: a web job rewrites the consolidated JSON with Steps 2 to 4 embedded (`enrich_consolidated_json`, `server/pipeline_runner.py:509-538`, called at `:1840`; the finished run keeps its Steps 2 to 4 in that one file). The CLI and Snakemake do not rewrite it, and `GET /api/results` merges in memory and writes nothing (T151). The test that guards the reading compares those three fields before and after routing, not the file's hash.
- **The reference card's pack ids, numbering and profiles are not carried over.** I02, A00, A01, A03, A13, B04, B05, V01, N1 to N6, the "five-step layout", "frozen catalog", `tests/pipeline/test_step_overlap.py` and the `default`/`additional` profiles do not exist in this repository (no match in `src`, `workflow`, `docs`, `tests` or `config`). This design uses the repository's own: four steps (structure prediction is Step 2), cards `T<id>` with a `**Status:**` line, tests as flat `tests/test_*.py`.
- **Card ids.** The next free id was T226 (T218 is retired and never reused). This design uses T226 to T236; T237 was added after phase 1d (the fused PKS-NRPS module's A-domain calls), T238 after the user's answers on T234 (D19) and T239 was found by T238 (the web note).

### 2.2 D18: the 29 answers of 2026-10-08

The user's words: "Approve all 29 recommendations". Each answer is the recommendation of its question. `M-Qnn` is a question of the mapping file's section (h), `D-Qn` one of section 11 below. The full table, with where each answer lands, is in card [T226](remediation/tasks/T226-the-user-approves-the-label-mapping-and-the-iterative-nrps-list.md).

| # | Answer | Question | Lands in |
| :-- | :-- | :-- | :-- |
| 1 | Union rule: a core named by ANY of antiSMASH, FunBGCeX, f-BGM is routed; another tool's silence is not a conflict | M-Q01 | 4.1, 4.5 |
| 2 | The same gene as NRPS and NRPS-like: the domain order decides; REVIEW only without one | M-Q22, D-Q1 | 4.5 |
| 3 | The NRPS proteins of one locus are one assembly line for G1 | D-Q2 | 5.1 |
| 4 | G4 with no antiSMASH region: REVIEW | D-Q4 | 5.1 |
| 5 | A mixed locus: RAIChU runs only when the LOCUS route is `A_ASSEMBLE` | D-Q5 | 3.2, 6 |
| 6 | G3 and another gate fail together: G3 decides, `B_HOMOLOGY`, the other codes recorded | M-Q04, D-Q10 | 5.3 |
| 7 | An unclassified label at run time: REVIEW and a warning, plus a failing unit test against the pinned antiSMASH snapshot | D-Q7 | 4.4 |
| 8 | `min_at_modules` = 2 and `assembly_cap` = 8 are `TOOL_DEFAULTS` constants, no CLI option, recorded in `metadata.parameters` | D-Q9 | 7.1 |
| 9 | The alias `tractability_tier` is kept until the next minor version (the repository is 0.1.0, no tag) | D-Q8 | 7.3 |
| 10 | T228 stays split: T228 is the shadow phase (route computed and recorded beside the old gate), T233 the engine flip | phases | 8 |
| 11 | icsbgc does not nominate an ICS core (D10 holds: the routing tools are antiSMASH, FunBGCeX and f-BGM); demo NC_007198.1 BGC_001 becomes SKIP | M-Q21, D-Q3 | 4.2 |
| 12 | G3 matches on the routed core's own locus tag in the MIBiG hit's `synteny_genes`, accession compared without the `.N` suffix, no cluster-similarity threshold (the search's own floor, identity > 45 and query coverage > 40, stays) | M-Q05 | 5.1 |
| 13 | antiSMASH `NRP-metallophore` on a fungal NRPS is an iterative-risk nominator: G3 fails by label | M-Q03 | 5.1 |
| 14 | FunBGCeX "Similar BGC" is matched against a second curated list of FunBGCs ids (table G3b) | M-Q06 | 5.1 |
| 15 | The "proposed" entries IT-05, IT-06, IT-07 are in the G3 list | M-Q07 | 5.1 |
| 16 | The G3 MIBiG list holds only accessions present in the shipped KnownClusterBlast 4.0 database (a test enforces it); BGC0002884, BGC0003130, BGC0003047 stay in the data file as inactive | M-Q08 | 5.1 |
| 17 | BGC0000900 and BGC0000901 are excluded | M-Q09 | 5.1 |
| 18 | DMATS is a tailoring core, excluded from the roll-up when another scaffold-forming core exists; a DMATS-only locus is `B_CLASS` | M-Q02 | 4.6, 6 |
| 19 | Bacterial-type rules that fire in a fungal genome: REVIEW (65 rules; `betalactone` alone decides four BGCs) | M-Q10 | 4.3 |
| 20 | A lone prenyl-diphosphate-synthase locus (antiSMASH terpene-precursor, FunBGCeX PPPS, f-BGM PPPS): SKIP | M-Q11 | 4.3, 4.6 |
| 21 | A lone tailoring prenyltransferase locus (FunBGCeX PT (UbiA), PT (PaxC), PT (CosA); f-BGM PT): REVIEW | M-Q12 | 4.3, 4.6 |
| 22 | Add the class `CDPS` (antiSMASH CDPS, fungal_CDPS, RCDPS; FunBGCeX RCDPS): `B_CLASS` | M-Q13 | 4.3 |
| 23 | Add the class `PHOSPHONATE` (antiSMASH phosphonate, phosphonate-like; FunBGCeX PEPM): `B_CLASS` | M-Q14 | 4.3 |
| 24 | NAPAA and ePLS are `NRPS_ITERATIVE`: `B_HOMOLOGY` (analog: the epsilon-poly-L-lysine entry BGC0002174) | M-Q15 | 4.3 |
| 25 | Add the class `OTHER_FUNGAL_REPORTED` (nitropropanoic_acid, cytokinin): `B_CLASS` | M-Q16 | 4.3 |
| 26 | The five loose-only rules fatty_acid, lysine, quinone_isoprenoid_chain, halogenated, saccharide: SKIP | M-Q17 | 4.3 |
| 27 | antiSMASH `RiPP-like` is `RIPP_BACTERIAL_TYPE`: REVIEW | M-Q18 | 4.3 |
| 28 | A fungal RiPP needs a precursor ORF for `A_PARTIAL`; otherwise REVIEW | M-Q19 | 4.3 |
| 29 | antiSMASH `PKS-like` is `PKS_BACTERIAL_TYPE`: REVIEW | M-Q20 | 4.3 |

#### D19: the three answers of 2026-10-08 on T234

Card T234 left three choices open and asked. The user answered the same day (card [T238](remediation/tasks/T238-step2-top-k-within-the-cap-and-the-first-drawable-call-as-headline.md) implements them):

| # | Question (T234) | The user's answer | What it means in the code |
| :-- | :-- | :-- | :-- |
| A | D17 says "keep each predictor's top call, then its recorded top-k", implemented literally; with live MASPR two disagreeing domains already exceed 8 combinations and no alternative is assembled. Gentler rule? | **Predictor calls first; add each recorded top-k substrate only while the combinations still fit in 8** (the recommendation) | `assembly_alternatives.choose_options`: the options of a disagreeing domain are its predictors' own calls (the headline's first); the headline tool's recorded `alternative_substrates` are then candidates, taken one recorded rank at a time across the disagreeing domains in genomic and protein order, each added while the product of the option counts stays within the cap and otherwise skipped (`DisagreeingDomain.top_k_skipped`); the case where the calls alone exceed the cap is T234's: nothing is enumerated, the headline stands alone, `combinatorial_cap_exceeded` |
| B | Does the cap count 8 assemblies in total, the headline included, or 8 alternatives besides it? | **8 in total, the headline included** (as implemented) | Unchanged |
| C | BGC_008's default headline is a fragment because the top call (`4clBza`) is one RAIChU cannot draw, while the second reading (Stachelhaus-NN `Ala`) is whole. Should the headline prefer a drawable call? (The recommendation was to keep the top-1: D17.) | **"Yes, prefer the first drawable call"**, knowing that a lower-ranked FunSuite heuristic may then override the tool's top call for that domain | `RaichuRunner.resolve_substrate`: for an NRPS module whose top call `RaichuRunner.map_substrate` cannot name, the first call of `predictor_calls` (rank order) it can; per domain; recorded as `substrate_source` `step2-first-drawable-call` with `funsuite-heuristic:first-drawable-call`, the call set aside and the reason, in `raichu_details.modules[]` and `metadata.first_drawable_calls`; `predicted_monomer_sequence` follows what RAIChU drew; the top-call combination is a ranked alternative |

D19 refines D17 and does not replace it: any predictor's call still counts for G5, confidence is stored as given, every predictor that called a domain is recorded, the cap is a constant with no option, an alternative is never scored and never reaches Step 3, Step 4 or BGC-MAP, and an `AT` domain is never varied.

## 3. The routes and the workflow each follows

### 3.1 The six routes

| Route (code) | Interface word | Meaning | Assigned to |
| :-- | :-- | :-- | :-- |
| `A_ASSEMBLE` | Assembled | Assemble a backbone structure from the module architecture and the A-domain calls | A multi-module collinear NRPS that passes G1 to G6 |
| `A_PARTIAL` | Partial | Report building blocks only; **no SMILES** | NRPS-like cores (the substrate), fungal RiPP precursors (core-peptide candidates), and the NRPS module of a fused PKS-NRPS (as a contribution inside a `B_HOMOLOGY` locus) |
| `B_HOMOLOGY` | Homology analog | No SMILES; the closest characterised reference is recorded | Iterative and hybrid PKS (HR-, NR-, PR-PKS, unresolved type I, type III, fused PKS-NRPS), and an NRPS with an iterative signature (G3) |
| `B_CLASS` | Class only | No SMILES; the class is recorded, and the reference when there is one | Terpene synthase cores, isocyanide synthases, cyclodipeptide synthases, phosphonate PEP mutases, the fungal-reported pathways (3-nitropropanoic acid, cytokinin), and a locus whose only core is a DMATS (items 18, 22, 23, 25) |
| `REVIEW` | Needs review | Evidence is missing, the tools disagree, a label is unclassified, or a gate failed | Any core the other routes cannot take: a bacterial-type profile that fires in a fungal genome (65 antiSMASH rules, `RiPP-like`, `PKS-like`), a lone tailoring prenyltransferase, a fungal RiPP without a precursor ORF, an NRPS that fails a gate other than G3 (items 19, 21, 27, 28, 29) |
| `SKIP` | Skipped | No structure routing | A locus with no scaffold-forming core among the routing tools: no core at all, only a prenyl diphosphate synthase, or only primary-metabolism rules (items 20, 26) |

The code values are fixed by D3. The words are the interface's; the web never prints the code values or the word "Tier" (T231).

### 3.2 Workflow per route

"Compound-level" tools score or classify a structure (NP-Classifier and ClassyFire in Step 3; the PIKAChU mass, ADMET-AI and Deep-PK in Step 4) and run **only on a non-empty, non-partial SMILES** (T113, decision 19). "BGC-level" tools read the region or the report and need no structure (BGC-MAC and CHAMOIS in Step 3, plus the MIBiG chemical class and the FunSuite rule-based class; Step 4 has no BGC-level tool today, since its bioactivity scores and targets are `null`, `docs/step_04_bioactivity_and_properties.md` §1). BGC-level tools run for every route, `SKIP` included (D14).

| Route | A-domain calls (antiSMASH consensus, Stachelhaus-NN, MASPR) | RAIChU | BGC-MAP | Recorded in the Step 2 record | Step 3 | Step 4 |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| `A_ASSEMBLE` | Every A domain of the core: antiSMASH's consensus where it is not `X`, the Stachelhaus-NN fill, MASPR when asked (`--engine maspr` or `--maspr-output`). Each call is kept with its predictor | **Yes**, only when the locus route is `A_ASSEMBLE` (item 5), on the core's antiSMASH region, with up to 8 alternative assemblies where predictors disagree (D17, T234) | Scores a **whole** SMILES only | Substrate, confidence (as given, `null` allowed), top-k alternatives and `predictor_calls` per A domain; `predicted_monomer_sequence`; `predicted_structure_smiles` (whole, or a flagged fragment); `tailoring_modelled = false`; the route reason `integrity_not_assessed` (the core's `integrity_flag` is `not_assessed`, D16); `hint_smiles`; the analog hit | BGC-level: yes. Compound-level: on a whole SMILES | Compound-level: on a whole SMILES |
| `A_PARTIAL` | NRPS-like: the A domain's substrate (antiSMASH, Stachelhaus-NN, MASPR when asked), flagged `low_confidence`. RiPP: none (no A domain) | No (D11, D12) | No | NRPS-like: the substrate, `predictor_calls`. RiPP: the core-peptide **candidates** of the hunter (`funsuite-heuristic:ripp-hunter`, a hypothesis). **No SMILES.** `hint_smiles` when antiSMASH made one | BGC-level: yes. Compound-level: none (no SMILES) | none |
| `B_HOMOLOGY` | Only the NRPS module of a fused PKS-NRPS core (its `A_PARTIAL` contribution): the same predictors as an NRPS-like core's, each call `low_confidence`, never an AT domain (acted on by T237; T233 recorded the contribution and ran nothing for it). None for a PKS-only core | No | No | The **analog hit** (MIBiG KnownClusterBlast top hit, FunBGCeX Similar BGC: accession, name, similarity; no structure, D4); the PKS architecture (KS subtype, domain order, release domain) and, for a PKS, the active-site checks of `active_site_finder` (recorded, never gating); `iterative_risk`; `hint_smiles` (collinearity assumed); for a fused PKS-NRPS core, the substrate and `predictor_calls` of its NRPS module's A domain (T237). **No SMILES** | BGC-level: yes. Compound-level: none | none |
| `B_CLASS` | No | No | No | The class (terpene synthase family, ICS), the analog hit when there is one. **No SMILES** | BGC-level: yes. Compound-level: none | none |
| `REVIEW` | No engine; the evidence already harvested is kept | No | No | Every reason code (`route_reasons`), the per-core evidence, the labels that were read. No SMILES | BGC-level: yes. Compound-level: none | none |
| `SKIP` | No | No | No | The reason `no_core_enzyme` and, when CoreFinder named a class, the vote as a note (it never routes, D10). No SMILES | BGC-level: **yes** (D14). Compound-level: none | none |

Reading notes.

1. **The order of work inverts.** Today the gate runs first and decides who gets MASPR and RAIChU (`predict_bgc` returns a Bypassed record before any harvest, `step2_structure_predictor.py:3356-3388`; the MASPR pre-pass runs only for gate-passing, non-RiPP BGCs, `:2037-2038` and `:4013-4014`). After this design the evidence harvest runs first (T227), the route follows (T228), and the engines follow the route (T233). MASPR, which is opt-in and costs a model load, is asked only about the A domains of cores that passed G1, G3, G4 and G6 (and about `A_PARTIAL` NRPS-like cores); the cheap calls (antiSMASH consensus, Stachelhaus-NN) run for every NRPS core, because G5 needs them.
2. **RiPP loses its SMILES (D11).** Today a RiPP cluster goes through the hunter and a RAIChU linear peptide (`step2_structure_predictor.py:3390-3542`), and only if a region GenBank is found. On this host the 5 BGCs whose consolidated class is RiPP are FunBGCeX `RiPP PP`-only loci with no antiSMASH region, so the hunter did not run and none has a SMILES; the rule changes no stored value there, and it removes RAIChU's linear peptide (`is_cyclic` is always false, `ripp.py`) for any future RiPP region.
3. **Mixed loci.** The locus route (section 6) says what the interface shows; each core keeps its own route, and an engine runs on a core according to the core's route. RAIChU runs only when the **locus** route is `A_ASSEMBLE` (decided, item 5): in a `B_CLASS` or `B_HOMOLOGY` locus the `A_ASSEMBLE` core is recorded as such and gets no structure, so the cluster's `predicted_structure_smiles` is never the structure of one core of a mixed locus.
4. **The NRPS module of a fused PKS-NRPS (T237).** The contribution is acted on in a `B_HOMOLOGY` **locus** only, as the table says: a fused core in a `B_CLASS` locus (beside a terpene synthase) or in a `REVIEW` locus has its contribution recorded and no A-domain call, as an NRPS-like core has none there. The rule is `structure_routing.nrps_module_loci`, read by `plan_engines` and by `RoutingResult.maspr_loci`; the predictors are the ones an NRPS-like core's calls use (MASPR only when asked).
5. **A record carries no SMILES unless its route is `A_ASSEMBLE`.** `hint_smiles` and the analog hit are separate objects and never fill `predicted_structure_smiles` (D4, D15).

### 3.3 What the person sees (plain words, T231, T236)

| Route | Word | Short reason shown (from `route_reasons`) |
| :-- | :-- | :-- |
| `A_ASSEMBLE` | Assembled | "Collinear NRPS, N A-T modules, A-domain calls from <predictors>; tailoring not modelled; catalytic integrity not assessed" |
| `A_PARTIAL` | Partial | "Building blocks only: substrate of the A domain" / "core-peptide candidates" |
| `B_HOMOLOGY` | Homology analog | "Iterative or hybrid PKS: no assembly; closest characterised cluster: <name, similarity>" |
| `B_CLASS` | Class only | "<terpene synthase / isocyanide synthase>: class recorded, no structure" |
| `REVIEW` | Needs review | The reason codes, verbatim: no reason is invented |
| `SKIP` | Skipped | "No core enzyme found by antiSMASH, FunBGCeX or f-BGM" |

The alias `tractability_tier` is `"Tier A"` for `A_ASSEMBLE` and `A_PARTIAL` and `"Bypassed"` otherwise, and the web stops reading it in T231.

## 4. Core classes and the mapping

### 4.1 What a core is

A **core** is one enzyme nominated by at least one routing tool, keyed by the input identifier (`locus_tag`; the reference card's rule R6: follow the input files' identifiers, annotate each protein once even when several miners found it). One protein can carry two classes: FunBGCeX writes `ICS,NRPS-like` for one protein of `GCF_000585535.1`, and antiSMASH writes `NRPS` and `T1PKS` for the one fused PKS-NRPS protein of `Rickiella_edulis`; such a protein is two nominations of one protein, resolved to its classes before routing. A route belongs to a core. The NRPS cores of one locus are summed for the module count of G1: all NRPS proteins of a BGC are one assembly line (decided, item 3). A core named by any of antiSMASH, FunBGCeX and f-BGM is routed, and another tool's silence is not a conflict (the union rule, item 1).

### 4.2 Sources and their roles (D2, D10)

| Source | What is read, and where | Role |
| :-- | :-- | :-- |
| antiSMASH 8.0.4 (Step 1) | **Region GenBank** (`<scaffold>.regionNNN.gbk`, chosen as RAIChU chooses it, `raichu_details.region_file`): per CDS the `gene_functions` lines `biosynthetic (rule-based-clusters) <rule>: <component>` (the rule that nominated the protein); `aSModule` (`type`, `domains`, `locus_tags`, flags `complete`, `starter_module`, `final_module`, `iterative`); `aSDomain` with `domain_subtypes` (the KS subtype `Iterative-KS`, `Modular-KS`, `Trans-AT-KS`, `Enediyne-KS`, `Hybrid-KS`); the `region` qualifier `contig_edge`. **JSON**: `modules["antismash.modules.active_site_finder"].pairings` and `modules["antismash.modules.nrps_pks"].region_predictions` | Routing source |
| FunBGCeX 1.0.1 (Step 1) | `funbgcex/results/<genome>_results/CSVs/<genome>_analysis.csv`: per protein `locus_tag`, `scaffold`, `start`, `end`, `core` (a class, or two joined by a comma), `domain_organization` (domain order, no coordinates); the cluster GenBank carries the same as `/core="<class>; <order>"`. `allBGCs.csv` "Similar BGC" feeds the analog hit (T229) | Routing source |
| f-BGM (Step 1) | `ToolEvidence.metadata.putative_core_enzyme`, a `{locus_tag: [labels]}` map of 7 families (PKS, NRPS, TC, PT, PKS-NRPS, TS-chimeric, PPPS; `f-bgm.py:25`, `core_enzyme_list.npy`); a locus with no core is labelled `Other`. The repository parser keeps it (`consolidation/parsers/fbgm.py:141-171`) | Routing source |
| CoreFinder (Step 1) | The product class of its region (`Alkaloid`, `NRP`, `Other`, `Polyketide`, `RiPP`, `Saccharide`, `Terpene`) in `ToolEvidence.raw_class` | **Vote only**: it can raise a conflict (G6), never set a route (D10). Its class can still replace `consensus_class` `Other` (`consolidation/etl.py:1544`); routing ignores `consensus_class` |
| BGC-MAC (Step 3) | Runs after Step 2 | **Not read** by the gate (D10); a Step 3 conflict flag may come later |
| icsbgc, SMIPS, CASSIS (Step 1) | icsbgc's PF05141 anchor scan, SMIPS anchors (`KS-only`, `trans-AT`, `PKS`, `NRPS-like*`, `DMATS`), CASSIS boundaries | **Not routing sources** (D10, confirmed for icsbgc by item 11). icsbgc does not nominate an ICS core, SMIPS anchors do not route and CASSIS boundaries carry no class; all three stay displayed. antiSMASH `isocyanide` and FunBGCeX `ICS` use the same PF05141 profile, so on a default run icsbgc adds nothing; the one BGC only it describes (demo `NC_007198.1` BGC_001) is `SKIP` |

### 4.3 Class and route (the decisions, class by class)

The class names are those of the approved mapping file, which is authoritative for the table and the names (this design's earlier working names `NRPS` and the bare bacterial-type families are replaced by `NRPS_MODULAR` and the `*_BACTERIAL_TYPE` classes); the routes per class are the user's decisions. A `Scaffold` class forms the product's scaffold and enters the roll-up; a non-scaffold class (`INDOLE_DMATS`, `PT_TAILORING`, `TERPENE_PRECURSOR`, `PRIMARY_OR_ACCESSORY`, `NO_CORE`) is excluded from it whenever a scaffold-forming core exists (section 4.6).

| Canonical class (mapping CC-id) | Route | Decision |
| :-- | :-- | :-- |
| `NRPS_MODULAR` (CC-01; a multi-module, collinear candidate) | `A_ASSEMBLE` if G1 to G6 pass; `B_HOMOLOGY` if G3 matches (the curated MIBiG list, the FunBGCs list G3b or the antiSMASH label `NRP-metallophore`; G3 decides when another gate fails too); `REVIEW` for every other failure | D6, items 6, 12 to 17 |
| `NRPS_ITERATIVE` (CC-02; the polymerase labels NAPAA and ePLS) | `B_HOMOLOGY` | Item 24 |
| `NRPS_LIKE` (CC-03) | `A_PARTIAL`, substrate only, no SMILES | D12 |
| `NRPS_BACTERIAL_TYPE` (CC-04; `thioamide-NRP`) | `REVIEW` | Item 19 |
| `PKS_HR`, `PKS_NR`, `PKS_PR`, `PKS_T1_UNRESOLVED`, `PKS_T3` (CC-05 to CC-08, CC-11) | `B_HOMOLOGY` | T204 subsumed (section 2.1); the card |
| `PKS_NRPS_FUSED` (CC-09) | `B_HOMOLOGY`, plus an `A_PARTIAL` contribution for its NRPS module | Section 2.1 |
| `PKS_NRPS_MODULAR` (CC-10; from architecture only) and `PKS_BACTERIAL_TYPE` (CC-12: `T2PKS`, `transAT-PKS`, `HR-T2PKS`, antiSMASH `PKS-like` and the other bacterial PKS rules) | `REVIEW` | The card; item 29 for `PKS-like`; none seen in the 116 BGCs |
| `TERPENE_SYNTHASE` (CC-13) | `B_CLASS` | The card |
| `TERPENE_PRECURSOR` (CC-14; antiSMASH `terpene-precursor`, FunBGCeX and f-BGM `PPPS`) | non-scaffold: `SKIP` when alone, excluded from the roll-up otherwise | Item 20 |
| `INDOLE_DMATS` (CC-15) | non-scaffold, a tailoring core: `B_CLASS` when alone, excluded from the roll-up otherwise | D5, item 18 |
| `PT_TAILORING` (CC-16; FunBGCeX `PT (UbiA)`, `PT (PaxC)`, `PT (CosA)`, f-BGM `PT`) | non-scaffold: `REVIEW` when alone, excluded from the roll-up otherwise | Item 21 |
| `RIPP_FUNGAL` (CC-17) | `A_PARTIAL` with a precursor ORF (core-peptide candidates only, no SMILES); `REVIEW` without one | D11, item 28 |
| `RIPP_BACTERIAL_TYPE` (CC-18; 31 rules including `RiPP-like`) | `REVIEW` | Items 19, 27 |
| `ICS` (CC-19) | `B_CLASS` | The card |
| `CDPS` (CC-20) | `B_CLASS` | Item 22 |
| `PHOSPHONATE` (CC-21) | `B_CLASS` | Item 23 |
| `OTHER_FUNGAL_REPORTED` (CC-22; `nitropropanoic_acid`, `cytokinin`) | `B_CLASS` | Item 25 |
| `OTHER_BACTERIAL_TYPE` (CC-23; 34 rules, `betalactone` among them) | `REVIEW` | Item 19 |
| `PRIMARY_OR_ACCESSORY` (CC-24; the five loose-only rules `fatty_acid`, `lysine`, `quinone_isoprenoid_chain`, `halogenated`, `saccharide`) | non-scaffold: `SKIP` | Item 26 |
| `NO_CORE` (CC-25; f-BGM `Other`) | `SKIP` for the locus | D10, D14 |
| `OTHER` (CC-26) and a label with no row in the approved table | `REVIEW` with `unclassified_label:<tool>:<label>` and a `step2_warnings` entry; a unit test fails when a label of the pinned snapshot lands here | D8, item 7 |

### 4.4 The mapping and the test that guards it (D8)

The mapping is a table of three vocabularies: the antiSMASH rule names (103 in 8.0.4, 97 active under the default `relaxed` strictness; the repository passes no `--hmmdetection-strictness`, `mining.py:530-585`), the 32 labels of FunBGCeX's own vocabulary (`CoreAnnotation.py` upstream) and the 7 f-BGM families. It lives in [`step_02_structure_routing_mapping.md`](step_02_structure_routing_mapping.md), was approved by the user on 2026-10-08 (T226), and is the data module `routing_mapping.py` (T228), which a unit test keeps equal to it row for row. Rule names are not read from `antismash --help-showall` (it lists no rule names: `grep T1PKS` over its 312 lines gives 0 hits); they are in `hmm_detection/cluster_rules/{strict,relaxed,loose}.txt`.

The test that replaces the card's "fail the build on any rule missing":

- **Unit tier** (a fresh checkout has no antiSMASH): compare `routing_mapping.py` with a committed snapshot of the 103 rule names of antiSMASH 8.0.4, the 32 FunBGCeX labels and the 7 f-BGM families; fail if any is **not classified** or lands on `OTHER` (item 7: a failing unit test against the pinned snapshot). "No core", "tailoring" and "primary or accessory" count as classes, so the test passes on day one.
- **Integration tier** (skips naming what is missing): the same comparison against the installed antiSMASH rule files and FunBGCeX vocabulary.
- **At run time**, a label that is not in the table (a newer antiSMASH adds a rule) is never silently a class and never stops the run: the core is `REVIEW` with `unclassified_label:<tool>:<label>` and a `step2_warnings` entry (`routing-mapping`) (decided, item 7).
- The report records the sha256 of the table and of the iterative-NRPS list that classified it, so a report says which table it was routed with.

### 4.5 When two tools put one protein in different classes (decided, items 1 and 2)

D7 settles disagreement for the module count only. For the class, the union rule applies (item 1): a core nominated by any routing tool is routed, and another tool's silence is not a vote against it (the card's rule R3 would otherwise send to `REVIEW` the 31 of 116 BGCs in which exactly one routing tool names a core). A real conflict is two different classes on the **same gene**, and there the domain order decides (item 2): an `NRPS_MODULAR` call against an `NRPS_LIKE` call on one protein is settled by the architecture (FunBGCeX's per-protein domain order, or antiSMASH's `aSModule`), the core keeps the architecture's class with a `tool_disagreement` flag, and the protein is `REVIEW` with `tools_disagree:<labels>` only when no domain order exists. The refinements the mapping file lists are not disagreements (antiSMASH `T1PKS` is refined by FunBGCeX `HR-PKS`, `NR-PKS` or `PR-PKS`; antiSMASH `NRPS` plus `T1PKS` on one protein is FunBGCeX's `PKS-NRPS`). In the 116 BGCs one protein is affected: `GCF_000585535.1` BGC_054 (f-BGM `NRPS`; FunBGCeX `NRPS-like` with `A-T-R`, one module), which is `NRPS_LIKE` and `A_PARTIAL`.

### 4.6 Tailoring and other non-scaffold cores (decided, items 18, 20, 21, 26)

P450, FMO and methyltransferases are no class here: no routing tool nominates them as cores, so they never enter the roll-up. The classes of the mapping that are **not scaffold-forming** (`INDOLE_DMATS`, `PT_TAILORING`, `TERPENE_PRECURSOR`, `PRIMARY_OR_ACCESSORY`, `NO_CORE`) are excluded from the roll-up whenever a scaffold-forming core exists (D5). The card contradicts itself on DMATS (its section 4 routes `INDOLE_DMATS` to `B_CLASS`; its section 7 excludes DMATS as tailoring); item 18 settles it: DMATS is a tailoring core, excluded when another scaffold-forming core exists. When no scaffold-forming core exists, the locus takes the route of its own non-scaffold class: a DMATS-only locus is `B_CLASS` (item 18), a lone tailoring prenyltransferase `REVIEW` (item 21), a lone prenyl diphosphate synthase and a primary-metabolism rule `SKIP` (items 20, 26). A locus with no core at all is `SKIP`. None of the 116 BGCs combines two lone kinds; for that case T228 takes the roll-up's precedence (`REVIEW` > `B_CLASS` > `SKIP`) and says so in its Outcome.

## 5. Gates G1 to G6, in repository terms

### 5.1 The gates

The gates decide whether an NRPS core group is `A_ASSEMBLE`. All of them are evaluated and every failing reason is recorded (the card: "record a reason code for each failure"), then section 5.3 turns the failures into a route.

| Gate | Question | Rule | Data source (exact) | Real data (116 BGCs) |
| :-- | :-- | :-- | :-- | :-- |
| **G1** modules (D7) | At least 2 A-T modules? | An A-T module is an antiSMASH `aSModule` of `type = nrps` whose `domains` hold an `AMP-binding` domain and a thiolation domain (`PCP`, `PP-binding` or `ACP`); the initiation module counts. FunBGCeX: the number of adjacent `A`,`T` tokens in the `domain_organization` of each NRPS protein of the group. The source is antiSMASH when the region exists, else FunBGCeX; when both are available and the counts differ: `REVIEW` (`module_count_sources_disagree`); neither available: `REVIEW` (`no_module_evidence`); fewer than 2: `REVIEW` (`module_count_below_min`). `min_at_modules = 2` is a constant of `TOOL_DEFAULTS` (no CLI option, item 8). All NRPS proteins of a locus are one group and their modules are summed (item 3) | antiSMASH region GenBank `aSModule`; `<genome>_analysis.csv` `core` and `domain_organization` | 5 NRPS groups have 2 or more A-T modules. The two sources agree on 4 (demo BGC_007 3 and 3, demo BGC_008 4 and 4, `Rickiella_edulis` BGC_027 4 and 4, `GCF_000585535.1` BGC_019 3 and 3) and disagree on GCF BGC_052 (antiSMASH 1, FunBGCeX 2). Counted as the card words it ("complete C-A-T"), demo BGC_007 would disagree (1 against 2) |
| **G2** integrity (D16) | Are the catalytic domains intact? | NRPS: pass, with `integrity_flag = not_assessed` and the route reason `integrity_not_assessed`, shown wherever the route is shown. PKS: `integrity` per core from the active-site checks, recorded and never gating (a PKS never assembles) | JSON `modules["antismash.modules.active_site_finder"].pairings` (KS, AT, DH, ER, KR, ACP, thioesterase, p450 only; run because `mining.py:553` passes `--asf`) | Nothing exists for the NRPS A, T and C domains. Demo region 6 (HR-PKS): KS cysteine found, AT serine found, DH triad not found |
| **G3** iterative signature (D9, items 12 to 17) | Is the cluster a known iterative NRPS? | Fails (`B_HOMOLOGY`, reason `iterative_nrps_signature:<id>`) when any of three nominators fires: (a) the antiSMASH label `NRP-metallophore` is on the region's NRPS cores (item 13); (b) the cluster's MIBiG top-hit accession, version suffix stripped, is an **active** accession of the approved list **and** the routed core's own locus tag is among the hit's `synteny_genes` (item 12; no cluster-similarity threshold, the search's own floor of identity > 45 and query coverage > 40 stays); (c) the FunBGCeX Similar BGC (in an older report, a FunBGCs id kept in `mibig_top_hit`) is in the FunBGCs list G3b (item 14). None: pass, `iterative_risk = unknown`. The list is a data file with an `active` flag: IT-01 to IT-07 active (the proposed IT-05 to IT-07 included, item 15), IT-08 to IT-10 present but inactive until the shipped KnownClusterBlast 4.0 database holds them (item 16; a unit test requires every active accession to exist in the shipped `clusters.txt`), IT-11 and IT-12 excluded (item 17). When another gate fails too, G3 decides (item 6) | `ConsolidatedBGC.mibig_top_hit` (accession and `synteny_genes[].source_locus`), `funbgcs_similar_bgc`, the antiSMASH region GenBank for the label, and the lists of the mapping file (tables G3a and G3b) | Demo BGC_007 and BGC_008: no match. `Rickiella_edulis` BGC_027 and GCF BGC_019: fail by label (their FunBGCs hit FBGC00372 is the SidA gene only and is not in G3b). GCF BGC_052: fails by the FunBGCs list (FBGC00374, SidD); its MIBiG top hit BGC0002710 is an active accession but the NRPS gene is not among the hit's synteny genes. One group stays `A_ASSEMBLE`: demo BGC_008 |
| **G4** complete | Is the region cut by a contig edge? | `contig_edge = True`: `REVIEW` (`contig_edge`). No antiSMASH region: unknown, `REVIEW` (`no_antismash_region`), decided (item 4). G4 gates an NRPS group that would be `A_ASSEMBLE`; an `A_PARTIAL` NRPS-like core is not gated | The `region` qualifier `contig_edge` of the region GenBank. The repository parser does not read it today (`git grep contig_edge src` finds nothing) | 61 of 116 BGCs have a region (57 `False`, 4 `True`: the Rickiella HR-PKS BGC_003, 018, 026, 032, all `B_HOMOLOGY` already); 55 have none |
| **G5** substrates (D17) | Does every A domain have a call? | Any predictor's call counts: antiSMASH's non-`X` consensus, a Stachelhaus-NN match, a MASPR ranking. Confidence is stored as given, `null` allowed. A domain with no call: `REVIEW` (`a_domain_uncalled`). Predictors that disagree: keep the top-k (`alternative_substrates`, five today) and enumerate assemblies up to `assembly_cap = 8`; above it, the top-1 assembly and the flag `combinatorial_cap_exceeded` (**implemented in T234 and refined by T238, decision D19**: how the options, the count, the order and the record are defined is guide 4.11 and data dictionary 7.U to 7.W; the predictors' own calls are the options and the recorded top-k is added only while the combinations fit the cap; the headline is combination 1, so a BGC costs at most 8 assemblies in all, and the flag is `alternatives_search.combinatorial_cap_exceeded`, true only when the predictors' own calls alone exceed the cap; since T238 the headline's substrate for an A domain is the first call RAIChU can draw where the top call is one it cannot) | `a_domains[]` (`tool`, `predicted_substrate`, `confidence`, `alternative_substrates`) and the new `predictor_calls` | antiSMASH's consensus calls all 14 A domains of the four groups that pass G1. The harvested antiSMASH confidence is a constant 1.0 for any non-`X` call (`step2_structure_predictor.py:576-578`), and MASPR's is `null`; the gate does not read either as a probability |
| **G6** class conflict (D10) | Does a vote contradict the core? | A CoreFinder product class whose family is not among the locus's core families is a conflict. For an `A_ASSEMBLE` candidate: `REVIEW` (`class_vote_conflict`). For any other route: a flag in `route_reasons`, no change of route. BGC-MAC is not read | `ToolEvidence.raw_class` of the CoreFinder prediction, when the run produced one | No `A_ASSEMBLE` candidate has a conflict. Six routed loci carry a contradicting vote, a flag only (GCF BGC_025 and 050, NRPS-like against `Terpene`; BGC_028, ICS and NRPS-like against `Terpene`; BGC_038, HR-PKS against `Terpene`; BGC_045, T3PKS against `Terpene`; BGC_017, the bacterial-type `betalactone` cores against `Polyketide`); nine `SKIP` loci have a vote and no core |

### 5.2 Gate order and what runs when

1. The evidence harvest (section 4.2) reads the files; a missing or unreadable file is a `step2_warnings` entry and a `REVIEW` reason (`evidence_missing:<file>`).
2. Classes are resolved per protein (section 4.3).
3. For each NRPS group: G1, G3, G4 and G6 are evaluated from files. antiSMASH's consensus and Stachelhaus-NN run for every NRPS core (cheap, in process). MASPR, when asked, runs only for a group that passed G1, G3, G4 and G6, since no MASPR answer can make the others `A_ASSEMBLE`.
4. G5 reads the calls; G2 is recorded.
5. The route follows section 5.3; RAIChU runs only for `A_ASSEMBLE` cores (section 3.2).

### 5.3 From failures to a route (D6)

| Outcome | Route | Reason codes |
| :-- | :-- | :-- |
| G1, G3, G4, G5 and G6 pass | `A_ASSEMBLE` | `integrity_not_assessed`, `iterative_risk_unknown` (when G3 had no match), `tailoring_not_modelled` |
| G3 matches | `B_HOMOLOGY` | `iterative_nrps_signature:<accession, id or label>`; any other failing code is recorded too (decided, item 6: G3 decides, because an iterative NRPS has no collinear module order to count; GCF BGC_052 fails G1 by `module_count_sources_disagree` and is `B_HOMOLOGY`) |
| Any other gate fails | `REVIEW` | `module_count_below_min`, `module_count_sources_disagree`, `no_module_evidence`, `contig_edge`, `no_antismash_region`, `a_domain_uncalled`, `class_vote_conflict` |
| Other reasons a core is `REVIEW` | `REVIEW` | `unclassified_label`, `tools_disagree`, `evidence_missing` |

The reason-code names were working names; T228 fixed them (data dictionary §7.P, `structure_routing.py`). Some carry a detail after a colon (`iterative_nrps_signature:funbgcs:FBGC00374`, `unclassified_label:<tool>:<label>`).

## 6. Roll-up (D5)

1. Scaffold-forming cores are the cores of section 4.3 that are not tailoring or otherwise non-scaffold. A locus with none takes the route of its non-scaffold class (section 4.6), and a locus with no core at all is `SKIP`.
2. The locus takes the first route of `REVIEW`, `B_CLASS`, `B_HOMOLOGY`, `A_PARTIAL`, `A_ASSEMBLE` that any scaffold-forming core has. Read as "the worst route wins": an `A_PARTIAL` core never raises a `B_*` or `REVIEW` locus, and it lowers an otherwise `A_ASSEMBLE` locus to `A_PARTIAL`.
3. The record exports every core's route and `mixed_locus` (true when the scaffold-forming cores' routes differ). The `A_PARTIAL` contribution of a fused PKS-NRPS is a field of that one core (`contributions`), not a second core, so a locus with only that protein is not mixed.
4. Non-scaffold cores (section 4.6) are listed with their class and never enter the precedence while a scaffold-forming core exists.

Cases from the 116 BGCs (all of them in the impact appendix):

| Locus | Cores | Locus route |
| :-- | :-- | :-- |
| demo BGC_007 | two NRPS proteins (`A_ASSEMBLE`) and a terpene synthase (`B_CLASS`) | `B_CLASS`, mixed; no engine runs (item 5). The MIBiG top hit is sesterfisherol (terpene, 100 %), and the locus held a stored 3-residue SMILES |
| `Rickiella_edulis` BGC_006 | NR-PKS (`B_HOMOLOGY`), terpene synthase (`B_CLASS`) | `B_CLASS`, mixed |
| `Rickiella_edulis` BGC_014 | HR-PKS (`B_HOMOLOGY`), a `RiPP PP` protein (`A_PARTIAL`) | `B_HOMOLOGY`, mixed |
| `GCF_000585535.1` BGC_014 | NR-PKS, terpene synthase, DMATS (tailoring, excluded), f-BGM `PT` (excluded) | `B_CLASS`, mixed |
| demo BGC_009 | HR-PKS (`B_HOMOLOGY`), terpene synthase (`B_CLASS`), FunBGCeX `PT (UbiA)` (excluded) | `B_CLASS`, mixed |
| `GCF_000585535.1` BGC_028 | isocyanide synthase (`B_CLASS`), NRPS-like (`A_PARTIAL`) | `B_CLASS`, mixed |
| demo BGC_005 | FunBGCeX `PT (UbiA)` only | `REVIEW` (a lone tailoring prenyltransferase, item 21) |
| `GCF_000585535.1` BGC_049 | antiSMASH `terpene-precursor` and FunBGCeX `PPPS` only | `SKIP` (item 20) |

A consequence worth knowing: because `B_CLASS` outranks `B_HOMOLOGY`, a PKS-plus-terpene-synthase locus (the meroterpenoid pattern) reads "Class only" although its PKS has a homology route. The analog hit is attached to both `B_*` routes, so the closest reference is not lost.

## 7. Data contract

### 7.1 Where each part lives

| Concern | Module | Card |
| :-- | :-- | :-- |
| Models (Pydantic v2, source of truth) | `src/funsuite_bgc_np/consolidation/models.py` (additive, optional fields) | T227, T228, T229 |
| Evidence harvest (pure readers, no engine) | `src/funsuite_bgc_np/routing_evidence.py` (new) | T227 |
| Mapping data | `src/funsuite_bgc_np/routing_mapping.py` (new), from the approved file | T228 |
| Classes, gates, roll-up (pure functions) | `src/funsuite_bgc_np/structure_routing.py` (new) | T228 |
| Wiring | `step2_structure_predictor.py` (`predict_bgc`, `process_sample`, `predict_sample_with_maspr`); `TractabilityGate` becomes a thin wrapper over the route | T228 (shadow), T233 (switch) |
| Parameters | `defaults.TOOL_DEFAULTS["structure_routing"] = {"min_at_modules": 2, "assembly_cap": 8}`, constants with no CLI option (item 8); the web job's `metadata.parameters` copies it (`job_parameters`, decision 21, T126; `docs/data_dictionary.md` §1.C) | T228, T235 |
| TypeScript | `web/src/types/bgc.ts` | with each model change |
| Dictionary | `docs/data_dictionary.md` §7 (new §7.H onward) | with each model change |
| Triple-sync test | `web/src/tests/dataIngestion.test.mjs` (`pydanticFields`) extended for each new entity | with each model change |

Standing rules that apply: coordinates are 1-based inclusive and a strand is `1`, `-1` or `0` for "not recorded" (never defaulted to forward, T176, T183); a value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` or `null`; the routing's own fields carry `funsuite-heuristic:structure-routing`.

### 7.2 Planned fields (names are fixed by the cards; the dictionary is authoritative once a card merges)

**`CoreEvidence`, one per core protein (T227).** `locus_tag`, `start`, `end`, `strand` (from the consolidated gene), `source_labels` (list of `{tool, label, original_id}`; the antiSMASH label is the rule that nominated the protein), `domain_architecture` (ordered; antiSMASH `aSDomain` names with scaffold coordinates, shifted by the region origin as in `antismash_region_origin`, T150; FunBGCeX order with `start` and `end` null), `modules` (antiSMASH `aSModule`: `type`, `complete`, `starter`, `final`, `iterative`, `domains`), `module_counts` (`antismash`, `funbgcex`, `agree`), `ks_subtype`, `has_sat`, `has_pt`, `release_domain`, `integrity` (`flag` `passed`, `failed` or `not_assessed`; `checks`), `contig_edge` and `region_file`.

**`ADomainFeature.predictor_calls` (T227, D17).** A list of `{tool, method, substrate, confidence, rank}` for every predictor that called the domain; the existing `tool` stays the single producer of the headline call (docs §0 and §7.A: never a co-credit).

**Route block on `TierAStructurePrediction` (T228).** `structure_route`, `route_reasons` (list of `{code, gate, core, message}`), `mixed_locus`, `cores` (each: `canonical_class`, `structure_route`, `route_reasons`, `contributions`, `iterative_risk` `unknown` or `signature`), `tailoring_modelled` (always `false`), `route_method`. The card's `structure_source` (`assembled`, `homology_transfer`, `tool_hint`, `none`) was **not** carried in the shadow phase (the old gate still produced SMILES the route would not, so it could not have been true) and **is carried since T233** with the two values D4 and D15 leave, `assembled` (RAIChU assembled the SMILES the record holds, only an `A_ASSEMBLE` locus) and `none`; `null` in a report written before T233.

**`AnalogHit` and `HintSmiles` (T229, implemented).** `analog_hit`: a list, at most one entry per source, of `{source` (`mibig_knownclusterblast` or `funbgcex_similar_bgc`), `accession`, `name`, `cluster_type` (the MIBiG class; `null` for FunBGCs), `similarity`, `similarity_basis` (`knownclusterblast_cluster_similarity` or `funbgcex_similarity_score`, `null` without a number), `scope` (`cluster`: neither source is per core), `structure` (always `null`), `method` (the source record's label)`}`; the sources are told apart by the accession (`is_funbgcs_accession`), because a report written before T134 keeps a FunBGCs entry in `mibig_top_hit`. `hint_smiles`: a list, one entry per candidate cluster antiSMASH predicted for the BGC's region, of `{smiles, polymer, region` (`region004`), `candidate_cluster` (the JSON's `sc_number`), `ordering`, `docking_used`, `source` (`antismash.modules.nrps_pks.region_predictions`), `collinearity_assumed` (`true`), `structure_completeness` (T113's flag, counted by PIKAChU), `withheld`, `method` (`upstream:antiSMASH@<version>`, the repository's spelling of the tool name)`}`; an empty antiSMASH prediction is no hint. Neither fills `predicted_structure_smiles`. The card's "`metadata.withheld` entries" became the hint's own `withheld` map (`{consumer: reason}` for BGC-MAP, NP-Classifier, ClassyFire, the PIKAChU mass, ADMET-AI and Deep-PK): the record's `metadata.withheld.bgc_map` already says something else about its predicted SMILES (it would collide) and `bgc_map_withheld` counts it.

**`Step2StructureReport` (T228, T233).** `route_counts` (route to count) and `routing` (the sha256 of the mapping and of the iterative-NRPS list, the two parameters). `tier_a_eligible_count` and `tier_a_bypassed_count` stay, counting the alias.

**`structure_alternatives` and `alternatives_search` (T234, implemented).** On `TierAStructurePrediction`. `structure_alternatives`: a list, ranked from 2 (the headline `predicted_structure_smiles` is rank 1 and is not repeated), of `{rank, choices (one per disagreeing domain: domain_id, locus_tag, option, substrate, raichu_substrate, predictors), smiles, cyclic_smiles, structure_completeness (T113), method (upstream:raichu@<version>), error, withheld (per consumer)}`. `alternatives_search`: `{cap, domains (each domain_id, locus_tag and its options), combinations, combinatorial_cap_exceeded, attempted, not_tried, duplicates_dropped, method (funsuite-heuristic:assembly-alternatives)}`, `null` where there is no assembly to vary. The card's `structure_alternatives` was kept as a flat list and the flag and the counts live in the second object, so that `[]` (the predictors agree, or above the cap) and `null` (nothing was examined) stay different. The report gains two counters in `metadata` (`raichu_alternatives_attempted`, `raichu_alternatives_cap_exceeded`). Choices made where the design left them open are in guide 4.11: the options are the predictors' calls, then the headline tool's recorded top-k only while the combinations fit the cap (T238, D19; `DisagreeingDomain.top_k_skipped` names what was refused), merged where RAIChU is told the same thing; the cap counts the headline; the order is fewest domains changed first; a duplicate SMILES is not listed twice.

**The first drawable call (T238, decision D19, implemented).** No new typed field on the record. Where the top call of an A domain is a substrate RAIChU cannot draw (`RaichuRunner.map_substrate` gives `None`) and another call of `predictor_calls` is one it can, the headline module takes the first such call: the module of `raichu_details.modules` has `substrate_source` `step2-first-drawable-call`, the call it used (`predicted_substrate`, `substrate_tool`, `substrate_method`, `selection_rank`), `top_call` (the call set aside), `selection_method` `funsuite-heuristic:first-drawable-call` and `selection_reason`; the record's `metadata.first_drawable_calls` lists each such domain and the report's `metadata.raichu_first_drawable_calls` counts them. `a_domains` keeps the predictors' calls, `predicted_monomer_sequence` follows what RAIChU drew, and the top-call combination is a ranked alternative.

### 7.3 The alias `tractability_tier`

Derived, never set on its own (T233): `"Tier A"` when `structure_route` is `A_ASSEMBLE` or `A_PARTIAL`, else `"Bypassed"`. The meaning widens: Tier A used to mean "the engines ran and a structure was tried"; `A_PARTIAL` has no structure. `status` is display text only (Python compares it only with its own constants, `step2_structure_predictor.py:2038`, `:3390`, `:4014`; the web reads `tractability_tier`), so T233 sets one string per route and an old report keeps the three old strings. The alias is kept until the **next minor version** (decided, item 9; the repository is at version 0.1.0 with no tag, so a card removes it together with the next minor version bump). Old reports have no `structure_route`: the web and the exports fall back to the alias for them (section 7.5).

### 7.4 Triple sync

`models.py`, `web/src/types/bgc.ts` and `docs/data_dictionary.md` change together in every card that adds a field, and `dataIngestion.test.mjs` compares the field names for the new entities (today it compares only some, `pydanticFields` there). Each of T227, T228 and T229 extends that test for its entities.

### 7.5 Older reports

Every new field is optional with a default of `null` or `[]`. A report written before T227 has no `cores`; one written before T233 has `tractability_tier` and no `structure_route`. Both load unchanged, and the web shows the old words for them until it is rerun (`funsuite structure`). A consumer never infers a route from a missing one.

### 7.6 Exports

`structures/step2_predictions.json` carries the block above. T230 (implemented) adds the trailing columns `structure_route` and `structure_source` to `chemical_classification.tsv` and `bioactivity_predictions.tsv`, and the fields `structure_route`, `structure_source` and `structure_route_reason` (the first of `route_reasons`, unchanged) to the Step 3 and Step 4 records; where the route holds no structure it also writes `route <name>: no structure is predicted for this route` into `metadata.withheld` (the T113 pattern, for NP-Classifier and ClassyFire in Step 3 and the PIKAChU mass, ADMET-AI and Deep-PK in Step 4). T235 (not yet) adds `structures/structure_routes.tsv` (one row per core and one per locus); the card T230 lists only the two TSV columns, and the sentence of this section that gave `structure_routes.tsv` to T230 was wrong (section 8 and the cards give it to T235). The consolidated TSV, GFF3 and GBK carry no Step 2 field today and keep none (the routing is not a Step 1 fact).

## 8. Phases and cards

D1 fixes three phases, each its own cards, each merged on its own. Because a card lists at most about ten files, three of the user's cards are split (T228, T230 and T231 each into two); the splits are marked. The T228 split was confirmed on 2026-10-08 (item 10): T228 is the shadow phase (the route computed and recorded beside the old gate), T233 the engine flip. Ids T226 to T239 are used; the next free id is T240.

| Card | Phase | What it does | Decisions | Depends on | Effort |
| :-- | :-- | :-- | :-- | :-- | :-- |
| [T226](remediation/tasks/T226-the-user-approves-the-label-mapping-and-the-iterative-nrps-list.md) | gate | **Done 2026-10-08:** the user approved the label mapping and the G3 lists and answered the open questions of section 11 (the 29 answers, D18). No code | D8, D9, D18 | the mapping branch | S |
| [T227](remediation/tasks/T227-step2-per-core-evidence-harvest-and-data-model.md) | 1a | Per-core evidence from the files on disk and the per-core data model (models, TypeScript, dictionary, ingestion test) | D1, D2, D7, D16, D17 | T226 | M |
| [T228](remediation/tasks/T228-step2-classes-gates-and-roll-up-recorded-beside-the-old-gate.md) | 1b | Canonical classes, G1 to G6, roll-up, `structure_route`, `route_reasons`, `mixed_locus`, recorded **beside** the old gate (shadow: no engine changes) | D5, D6, D7, D8, D9, D10, D16, D17 | T227 | L |
| [T229](remediation/tasks/T229-step2-analog-hit-and-hint-smiles-records.md) | 1c | The analog-hit object and `hint_smiles` | D4, D15 | T228 | S |
| [T233](remediation/tasks/T233-step2-the-route-drives-the-engines.md) | 1d (split from T228) | The route replaces the gate: engines run per route, `tractability_tier` becomes the derived alias, T204's rule retires, A/B on the 116 BGCs | D3, D11, D12, D14 | T229 | L |
| [T234](remediation/tasks/T234-step2-assembly-alternatives-up-to-the-cap-of-8.md) | 1e | Alternative assemblies where predictors disagree, up to 8 | D17 | T233 | M |
| [T237](remediation/tasks/T237-step2-a-domain-calls-for-the-nrps-module-of-a-fused-pks-nrps.md) | 1f (found after 1d) | The A-domain calls of the NRPS module of a fused PKS-NRPS (the `A_PARTIAL` contribution T233 recorded and did not act on) | D12, §2.1 | T234 | S |
| [T238](remediation/tasks/T238-step2-top-k-within-the-cap-and-the-first-drawable-call-as-headline.md) | 1g (the user's answers on T234) | The recorded top-k only while the combinations fit the cap, and the headline uses the first call RAIChU can draw where the top call is one it cannot | D17, D19 | T234, T237 | M |
| [T230](remediation/tasks/T230-steps-3-and-4-carry-the-structure-route.md) | 2a | Steps 3 and 4 carry the route and say why a compound-level value is absent; the TSV exports | D1, D14 | T233 | M |
| [T235](remediation/tasks/T235-cli-snakemake-and-web-runner-carry-the-structure-route.md) | 2b (split from T230) | CLI summary, Snakemake outputs, web runner and job parameters | D1 | T230 | M |
| [T231](remediation/tasks/T231-web-the-interface-says-the-route-in-plain-words.md) | 3a | The interface's vocabulary: plain words, the five `=== 'Tier A'` comparisons, the funnel, the Help entry | D3 | T235 | M |
| [T236](remediation/tasks/T236-web-the-step-2-tab-shows-the-cores-their-routes-and-reasons.md) | 3b (split from T231) | The Step 2 tab: per-core table, route reasons, analog hit, `hint_smiles` | D1, D4, D15 | T231, T229 | M |
| [T239](remediation/tasks/T239-web-the-bgc-page-says-when-a-module-took-the-first-drawable-call.md) | 3c (found in T238) | The BGC page says, beside the ribbon module and the domain table row, when a module of the structure took the first drawable call and not the tool's top call | D19 | T238 | S |
| [T232](remediation/tasks/T232-paras-parasect-local-a-domain-predictor-wrapper.md) | later | The PARAS/PARASECT wrapper, only after the user's go | D13 | T233 | L |

Merge order: T226 (done), T227, T228, T229, T233, T234, T237, T238, T230, T235, T231, T236; T232 whenever the user decides. Each card is stacked on the branch of the card it depends on and starts only after that card is merged or its branch is the base.

What each merge leaves behind (nothing half-wired):

| After | What a user can do or see | What has not changed |
| :-- | :-- | :-- |
| T227 | `step2_predictions.json` carries `cores` (evidence) and `predictor_calls`; `step2_warnings` lists unreadable evidence files | Routing, engines, the record's tier, Steps 3 and 4, the web (it ignores fields it does not know) |
| T228 (done) | The record also carries `structure_route`, `route_reasons`, `mixed_locus` and per-core routes; the report has `route_counts` and `routing`. A reviewer can read the 116 routes in the JSON | The old gate still decides the engines and `tractability_tier`; the new fields are marked as recorded, not yet acted on |
| T229 (done) | `analog_hit` (names only, 23 of the 116 BGCs) and `hint_smiles` (33 of the 116, collinearity assumed, never scored) in the record, on every route that has one | Same: no engine, scorer, SMILES or tier changes; the web does not read them |
| T233 (done) | Engines follow the route; `tractability_tier` is the derived alias; RiPP and NRPS-like lose their SMILES; `structure_source`; T204's raw-class rule is retired as a gate (its record keys are derived from the route evidence) and its web-test pins are replaced; the Step 2 tab's words are kept true for the new records | Steps 3 and 4 read the SMILES as before, so they already do the right thing for a record without one (checked on the real output); the pages still read the alias |
| T234 (done) | Where the A-domain predictors of an `A_ASSEMBLE` locus disagree, the other combinations are assembled with the same RAIChU, at most 8 assemblies per BGC (the headline's included), and recorded as `structure_alternatives` and `alternatives_search` (guide 4.11); above 8, none is, with `combinatorial_cap_exceeded` | The headline structure, every other key, the TSV and the SVGs; no scorer or service receives an alternative; the web does not read the new fields |
| T237 | The A domain of the NRPS module of a fused PKS-NRPS has its substrate called (every predictor's call kept) and recorded, `low_confidence`, in a `B_HOMOLOGY` locus; MASPR is asked about it when asked for | The route, the locus route, `structure_source`, every other record, the TSV rows of every other BGC, Steps 3 and 4 (no SMILES) |
| T238 | The options of a disagreeing A domain are the predictors' own calls, the recorded top-k is added only while the combinations fit the cap (`top_k_skipped`), and the headline of an `A_ASSEMBLE` record uses, for an A domain whose top call RAIChU cannot draw, the first call it can (`metadata.first_drawable_calls`, `substrate_source` `step2-first-drawable-call`): demo BGC_008's headline is a whole cyclic tetrapeptide and the `4clBza` fragment is its rank 2 alternative | Every other record of the 116 BGCs, the TSV rows, the SVGs of every other BGC, `a_domains` (the predictors' calls), Steps 3 and 4 code (BGC_008 now reaches them as a whole structure) |
| T230 (done) | The Step 3 and Step 4 records carry `structure_route`, `structure_source` and `structure_route_reason`, their TSVs the two trailing columns, and a record with no SMILES on a route that holds none says so in `metadata.withheld`; the report counts the routes (`route_counts`) and the route-withheld records (`route_withheld`) apart from the partial structures | What is scored (the SMILES rule alone), every earlier key and column (except `metadata.<service>_error` `no predicted SMILES`, which moves into `metadata.withheld` for those records), the CLI summary, the Snakemake outputs, the web runner and the pages |
| T235 | The CLI summary, `structure_routes.tsv`, the Snakemake outputs and the web job's summary and parameters carry the route | The web pages still read the alias |
| T231, T236 | The pages say the route in plain words and show the per-core table | |

## 9. Errata of the reference card

Each row is a place where the reference card is wrong, stale or contradicts the evidence. "Line" is the line of the card file in `remediation/references/`. The sources are `file:line` of this repository at 08f2f0b, or a DOI or PMID.

### 9.1 Against the repository (the repository-facts report R1, section 8)

| # | The card says | The evidence | Source | Resolution here |
| :-- | :-- | :-- | :-- | :-- |
| E1 | Line 7: structure prediction "is Step 3 in current orchestration"; line 173: "Step 3 writes" the route | The repository has four steps; structure prediction is Step 2 (`funsuite structure`, alias `step2`; `workflow/rules/step_02_structure_prediction.smk`; `reporting.py:45`; `server/job_manager.py:39`). Step 3 is chemical classification. There is no "five-step layout" | those files | Everything is named by function, and "Step 2" is this repository's |
| E2 | Lines 47 and 182: "the catalog is immutable"; hash it before and after | CLI and Snakemake do not rewrite it, but a web job does, with Steps 2 to 4 embedded. `integrate_corefinder_results` can rewrite `consensus_class` | `server/pipeline_runner.py:509-538` (`enrich_consolidated_json`), called at `:1840`; `consolidation/etl.py:1544-1548` | Section 2.1: routing never changes `bgc_type`, boundaries or `consensus_class`; the test compares those fields |
| E3 | Sections 4 and 5: A-domain predictions and integrity come before routing; routing decides who runs RAIChU | The gate runs first and decides who gets MASPR and RAIChU | `step2_structure_predictor.py:3356-3388`, `:2037-2038`, `:4013-4014` | Section 3.2, note 1: the harvest comes first, then the route, then the engines |
| E4 | Lines 47, 61, 64, 82, 122: CoreFinder and BGC-MAC product classes are "Step 2 votes" | CoreFinder is Step 1. BGC-MAC runs in Step 3, after Step 2, in the CLI (`structure` then `classify`), in Snakemake (the step 3 rule's input is the Step 2 JSON) and in the web runner. CoreFinder's class can already replace `consensus_class` `Other`, which made 5 GCF BGCs Tier A with no architecture | `step3_chemical_classifier.py:11`; `workflow/rules/step_03*.smk:8`; `consolidation/etl.py:1544` | D10: CoreFinder is a vote, BGC-MAC is not read, the 5 BGCs become `SKIP` |
| E5 | Lines 19 and 20: "PKS-NRPS hybrid called by antiSMASH", a "`T1PKS+NRPS` label" | antiSMASH writes a product list (`['NRPS','T1PKS']`, the order varies), never "PKS-NRPS" and never `+`. "PKS-NRPS" is FunBGCeX's label and the consolidated class `Hybrid PKS-NRPS` | `consolidation/parsers/antismash.py:189` | The hybrid is read from FunBGCeX's per-protein class and antiSMASH's two rule nominations on one protein |
| E6 | Line 64: `T1PKS` "refined by architecture" into `PKS_HR`, `PKS_PR`, `PKS_NR` | antiSMASH has no HR, NR or PR rule; FunBGCeX derives them from domain order (HR = DH present, NR = PT and no KR, PR = TH). antiSMASH's own iterative signal is the KS subtype or `aSModule iterative` (`is_iterative`), which agrees with FunBGCeX HR-/NR-PKS on 14 of the 15 BGCs T204 bypasses (the exception, GCF BGC_038, has no KS in antiSMASH) | FunBGCeX `CoreAnnotation.py`; antiSMASH 8.0.4 `detection/nrps_pks_domains/module_identification.py:301-303` | Both signals are recorded (T227); neither alone changes a route, because every PKS is `B_HOMOLOGY` |
| E7 | Line 79: enumerate the rules with `--help-showall` or the region JSON; fail the build on a rule missing from the table | `--help-showall` lists no rule names. The region JSON lists only rules that fired. The rules are in `hmm_detection/cluster_rules/*.txt`: 103, of which 97 are active by default. The card's table names 12 (85 of the 97 active rules uncovered); 4 unlisted rules fired on this host's data (`terpene-precursor` 5 BGCs, `betalactone` 4, `NRP-metallophore` 2, `isocyanide-nrp` 1) | antiSMASH 8.0.4 rule files; `mining.py:530-585` | D8 and section 4.4: classify every rule, test that every rule is classified |
| E8 | Lines 74, 81, 105: labels not in the table become `OTHER` and `REVIEW`; the FunBGCeX schema and f-BGM families are "unverified" | FunBGCeX labels with no row: `PT (UbiA)` (7 BGCs), `PPPS` (4), `PKS-like` (2), `PEPM` (1); f-BGM `PT` (1). FunBGCeX's vocabulary is 32 labels and f-BGM has 7 families, both read from upstream. `--no_core` hits cannot occur in the default flow (mode `all`; upstream refuses `--no_core` outside `-m target`/`pfam`) | `parsers/funbgcex.py:105`; `f-bgm.py:25`; upstream `main.py:57` | D8: all 32 and all 7 are in the mapping file |
| E9 | Line 101 sends `INDOLE_DMATS` to the NRPS core's scaffold or `B_CLASS`; line 153 excludes DMATS as a tailoring core | A DMATS-only locus has no defined route | the card | Section 4.6; D5 excludes tailoring cores |
| E10 | Lines 155 and 156: "any `B_*`" and "any `REVIEW`" both apply to one locus; "the worst `B_*`" is unordered | The two readings differ for 5 of the 116 BGCs | the impact appendix | D5 fixes the order: `REVIEW` > `B_CLASS` > `B_HOMOLOGY` > `A_PARTIAL` > `A_ASSEMBLE` |
| E11 | Line 121 (G5): "at least one predictor output with a confidence value" | MASPR returns a ranking and `confidence: null`; antiSMASH's harvested confidence is a constant 1.0 for any non-`X` call; as worded G5 cannot pass with MASPR | `step2_structure_predictor.py:576-578`; `docs/data_dictionary.md` §7.A | D17: any predictor's call counts; confidence as given |
| E12 | Lines 62, 92, 119, 136, 137: G3 and the analog transfer read a "curated iterative family" and "the reference's product" from A03 | There is no curated table. The reference search returns one top hit per BGC (a compound name and a cluster similarity; hit kept above 45 % identity and 40 % query coverage, not the card's placeholders 60 and 80), no per-core hit and no SMILES. FunBGCs entries are an id, a name and proteins. `funsuite setup` downloads no MIBiG JSON | `mibig_blast.py`; `models.py:369` (`FunbgcsSimilarBgc`), `ConsolidatedBGC.mibig_top_hit`; `docs/data_dictionary.md` §5 | D4 (hit only, no structure) and D9 (the list is curated and approved) |
| E13 | Line 120 (G4): "use the catalog or antiSMASH edge flag" | The catalog has no flag and the parser does not read `contig_edge` (`git grep contig_edge src` finds nothing); 55 of 116 BGCs have no antiSMASH region | the `region` qualifier of the region GenBank | Section 5.1, G4; decided (item 4) |
| E14 | Lines 94, 140, 141: ingest antiSMASH's core structure as `hint_smiles` | The data exist (`region_predictions`) and nothing reads them (`git grep region_predictions src` finds nothing). 25 of the 37 BGCs that have one hold only a wildcard fragment such as `C([*])C(-O)`, which T113 and decision 19 forbid to score | antiSMASH JSON `modules["antismash.modules.nrps_pks"]`; `structure_completeness.py` | D15 |
| E15 | Line 142: BGC-MAP as the Tier B fallback ranker | The wrapper can score several candidate SMILES against one region (`match_products`), but Step 2 queues only RAIChU's SMILES; no candidate set is shipped or downloaded; `bgc_map_match_score` is the probability of one SMILES, not a ranking field | `step2_structure_predictor.py:3721` (`_queue_bgc_map`); `bgc_mac_map.py:1572` (`match_products`) | Deferred with the analog structures (D4) |
| E16 | Lines 146 and 147: "Steps 4-5 compound-level tools (NPClassifier, ClassyFire, ADMET, Chemprop)", a "fungal-adapted bioactivity model", FunBGCeX `sre`/`human` signals | NP-Classifier and ClassyFire are Step 3; ADMET-AI (Chemprop-based) and Deep-PK are Step 4; there is no Step 5, no separate Chemprop and no such model (Step 4's bioactivity scores and targets are `null`). FunBGCeX runs in mode `all`, not `sre`/`human` | `docs/step_04_bioactivity_and_properties.md` §1 | Section 3.2 uses the repository's names |
| E17 | Lines 10, 109, 171: `default` and `additional` profiles | No such profile exists. Opt-in is per tool (CHAMOIS, Deep-PK), and a web job takes no threshold (decision 21, T126) | `server/pipeline_runner.py` (`job_parameters`) | The two routing parameters are constants of `TOOL_DEFAULTS`, recorded in `metadata.parameters` |
| E18 | Lines 50 and 209: R7, and a test that fails if a wrapper has its own prediction logic | Step 2 holds two labelled FunSuite heuristics by design (`funsuite-heuristic:stachelhaus-nn`, `funsuite-heuristic:ripp-hunter`); `CLAUDE.md` lists legacy deviations (starfish, CASSIS, icsbgc). A literal test fails on them | `docs/step_02_structure_prediction.md` §4.2; `CLAUDE.md` | No such test; every heuristic value carries its `method` label |
| E19 | Line 51: R8, "antiSMASH runs with `--hmmdetection-strictness relaxed`" | True as antiSMASH's default; the repository passes no strictness flag | `mining.py:530-585`; antiSMASH `--help-showall` | The design states it as a default, not a pin; `NRPS-like` and `PKS-like` calls are weak and route to `A_PARTIAL` or `REVIEW` anyway |
| E20 | Line 217: MASPR "and similar services" are reached "through remote APIs" | MASPR has been a local batch driver since T190 (no server, no port); NP-Classifier since T191; BGC-MAC/MAP, CHAMOIS and CoreFinder are local. Only ClassyFire (Step 3) and opt-in Deep-PK use the network | `maspr.py`; `docs/step_02_structure_prediction.md` §4.3 | Dropped |
| E21 | Line 23: Tier A "is a narrow set"; `A_PARTIAL` reports "no assembled SMILES" | Today Tier A also takes T3PKS, T2PKS, transAT-PKS, PKS-like, PR-PKS, PKS-NRPS and any PKS or NRPS class that a CoreFinder vote set; 13 NRPS-like loci have a one-residue SMILES today | the impact appendix | A behaviour change, decided in D11 and D12 |
| E22 | Lines 27 to 31: the pack uses "T1-T5 evidence tiers" | These do not exist here. `T<n>` are remediation card ids and `T1PKS`, `T2PKS` and `T3PKS` are antiSMASH rules. The collision is wider than the card says (section 1.4) | `docs/remediation/` | D3 |
| E23 | Line 5 and section 11(7): card template and numbering | Cards are `docs/remediation/tasks/T<id>-slug.md` with a `**Status:**` line, a phase, effort and `depends on` line, and Why / Task card / Files / Verify sections | `docs/remediation/tasks/T204-*.md` | T226 to T236 |
| E24 | Section 4 (Tier B) and line 23: Tier B "never produces a predicted SMILES", yet `homology_transfer` exports "the reference's product" as `smiles` (lines 137, 173) | The card contradicts itself | the card | D4: no analog SMILES |

### 9.2 Against the literature (the literature report R2)

| # | The card says | The evidence | Source | Resolution here |
| :-- | :-- | :-- | :-- | :-- |
| E25 | Line 109: DeepSeMS is "trained on marine metagenomes, no fungal validation" | Trained on MIBiG 3.1: 3,029 BGC-SMILES pairs, augmented to 55,903. Marine MAGs (Malaspina) are the evaluation on cryptic BGCs. "No fungal validation" is right. Input is an antiSMASH GenBank or a DeepBGC FASTA; Apache-2.0 code; local through Docker or conda; the web service's terms are non-commercial | Xu et al., *Nat Comput Sci* 2026, DOI 10.1038/s43588-026-00983-1; preprint DOI 10.1101/2025.03.02.641084 | Not adopted (D13) |
| E26 | Line 128: RAIChU's "100 % drawing correctness on 5,000 random PKS/NRPS systems **and on MIBiG**" | The 100 % is for the 5,000 random clusters. On MIBiG the result is an error-free run plus 38 curated clusters whose products were "often at least one computed product very similar or identical". RAIChU is a visualisation tool with no fungal or iterative validation. The card's conclusion (a structure is bounded by the A-domain predictors, not by RAIChU) stands | Terlouw et al., *J Cheminform* 2024;16:106, DOI 10.1186/s13321-024-00898-x (PMID 39227914) | The design quotes no RAIChU accuracy; section 3.2 limits RAIChU to a collinear NRPS |
| E27 | Line 127: MASPR "top-5 out-of-distribution accuracy of 63.1 %" | The figure is not printed. Fig. 4b shows 0.63 for MASPR against 0.48 for AdenPredictor; the benchmark trains on bacterial and tests on fungal A domains; the gain over Hamming-distance buckets is up to 7 %. MASPR declares no licence | bioRxiv DOI 10.1101/2025.01.13.632878 (PMC11761653) | No accuracy figure is quoted; MASPR's output stays a ranking, `confidence: null` |
| E28 | Line 126: the PARAS/PARASECT numbers | **Correct**: 252 fungal against 2,900 bacterial A domains, then 494 fungal added from MIBiG 4.0 and the literature (3,653 A domains, 278 substrates); fungal accuracy about 74 % (substrate-stratified) and 48 % (taxonomy-stratified); on an independent 130-domain fungal benchmark PARAS about 70 % and PARASECT about 66 %. Local run: AGPL-3.0 code, CC BY 4.0 models on Zenodo 18682178, `pip install paras` with hmmer, hmmer2 and muscle; the models download at run time unless `--model_dir` is filled; pickled with scikit-learn 1.8.0 while the README says Python 3.9 | Terlouw et al., *JACS Au* 2026, DOI 10.1021/jacsau.5c01636 (PMID 42063831, PMC13126170) | Used by T232 |
| E29 | Line 107: "the lovastatin diketide synthase performs a single round" as a "non-iterative" fungal PKS | LovF is an HR-PKS diketide synthase of the iterative type that makes one chain extension; it is not a non-iterative PKS. Fungal type I PKS are iterative in the large majority; non-iterative ones are rare and arrived by horizontal transfer | Kroken et al., *PNAS* 2003;100:15670-15675 (as cited by the R2 check) | The conservative default (every fungal PKS is `B_HOMOLOGY`) stands; the wording is corrected |
| E30 | Line 109: PRISM 4 has "bacterial-dominant validation" | PRISM 4's validation used 1,281 prokaryotic BGCs, and it "cannot identify BGC families thought to be specific to eukaryotes". It is a web application only, which conflicts with the no-network rule | Skinnider et al., *Nat Commun* 2020, DOI 10.1038/s41467-020-19986-1 (PMID 33247171) | Not adopted (D13) |
| E31 | Line 117 (G1): "at least 2 complete elongation modules (C-A-T)" | The NRPS initiation module is A-T with no C, so a dipeptide synthetase `A-T-C-A-T` has one C-A-T; the fungal convention counts A-T-C. N-terminal C-like domains and terminal CT domains confuse a literal C-A-T count. Most fungal NRPS are mono- or bimodular. Fungal termination is a CT domain, not a TE (a TE only for hydrolysed products such as ACV) | Bushley and Turgeon, *BMC Evol Biol* 2010;10:26 (as cited by the R2 check); "Cyclization of fungal nonribosomal peptides by a terminal condensation-like domain" (PMC3505271) | D7: at least 2 A-T modules |
| E32 | Line 18: PKS programming "cannot be read from sequence alone" | Overstated. A phylogeny of 884 PKS-NRPS hybrids predicts 18 groups of known carbon skeletons (489 BGCs). The homology route (`B_HOMOLOGY`) is right; the wording is too strong | Minami et al., *Sci Rep* 2020;10:13556 (PMC7421883) | Wording: FunSuite does not determine the programming from the architecture; a homology or phylogeny can transfer a carbon-skeleton class |
| E33 | Line 100: de novo terpene cyclisation prediction, "no tool does it" | Overstated. antiSMASH 8 returns, for every terpene region, the class, the chain length, the subclass, the initial cyclisations and product names for known subfamilies. It gives no structure | Blin et al., *Nucleic Acids Res* 2025, DOI 10.1093/nar/gkaf334 (PMID 40276974) | `B_CLASS` stays; the antiSMASH terpene output is a candidate record for a later card (it is not among D2's files) |
| E34 | Section 10: the fixture "multi-module collinear NRPS (e.g. ACV-synthetase type)" | The fixture needs AcvA's real architecture: `A-T-C-A-T-C-A-T-E-TE`, the epimerase domain in the third module, a TE release of the linear tripeptide, and a C-like N-terminal domain in module 1 | ACV synthetase, PMC7147772 (*Nocardia lactamdurans*); PMC7884236 | The fixture uses that string |
| E35 | Section 10: iterative-NRPS fixtures | GliP (gliotoxin) is a collinear dipeptide synthetase, not iterative: `A1-T1-C1-A2-T2-C2-T3` makes cyclo(Phe-Ser). It has exactly 2 A-T modules, so D7 passes it and the card's "2 complete C-A-T" would fail it. FunBGCeX writes the same order, `A-T-C-A-T-C-T`, for `AFUA_6G09660` | Balibar and Walsh, *Biochemistry* 2006, PMID 17154540 | GliP is a positive G1 fixture and must not be on the G3 list |
| E36 | Line 92: ferrichrome-type siderophore synthetases as an iterative family | Enniatin and beauvericin synthetases are iterative with direct support (ESYN1 PMID 8483420, 12209259; BEAS PMID 18804027; SimA has 11 modules and 7 N-methyltransferases). Iteration of the ferrichrome-type synthetases is a **proposal** in the literature, not an established fact | Bushley et al., *BMC Evol Biol* 2008, PMID 19055762 (module evolution of ferrichrome synthetases) | The mapping file marks each accession on the G3 list as verified or proposed; the user approved the list on 2026-10-08 (items 14 to 17: the proposed IT-05 to IT-07 are in, the pending IT-08 to IT-10 inactive, IT-11 and IT-12 out) |
| E37 | Section 10 and line 107: tenellin and "TenC" | TenS needs a trans-acting ER (its `orf3`); the name "TenC" is unverified | R2 check | The fixture names are checked in T228 before use |
| E38 | Line 102: "RiPPMiner misclassifies fungal precursors" | Unverifiable: RiPPMiner is trained on bacterial classes. Fungal RiPP families number three or four (amatoxin/phallotoxin, borosin, dikaritin, epichloecyclin) | R2 check | Dropped. RiPPMiner is not used (D11) |

### 9.3 The card's own verification list (its section 11), answered

| Item | Answer |
| :-- | :-- |
| (1) FunBGCeX output | `allBGCs.csv` has 16 columns (the class is `Core enzymes`, one label per core protein joined by `, `). The per-protein file `<genome>_analysis.csv` has 32 columns including `locus_tag`, `core` and `domain_organization`. PKS subclasses are emitted (HR-, NR-, PR-PKS, PKS-NRPS, NRPS-PKS, PKS-like, T3PKS, NRPS, NRPS-like). 26 distinct strings occur in the 116 BGCs. The repository parser reads only the class string |
| (2) RAIChU | `load_antismash_gbk` reads only `aSDomain` features and builds its own modules; fused PKS-NRPS and fungal PKS load as ordinary cis-AT modules, never iterative (`PKS_ITER` is never made); there is no fungal CT domain (a trailing C becomes a module with substrate `**Unknown**`, which is the `[*]`); an N-methylation applies only for `nMT` (all 11 `MT` domains in two samples are `cMT`); no Dieckmann cyclisation; no tailoring unless the caller declares one (FunSuite declares none); RiPP support is generic with no fungal family knowledge |
| (3) PARAS/PARASECT local? | Yes (E28); a separate card, T232 |
| (4) DeepSeMS inputs and licence | E25 |
| (5) FunBGCs in the reference search? | No. The MIBiG search is KnownClusterBlast over MIBiG 4.0 only; FunBGCs appears only through FunBGCeX's own "Similar BGC", kept separate since T134 |
| (6) f-BGM families | PKS, NRPS, TC, PT, PKS-NRPS, TS-chimeric, PPPS (7) |
| (7) Template and numbering | E23 |

## 10. Real-data impact (summary)

The full table, with one row per BGC, is [`step_02_structure_routing_impact.md`](step_02_structure_routing_impact.md). It covers the 116 BGCs on this host: the demo `NC_007199.1` (9) and `NC_007198.1` (1), `Rickiella_edulis` (39) and `GCF_000585535.1` (67), read-only from stored reports, recomputed on 2026-10-08 under the **approved** mapping and the 29 answers. There is one reading: every label is classified, so the earlier strict and lenient readings are gone and no route is provisional because of a label (the appendix's section 9 lists the implementation details the figures still rest on).

| Route | BGCs |
| :-- | --: |
| `A_ASSEMBLE` | 1 |
| `A_PARTIAL` | 20 |
| `B_HOMOLOGY` | 18 |
| `B_CLASS` | 27 |
| `REVIEW` | 10 |
| `SKIP` | 40 |
| **Total** | **116** |

The unapproved draft gave 1 / 19 / 13 / 24 / 25 / 34 (strict) and 3 / 20 / 15 / 27 / 1 / 50 (lenient).

- **Tier A today is 35 BGCs** (30 on the structure branch, 5 RiPP). The derived alias is **21** (1 `A_ASSEMBLE` and 20 `A_PARTIAL`): **14 leave Tier A** (demo 007199 007; Rick 007, 027, 030; GCF 003, 017, 019, 023, 027, 028, 041, 045, 052, 064) and **no Bypassed BGC becomes Tier A**.
- **Stored SMILES: 33** (16 whole, 17 with a wildcard atom). Under the design, **1 stays as a record that holds a SMILES** (demo BGC_008; the stored one was a fragment, flagged as T113 requires, and its wildcard atom was the module of antiSMASH's `4clBza` call, which RAIChU cannot draw, not a trailing CT module as the first version of this appendix said) and 32 go (16 whole, 16 fragments). **No stored whole SMILES survives on any route.** Since T238 (decision D19) the one record that keeps a SMILES holds a *new* whole one: the headline uses the first call RAIChU can draw, Stachelhaus-NN's `Ala`, for that module, so BGC_008's default headline is a whole cyclic tetrapeptide and the fragment is its rank 2 alternative (impact appendix, section 13). The 14 NRPS-like one-residue SMILES (12 whole, 2 fragments) go, and so do the whole structures of the two siderophore loci Rick BGC_027 and GCF BGC_019, which G3 now catches by the `NRP-metallophore` label.
- **The only genuine `A_ASSEMBLE` is demo BGC_008** (fumiquinazoline, collinear, 3 modules over 2 genes). GCF BGC_052 is a SidD orthologue caught by the FunBGCs list G3b (its MIBiG top hit does not contain its NRPS gene), and Rick BGC_027 and GCF BGC_019 are caught by the `NRP-metallophore` label. Demo BGC_007 has two `A_ASSEMBLE` NRPS cores but its locus is `B_CLASS` (a terpene synthase core), so no engine runs on it.
- **`SKIP` is 40**: 36 in `GCF_000585535.1` (23 carry a SMIPS anchor, 11 are f-BGM `Other` loci with only a CoreFinder vote, 2 have only a prenyl diphosphate synthase), 3 in `Rickiella_edulis` and 1 in the demo `NC_007198.1` (icsbgc only, item 11); 5 of them were Tier A through a CoreFinder class that replaced `Other`, the D10 case.
- **`REVIEW` is 10**: six BGCs whose only core is a tailoring prenyltransferase (`PT (UbiA)`: demo 005; Rick 013, 036, 037; GCF 005, 029) and four whose only core is the bacterial-type `betalactone` rule (GCF 015, 017, 031, 033).
- **Mixed loci: 6** (demo 007, 009; Rick 006, 014; GCF 014, 028).

## 11. The ten open questions: decided on 2026-10-08

The decisions D1 to D17 did not settle these. The user decided them on 2026-10-08 ("Approve all 29 recommendations": each answer is the proposal the impact appendix already used, except where noted). `Item` is the number in the 29-answer list of section 2.2 and card T226.

| # | Question | What the data say | Answer (decided 2026-10-08) |
| :-- | :-- | :-- | :-- |
| Q1 | A protein that two routing tools put in different classes (NRPS against NRPS-like): route? | One protein: `GCF_000585535.1` BGC_054 (f-BGM `NRPS`; FunBGCeX `NRPS-like` `A-T-R`, one module, A domain uncalled) | **The domain order decides; `REVIEW` only without one** (item 2; mapping Q22). This replaces the earlier proposal (always `REVIEW`): BGC_054 is `NRPS_LIKE`, `A_PARTIAL`, with a `tool_disagreement` flag |
| Q2 | Are the NRPS proteins of one locus one assembly line for the module count of G1? | Demo BGC_007 and BGC_008 each have two NRPS proteins; the other NRPS loci one | **Yes**, all NRPS cores of a BGC are one group (item 3); an adjacency rule only when a real locus needs it |
| Q3 | Do icsbgc's ICS anchors and SMIPS anchors count as routing sources? D10 names antiSMASH, FunBGCeX and f-BGM only | icsbgc is the only evidence of 1 BGC (demo `NC_007198.1` BGC_001: `B_CLASS` if counted, `SKIP` if not). SMIPS anchors sit on 23 of the `SKIP` loci | **No** (item 11; mapping Q21): D10 holds, icsbgc does not nominate a core and neither do SMIPS anchors. Demo `NC_007198.1` BGC_001 becomes `SKIP`. This replaces the earlier proposal (icsbgc counts) |
| Q4 | G4 for an NRPS group with no antiSMASH region | No NRPS group with 2 or more modules lacks a region; BGC_054 lacks one and is not gated | **`REVIEW`** with `no_antismash_region` (item 4; RAIChU needs the region too) |
| Q5 | In a mixed locus, does RAIChU run on an `A_ASSEMBLE` core, and is its SMILES the cluster's `predicted_structure_smiles`? | Demo BGC_007: two NRPS proteins plus a terpene synthase, MIBiG top hit sesterfisherol (terpene, 100 %), stored SMILES of 3 residues | **RAIChU runs only when the locus route is `A_ASSEMBLE`** (item 5) |
| Q6 | Does G3 read only MIBiG accessions (D9), or also FunBGCs ids, the `NRP-metallophore` rule and a minimum similarity? | 3 of the 5 multi-module NRPS groups (`Rickiella_edulis` BGC_027, GCF BGC_019 and BGC_052) have a FunBGCs siderophore hit (FBGC00372, FBGC00374) and no MIBiG accession that could match | **Yes to the FunBGCs list G3b and to the `NRP-metallophore` label; no similarity threshold, the match is on the core's own locus tag** (items 12, 13, 14; lists 15 to 17); the matcher uses `is_funbgcs_accession` (`consolidation/models.py:359`) |
| Q7 | A label that is not in the table at run time (a newer antiSMASH): fail the run, or `REVIEW`? | None today (all 103 rules are classified) | **`REVIEW` with `unclassified_label` and a `step2_warnings` entry, plus a failing unit test against the pinned antiSMASH snapshot** (item 7) |
| Q8 | What is "one release" for the alias `tractability_tier`? | Version 0.1.0, no tag | **Until the next minor version** (item 9) |
| Q9 | Are `min_at_modules = 2` and `assembly_cap = 8` constants of `TOOL_DEFAULTS` with no CLI option? | A web job takes no threshold (decision 21) | **Yes**, recorded in `metadata.parameters` (item 8) |
| Q10 | When G3 and another gate both fail, which route? | GCF BGC_052 fails G1 (the two sources disagree) and is a SidD orthologue | **`B_HOMOLOGY`, G3 decides, the other codes recorded** (item 6; mapping Q04) |

## 12. References

- Reference card: `remediation/references/STARSHIPHGT_Structure_routing_TierA_TierB_card_20261007.md` (the user, 2026-10-07).
- Terlouw et al., RAIChU, *J Cheminform* 2024;16:106, DOI 10.1186/s13321-024-00898-x.
- Terlouw et al., PARAS and PARASECT, *JACS Au* 2026, DOI 10.1021/jacsau.5c01636.
- Blin et al., antiSMASH 8.0, *Nucleic Acids Res* 2025, DOI 10.1093/nar/gkaf334.
- Adduri et al., MASPR, bioRxiv DOI 10.1101/2025.01.13.632878.
- Xu et al., DeepSeMS, *Nat Comput Sci* 2026, DOI 10.1038/s43588-026-00983-1.
- Skinnider et al., PRISM 4, *Nat Commun* 2020, DOI 10.1038/s41467-020-19986-1.
- Minami et al., fungal PKS-NRPS phylogeny, *Sci Rep* 2020;10:13556 (PMC7421883).
- Balibar and Walsh, GliP, *Biochemistry* 2006, PMID 17154540.
- Bushley et al., fungal siderophore NRPS, *BMC Evol Biol* 2008, PMID 19055762.
- The Step 2 guide: [`step_02_structure_prediction.md`](step_02_structure_prediction.md); the data dictionary: [`data_dictionary.md`](data_dictionary.md) §7.
