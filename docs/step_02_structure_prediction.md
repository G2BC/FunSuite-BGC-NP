# Step 2: Chemical Structure Prediction

> **The structure route replaced the Tractability Gate (T233).** Each core enzyme gets a route (`A_ASSEMBLE`, `A_PARTIAL`, `B_HOMOLOGY`, `B_CLASS`, `REVIEW`, `SKIP`) from files Step 1 already wrote, the **locus route decides which engines run**, and `tractability_tier` (`"Tier A"` / `"Bypassed"`) is only a derived alias of it, kept until the next minor version (0.2.0). Steps 3 and 4, the exports and the pages still follow the SMILES and the alias; carrying the route into them is the next phase (cards T230, T235, T231, T236). The design, its decisions and its impact on the 116 BGCs of the author's host are in [`step_02_structure_routing.md`](step_02_structure_routing.md) and [`step_02_structure_routing_impact.md`](step_02_structure_routing_impact.md); the label mapping and the iterative-NRPS lists the user approved on 2026-10-08 are in [`step_02_structure_routing_mapping.md`](step_02_structure_routing_mapping.md). T204's rule that bypassed an iterative PKS by the raw class of a tool is retired as a gate (§2.1).

## 1. Overview & Architecture

Step 2 of **FunSuite-BGC-NP** consumes the consolidated BGC dataset produced by Step 1 (`fungi_bgc_consolidated.json`) and initiates algorithmic chemical structure prediction for natural products.

```
Step 1 files: consolidated JSON, antiSMASH region GenBank + JSON, FunBGCeX per-protein table, f-BGM labels
        │
        ▼
Routing evidence (§4.9): per core protein, read from those files. No tool runs, nothing downloads.
        │
        ▼
Structure route (§2): class of each protein -> gates G1 to G6 -> roll-up -> the locus route
        │             tractability_tier = "Tier A" for A_ASSEMBLE / A_PARTIAL, else "Bypassed" (derived alias)
        │
        ├── A_ASSEMBLE ─ A-domain predictors (antiSMASH, Stachelhaus-NN, MASPR) -> RAIChU -> BGC-MAP on a whole SMILES
        │                -> predicted_monomer_sequence, predicted_structure_smiles, Cyclic SMILES, SVG diagrams
        │                where the predictors disagree about a substrate: the other assemblies, up to the cap of 8 (§4.11)
        ├── A_PARTIAL ── NRPS-like: A-domain calls of those cores (substrate only, low confidence)
        │                RiPP: the precursor hunter's core-peptide candidates          -> no SMILES
        ├── B_HOMOLOGY ─ no engine for the PKS; a fused PKS-NRPS core also has its NRPS module's A-domain calls (substrate only,
        │                low confidence, no SMILES); the analog hit, the hint and the reasons are recorded
        ├── B_CLASS ──── no engine; the analog hit, the hint and the reasons are recorded
        ├── REVIEW ───── no engine; the reasons and the evidence are recorded
        └── SKIP ─────── no engine (the BGC-level tools of Steps 3 and 4 still run)
        │
        ▼
[Step2StructureReport]  step2_predictions.json · stachelhaus_nn_predictions.tsv · structures/raichu/*.svg
```

---

## 2. The Structure Route (Biological Routing Logic)

The Tractability Gate this section used to describe (a consolidated class, and since T204 the raw class of every tool, decided per BGC between "Tier A" and "Bypassed") **is retired**. What decides is the structure route: a route for each core enzyme, rolled up to the locus (§2.4), from the evidence of §4.9. `TractabilityGate` survives in `step2_structure_predictor.py` only as the vocabulary of the three `status` strings and of two `metadata.reason` sentences; `tractability_tier` is a **derived alias** of the locus route.

### 2.1 Biological Collinearity & Precursor Assembly vs. Iterative Recycling
Algorithmic structure prediction in natural products relies fundamentally on **collinear assembly-line logic** and **direct precursor peptide decoding**:
- **Tractable Assembly Lines & Precursors (Tier A)**:
  - In a modular NRPS, the spatial sequence of catalytic domains along the protein sequence directly dictates the sequence of monomers incorporated into the chemical scaffold; that is the one case where a structure is assembled (route `A_ASSEMBLE`). An NRPS-like enzyme has a single module and its A domain's substrate is a building block only (`A_PARTIAL`).
  - In fungal **RiPPs (Ribosomally synthesized and Post-translationally Modified Peptides)**, the chemical core is templated by an underlying precursor gene / smORF, with post-translational tailoring and cyclization mediated by hallmark enzymes (prolyl oligopeptidase POPB, DUF3328, UstH, lanthipeptide synthetases). Step 2 reports the precursor's core-peptide *candidates* (`A_PARTIAL`, a FunSuite hypothesis) and assembles no structure from them (decision D11).
- **Non-Tractable / Iterative Pathways (Bypassed)**: 
  - **Iterative Fungal PKS (HR-PKS and NR-PKS)**: Unlike modular bacterial PKS, fungal polyketide synthases are overwhelmingly **iterative single enzymes** that reuse their active sites cyclically to produce diverse chain lengths and folding patterns without collinear domain order.
  - **Terpenes, Indoles, and Alkaloids**: Biosynthesis is catalyzed by cyclases, prenyltransferases, and decorating monooxygenases acting on central precursors (IPP, DMAPP, tryptophan), lacking modular domain assembly lines.

**How the route recognises an iterative PKS (T204, retired as a gate in T233).** The consolidation's ontology (`consolidation/ontology.py`, `CLASS_MAP`) folds `HR-PKS`, `NR-PKS`, antiSMASH's `T1PKS` and the other PKS spellings into the one canonical class `PKS`, so the consolidated `consensus_class` can never say that a cluster is iterative. T204 therefore read the raw class of every tool prediction and bypassed a cluster when ANY tool named `HR-PKS` or `NR-PKS`. That rule is **no longer a gate**: it was a label-reading rule that left `PR-PKS` and the `PKS-NRPS` / `NRPS-PKS` hybrids Tier A "until the user opens a card" (decision D5 closed that), and it decided per BGC. The route reads the labels per protein from the approved mapping (`routing_mapping.py`, §2.4), and an HR-PKS, NR-PKS, PR-PKS, unresolved type I PKS, type III PKS or a fused PKS-NRPS core is `B_HOMOLOGY` (the closest characterised cluster is recorded, no structure). A fused PKS-NRPS protein is also an `A_PARTIAL` contribution for its NRPS module, because the amino-acid building block of an NRPS module is predictable whatever the polyketide part does: its A domain is called by the predictors an NRPS-like core's is (T237, §2.2), and the PKS part and its AT domains get no call. The cases of T204 survive as route tests (`tests/test_step2_iterative_pks.py`): every label spelling and every real cluster maps to the decision it had, and the four differences are decisions: `PR-PKS` is iterative evidence and `B_HOMOLOGY`; `PKS-NRPS` / `NRPS-PKS` are `B_HOMOLOGY` (not Tier A) without being "iterative" evidence; a spelling that is no label of the approved table (`HR_PKS`, `HR-PKS-like`) is never read as a class (its core is `REVIEW` with an `unclassified_label` reason and a warning); and the roll-up decides a mixed locus (a terpene synthase beside an HR-PKS makes the locus `B_CLASS`, as the demo's BGC_009).

The record of such a locus keeps what T204 wrote, derived from the route evidence (`structure_routing.iterative_pks_evidence`), so that the web's bypass note (§2.3) keeps saying who named the enzyme until phase 3 replaces it: `metadata.reason` (`A tool's class names an iterative PKS (HR-PKS, NR-PKS or PR-PKS), which has no collinear domain order`), `metadata.gate_rule` (now `funsuite-heuristic:structure-routing`: FunSuite's reading of the label) and `metadata.iterative_pks_evidence`: one entry `{tool_name, original_id, raw_class, iterative_pks_classes}` per tool prediction that named an iterative PKS to a routed core, the tool's string unchanged and the labels read from it (`["HR-PKS"]` for FunBGCeX's `HR-PKS, TC (Pyr4), PT (UbiA)`); entity `IterativePksEvidence`, `docs/data_dictionary.md` §7.G. antiSMASH's `T1PKS` alone is never evidence (it covers modular and iterative type I PKS alike, and is `PKS_T1_UNRESOLVED`: `B_HOMOLOGY` by class).

### 2.2 What each route does

| Route | `tractability_tier` (alias) | `status` | A-domain predictors | RAIChU | BGC-MAP | The record holds |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `A_ASSEMBLE` | `Tier A` | `Eligible - Processed` | every A and AT domain the extractor isolates (antiSMASH consensus, Stachelhaus-NN, MASPR with `--engine maspr` for the NRPS line) | **yes**, and only when the *locus* route is `A_ASSEMBLE` | a whole SMILES only | `a_domains`, `predicted_monomer_sequence`, `predicted_structure_smiles` (whole, or a flagged fragment), `structure_source` `assembled` |
| `A_PARTIAL` | `Tier A` | `Eligible - Processed` (NRPS-like); `Eligible - RiPP Precursor Assembly` (RiPP) | the A domains of the NRPS-like cores only, each `metadata.low_confidence` | no | no | NRPS-like: `a_domains` (substrate only), no monomers, **no SMILES**. RiPP: the hunter's candidates in `raichu_details`, **no SMILES** |
| `B_HOMOLOGY` | `Bypassed` | `Bypassed - Non-tractable assembly line` | only the A domain(s) of the NRPS module of a **fused PKS-NRPS** core (its `A_PARTIAL` contribution, T237), each `metadata.low_confidence`; none for a PKS-only core, and never an AT domain | no | no | the route and why, `cores`, `analog_hit`, `hint_smiles`, `metadata.reason` (T204's three keys for an iterative PKS); for a fused PKS-NRPS core, `a_domains` (substrate only, with `predictor_calls`) and `metadata.tools_executed` / `engine` / `total_domains_detected`. No monomers, **no SMILES**, `structure_source` `none` |
| `B_CLASS` | `Bypassed` | same | none | no | no | the same |
| `REVIEW` | `Bypassed` | same | none | no | no | the same; every reason code verbatim |
| `SKIP` | `Bypassed` | same | none | no | no | the same (`no_core_enzyme`) |

`status` keeps the three spellings it always had, so an older report and a new one read alike; the route is in `structure_route`. A mixed locus (a core of one route, a core of a worse one) follows the worst route (§2.4): demo BGC_007, two `A_ASSEMBLE` NRPS cores and a terpene synthase, is `B_CLASS`, so **no engine runs on its NRPS cores** (decision item 5); gate G5 still read their A-domain calls, computed in process and not recorded. A core left out of the roll-up (a tailoring prenyltransferase, DMATS or prenyl diphosphate synthase beside a scaffold-forming core: reason `excluded_from_roll_up`) keeps the route its class gets alone and adds no engine. When the route could not be computed (a bug; the record says so in a `routing` warning) nothing runs and the record is Bypassed.

Which A domains MASPR is asked about follows the route (design 5.2): the NRPS assembly line once G1, G3, G4 and G6 pass (its calls are what gate G5 reads, so the route counts them: decision D17), the NRPS-like cores of an `A_PARTIAL` locus and the NRPS module of a fused PKS-NRPS core of a `B_HOMOLOGY` locus (T237). A PKS-only core, a terpene synthase, a RiPP, a line a gate sent to review and a locus with no core send MASPR nothing, in `funsuite maspr` and in `funsuite structure --engine maspr` alike.

**The NRPS module of a fused PKS-NRPS (T237).** A fused protein (KS and A domains on one protein, class `PKS_NRPS_FUSED`) has two contributions: `B_HOMOLOGY` for the protein and `A_PARTIAL` for its NRPS module (`cores[].contributions`, part `nrps_module`). The first sets the locus route; the second asks for the substrate of the module's A domain. The A domain is called by the same code as any other (antiSMASH's consensus, the Stachelhaus-NN match, an external `--maspr-output` file, MASPR with `--engine maspr`; every call kept in `predictor_calls`, the confidence as the predictor gave it, `null` allowed) and flagged `metadata.low_confidence` with a reason that says the module is part of an enzyme whose polyketide part is not assembled. The rule is written once, `structure_routing.plan_engines` (`EnginePlan.module_loci`, from `nrps_module_loci`), and is limited to a `B_HOMOLOGY` **locus**, as the design's table says: a fused core beside a terpene synthase (`B_CLASS`) or in a `REVIEW` locus has its contribution recorded and no call, as an NRPS-like core there has none. On the author's host this is `Rickiella_edulis` BGC_007 (`RICKED_000925`, antiSMASH `NRPS, T1PKS`, FunBGCeX `PKS-NRPS`), the only fused core of the 116 BGCs; its A domain is called `Pro` by antiSMASH and `Ala` by Stachelhaus-NN (`Phe` by MASPR when asked).

### 2.3 What Step 2 records for a bypassed cluster, and what the web view says about it (T188, T204, T233)

A cluster whose route runs no engine still gets a prediction record, so a BGC with no record at all is one Step 2 was never run on. The record holds, and nothing more:

- `tractability_tier: "Bypassed"` and `status: "Bypassed - Non-tractable assembly line"` (an `A_PARTIAL` record is `Tier A` by the alias, with its own contents, §2.2);
- `consensus_class`, the class the consolidation resolved (the record never rewrites it: the iterative `PKS` of the demo's BGC_009 stays `PKS`);
- the route (`structure_route`, `route_reasons`, `mixed_locus`), the evidence the route read (`cores`), the closest characterised cluster (`analog_hit`) and antiSMASH's own core structure (`hint_smiles`, never a prediction), whatever the route;
- empty `a_domains` (except the A domain(s) of the NRPS module of a fused PKS-NRPS core in a `B_HOMOLOGY` locus, T237, §2.2) and empty `predicted_monomer_sequence`, `structure_source: "none"`, and no SMILES, SVG, `structure_completeness` or BGC-MAP score (and so nothing under `metadata.withheld`: nothing was offered to a scorer);
- `metadata`, which says why, in one of two forms:

| Bypassed by | `metadata` |
| :--- | :--- |
| a locus that holds no iterative PKS core | `reason`: the route's own words (`structure_routing.bypass_reason`): the messages of the reasons that decided the locus route, joined by `; ` (for example `antiSMASH terpene, FunBGCeX TC (Pyr4) -> TERPENE_SYNTHASE: B_CLASS`, `FunBGCeX PT (UbiA) -> PT_TAILORING: REVIEW`, `no core enzyme was named by antiSMASH, FunBGCeX or f-BGM (CoreFinder and icsbgc route nothing)`), its only entry. Nothing is invented: every word is a route reason's message |
| a locus that holds an iterative PKS core (HR-, NR- or PR-PKS; T204) | `reason`: `A tool's class names an iterative PKS (HR-PKS, NR-PKS or PR-PKS), which has no collinear domain order`; `gate_rule`: `funsuite-heuristic:structure-routing` (the reading of the label is FunSuite's); `iterative_pks_evidence`: one entry `{tool_name, original_id, raw_class, iterative_pks_classes}` per tool prediction that named one to a routed core (§2.1); entity `IterativePksEvidence`, `docs/data_dictionary.md` §7.G |

A bypassed record that holds the fused NRPS module's calls adds to its `metadata`, beside `reason`, `tools_executed` (the predictors that ran, `Stachelhaus-NN` and `MASPR` with `--engine maspr`), `engine` and `total_domains_detected`. A route that could not be computed has the reason `The structure route could not be computed, so no engine ran for this cluster`. A report written before T204 or T233 holds the old record (Tier A, with a fragment SMILES or a one-residue SMILES) until `funsuite structure` runs again; rerunning it into the same results directory leaves the old `structures/raichu/<id>_raichu_*.svg` on disk, and the web (`merge_step_reports`) embeds no diagram for a Bypassed record or for a record whose route is not `A_ASSEMBLE`, so the stale drawing is not shown beside "no structure".

Steps 3 and 4 take the record as it is: a record without a SMILES has nothing to classify or profile, so NP-Classifier, ClassyFire, the PIKAChU mass, ADMET-AI and Deep-PK are not offered anything for it and there is nothing to withhold (T113); Step 3's `funsuite_rule_based_class` still comes from the consolidated class (`PKS` gives `Polyketide`), and BGC-MAC reads the region, not the Step 2 record.

**The BGC page** (`#/bgcs/<id>`, tab "Step 2: Structure & Assembly", `ChemicalStructureViewer`) shows a `role="note"` above the structure canvas only while `tractability_tier` is `Bypassed` (never for a Tier A cluster):

1. "Step 2 did not predict a structure for this cluster." and, for a record that carries its route, "Step 2 bypassed this cluster" (a record of an older report says the Tractability Gate did), with the class and `metadata.reason` exactly as recorded (a record without a reason says "Step 2 recorded no reason for it": none is invented);
2. for a record whose `metadata.iterative_pks_evidence` is a non-empty list (T204), the consolidated class as recorded ("Consolidated class: PKS") and, for each entry, the tool, its original id and its raw class exactly as written ("FunBGCeX BGC10: HR-PKS, TC (Pyr4), PT (UbiA)"); the note never calls a cluster iterative on its own account, it names who did;
3. for the classes §2.1 explains (`Terpene`, `Indole`, `Alkaloid`: the sentence of *Terpenes, Indoles, and Alkaloids*; `HR-PKS`, `NR-PKS` as a class, and every record that carries evidence of an iterative PKS: the sentence of *Iterative Fungal PKS*), that sentence word for word, labelled "Step 2 guide, section 2.1" so it reads as the guide's reason for the class and not as a finding about this cluster's enzymes, which the page does not know;
4. nothing more for a class §2.1 does not explain (`Other`, `Isocyanide`, `Saccharide`): the note says what was recorded and no reason is guessed.

The quoted sentences live in `web/src/utils/bypassReason.ts` (`DOCUMENTED_BYPASS_REASONS`), and `web/src/tests/frontendGuidelines.test.mjs` checks each against section 2.1 above: rewording the two sentences of §2.1, or dropping the producer's three keys, fails `npm --prefix web test` until the helper follows.

**The rest of the tab (T203, T233).** The page states a value only from what Step 2 recorded for that cluster (never a constant or a default), and a Bypassed record holds none of them: the record is made without the RiPP hunter, RAIChU and BGC-MAP, and (except the NRPS module of a fused PKS-NRPS core, T237, whose A domain the table then lists) without the A-domain predictors, so no value of theirs was computed, which is not the same as "none found". A routed record also holds the evidence harvest (`cores`), an analog hit and a hint, and a mixed locus reads its A-domain calls in process (gate G5) without keeping them, so the words claim no more than "nothing was assembled or kept": never "no engine ran", "nothing was searched" or "bypassed before the predictors ran". "Bypassed" is decided in one place, `isBypassed()` (`web/src/utils/bypassReason.ts`: `tractability_tier === "Bypassed"`, never an empty list, the status text or the class), and the words are `web/src/utils/step2Record.ts`'s:

| Where on the BGC page's Step 2 tab | A Bypassed cluster | A Tier A cluster |
| :--- | :--- | :--- |
| Header subtitle | No structure: Step 2 bypassed this cluster. | `Structure assembled by RAIChU <version>.` from `method` (`upstream:raichu@<version>`); `Structure as Step 2 recorded it; the report names no producer for it.` when `method` is absent or `not_computed`; `No structure was recorded for this cluster.` when `predicted_structure_smiles` is empty (every `A_PARTIAL` record) |
| Status badge | `status` as recorded, in a rounded box that wraps under the title when the two do not fit (it was a `rounded-full` oval of five lines at 320 px) | the same |
| Monomers | `Not predicted: bypassed` | the length of `predicted_monomer_sequence` (`1 unit`, `3 units`; `0 units` for an `A_PARTIAL` record, which assembles none), `Not recorded` when the list is absent |
| Cyclization | `Not run: bypassed` | `raichu_details.cyclisation_type` as RAIChU wrote it; for a RiPP record of an older report (`source_mode: fungal_ripp_hunter` and `is_cyclic: false`, with a structure) `Linear` captioned `RiPP core peptide: no macrocyclisation is applied`; otherwise `Not recorded`, never a default |
| BGC-MAP Match | `Not run: bypassed` | the score, `Not scored` with the withheld reason, or `N/A` |
| Synthesis Engine | `Not run: bypassed` | `metadata.tools_executed` joined with ` + ` (caption `engine: <metadata.engine>`); else `metadata.engine` (`ripp_hunter` for a RiPP record whose hunter ran), captioned `the RiPP hunter did not run` when `metadata.ripp_hunter_method` is `not_computed`; else `Not recorded` |
| BGC-MAP card | badge `Not Run` and: BGC-MAP was not run on this cluster: it scores a predicted structure, and Step 2 predicted none for this bypassed cluster. | unchanged |
| Assembly ribbon (no monomers) | Step 2 assembled no monomers for this cluster: it was bypassed. | No collinear assembly monomers predicted for this cluster. |
| Domain table (no domains) | Step 2 recorded no adenylation (A) or acyltransferase (AT) domain calls for this cluster: it was bypassed, and a bypassed cluster keeps A-domain calls only for the NRPS module of a fused PKS-NRPS. | Step 2 recorded no adenylation (A) or acyltransferase (AT) domains for this cluster. (a RiPP record's branch harvests none, so "recorded", not "detected") |
| RiPP precursor card | | the core-peptide candidate as a hypothesis; for a record with a structure (an older report) "The rendered product is the linear core peptide: no macrocyclisation is inferred.", else "No structure is assembled from the core peptide candidate: it is reported as a hypothesis only." |
| Tab label count | none (a Bypassed cluster's tab shows no count, also when the table lists the A domain of a fused PKS-NRPS's NRPS module) | `a_domains.length` |

The words the table quotes are checked against `utils/step2Record.ts` by `npm --prefix web test`, and so is the order of `_predict_routed` they rest on (the Bypassed record is built by a branch that calls no predictor, hunter, RAIChU or BGC-MAP).

### 2.4 The structure route (T228 computes it, T233 acts on it)

The structure routing ([`step_02_structure_routing.md`](step_02_structure_routing.md): decisions D1 to D18, the 29 answers of the approval) decides per **core enzyme**, from the evidence of §4.9, and rolls the cores up to the BGC. T228 computed the route and recorded it beside the old gate; **since T233 it decides**: the engines follow the locus route (§2.2), `tractability_tier` is its derived alias and `structure_source` says whether RAIChU assembled the SMILES. Steps 3 and 4, the exports and the web still read the SMILES and the alias, so a record without a SMILES is simply not offered to them.

**The six routes** (`structure_route`): `A_ASSEMBLE` (a multi-module collinear NRPS that passed gates G1 to G6: a backbone *may* be assembled), `A_PARTIAL` (building blocks only: an NRPS-like enzyme, a fungal RiPP precursor, never a SMILES), `B_HOMOLOGY` (iterative and hybrid PKS, fused PKS-NRPS, an NRPS with an iterative signature: the closest reference, no structure; the NRPS module of a fused PKS-NRPS also has its A-domain calls, T237), `B_CLASS` (terpene synthase, isocyanide synthase, cyclodipeptide synthase, phosphonate PEP mutase, a locus whose only core is a DMATS...: the class only), `REVIEW` (evidence missing, a tool disagrees, a label unclassified, a gate failed, a bacterial-type profile in a fungal genome) and `SKIP` (no scaffold-forming core). `A_ASSEMBLE` does not promise a structure: RAIChU may fail, or be skipped (`--skip-raichu`, `--engine maspr`), and then `structure_source` is `none`.

**The class of each protein** comes from the user-approved mapping of tool labels to 26 canonical classes ([`step_02_structure_routing_mapping.md`](step_02_structure_routing_mapping.md): the 103 antiSMASH 8.0.4 rules, the 32 FunBGCeX 1.0.1 labels, the 7 f-BGM families and `Other`), which is code data (`src/funsuite_bgc_np/routing_mapping.py`) kept equal to that file row for row by `tests/test_routing_mapping.py`. That test also checks a committed snapshot of antiSMASH's rule files, FunBGCeX's vocabulary and f-BGM's families, so that a rule with no class fails the unit tier (decision D8, item 7); an integration twin compares the snapshot with the installed tools. A label the table has no row for (a newer antiSMASH) is never silently a class and never stops the run: its core is `REVIEW` with the reason `unclassified_label:<tool>:<label>` and a `routing-mapping` entry of `step2_warnings`. The union rule applies (a protein any of the three tools names is routed); a specific PKS class replaces `PKS_T1_UNRESOLVED`; KS and A domains on one protein are one fused PKS-NRPS; the same protein called NRPS and NRPS-like is settled by its domain order (a condensation domain: NRPS) with a `tool_disagreement` reason, and is `REVIEW` only where there is none; a protein only antiSMASH's `NRP-metallophore` rule named, without an A or C domain, is a siderophore-pathway *component* and takes no route.

**The gates**, on the `NRPS_MODULAR` proteins of the locus, which are one assembly line (answer 3), all evaluated:

| Gate | Rule | Source |
| :--- | :--- | :--- |
| G1 modules | at least `min_at_modules` (2) A-T modules, the initiation module counted, summed over the line; antiSMASH `aSModule` and FunBGCeX domain order must agree where both exist | `cores[].module_counts` |
| G2 integrity | pass, `integrity_not_assessed` as a visible reason (antiSMASH's active-site finder has no NRPS check) | `cores[].integrity` |
| G3 iterative | fails when antiSMASH's `NRP-metallophore` label is on the locus, or the MIBiG top hit is an **active** accession of table G3a (version stripped) and holds a core's own locus tag, or FunBGCeX's similar BGC is an **active** FunBGCs id of table G3b; no cluster-similarity threshold | `mibig_top_hit`, `funbgcs_similar_bgc`, `cores[].source_labels` |
| G4 complete | no contig edge; no antiSMASH region at all is `REVIEW` too | `cores[].contig_edge` |
| G5 substrates | every A domain has a call from any predictor (`predictor_calls`), confidence as given. Read only when G1, G3, G4 and G6 leave the line a candidate; the calls are computed in process (antiSMASH's consensus, Stachelhaus-NN, an external `--maspr-output` file; MASPR's own under `--engine maspr`) and are *recorded* only when the locus route is `A_ASSEMBLE` (§2.2). Where two predictors **disagree**, the headline assembly stays and the other combinations are assembled up to `assembly_cap` (§4.11) | `a_domains[].predictor_calls` |
| G6 class vote | a CoreFinder product class with no counterpart among the routed classes is a conflict: `REVIEW` for an assembly candidate, a flag elsewhere | `tool_predictions` of CoreFinder |

A line that fails G3 is `B_HOMOLOGY` whatever else failed (every other failing code is recorded); any other failure is `REVIEW`; none is `A_ASSEMBLE` with `integrity_not_assessed`, `iterative_risk_unknown` and `tailoring_not_modelled` recorded. `iterative_risk` `unknown` means no curated iterative NRPS matched, **not** that the NRPS is known to be collinear.

**The roll-up.** The locus takes the first of `REVIEW`, `B_CLASS`, `B_HOMOLOGY`, `A_PARTIAL`, `A_ASSEMBLE` that a scaffold-forming core has (so a terpene synthase beside a PKS reads "class only"; an `A_PARTIAL` core never raises the locus). DMATS, a tailoring prenyltransferase, a prenyl diphosphate synthase and the five primary-metabolism rules are *non-scaffold*: left out while a scaffold-forming core exists (`excluded_from_roll_up`); alone, a DMATS locus is `B_CLASS`, a prenyltransferase `REVIEW`, a prenyl diphosphate synthase `SKIP` (several lone kinds combine as `REVIEW` > `B_CLASS` > `SKIP`); no core at all is `SKIP`. `mixed_locus` is true when the scaffold-forming cores' routes differ. `route_counts` and `routing` (the digests of the mapping and of the iterative lists, `min_at_modules` and `assembly_cap`, both constants of `TOOL_DEFAULTS["structure_routing"]` with no command-line option) are on the report.

**Real data** (the 116 BGCs of the author's host, run with `funsuite structure --skip-bgc-map` in `funsuite-raichu`): `A_ASSEMBLE` 1 (demo BGC_008, fumiquinazoline), `A_PARTIAL` 20, `B_HOMOLOGY` 18, `B_CLASS` 27, `REVIEW` 10, `SKIP` 40, six mixed loci. Every one of the 116 routes equals section 10 of [`step_02_structure_routing_impact.md`](step_02_structure_routing_impact.md). Since T233 the derived alias is `Tier A` for 21 of them (35 before: 14 left, none entered), and 1 of the 33 SMILES stored by the reports on disk survives (demo BGC_008, a flagged fragment: its chain ends in a CT module that RAIChU draws as a wildcard atom), so **no whole structure is predicted on any route**; the 14 NRPS-like one-residue SMILES, the two siderophore structures of `Rickiella_edulis` BGC_027 and `GCF_000585535.1` BGC_019 (G3 catches them by the `NRP-metallophore` label) and every PKS fragment are gone. `step2_predictions.json` differs from the T229 build in `tractability_tier`, `status`, `a_domains`, `predicted_monomer_sequence`, the SMILES and RAIChU fields and `metadata` only (plus the new `structure_source`); `cores`, the route, the reasons, `analog_hit` and `hint_smiles` are byte-identical (`jq -S`, `created_at` and the run's directory normalised).

```bash
# the route of every BGC of a sample, and why (Step 2 reads files already on disk; nothing downloads)
funsuite structure results/NC_007199.1 --skip-bgc-map
jq '.route_counts, .routing' results/NC_007199.1/structures/step2_predictions.json
jq -r '.predictions[] | [.bgc_id, .structure_route, .mixed_locus, .tractability_tier] | @tsv' results/NC_007199.1/structures/step2_predictions.json
jq '.predictions[] | select(.structure_route == "A_ASSEMBLE") | {bgc_id, route_reasons: [.route_reasons[] | .code], cores: [.cores[] | {locus_tag, canonical_class, structure_route, iterative_risk}]}' results/NC_007199.1/structures/step2_predictions.json
```

---

## 3. Strategy Pattern & Domain Architecture

Step 2 is built with a strictly decoupled Strategy Pattern:

### 3.1 Abstract Base Class (`BaseTierATool`)
All Tier A structure prediction engines inherit from `BaseTierATool`:
```python
class BaseTierATool(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def version(self) -> str: ...

    @property
    @abstractmethod
    def supported_classes(self) -> set[str]: ...

    @abstractmethod
    def extract_features(self, bgc: ConsolidatedBGC) -> list[Any]: ...

    @abstractmethod
    def predict(
        self,
        bgc: ConsolidatedBGC,
        features: list[Any],
        tool_output_path: Path | None = None,
        antismash_dir: Path | None = None,
        engine: str = "ensemble",
    ) -> TierAStructurePrediction: ...
```

### 3.2 Dual Domain Support: Adenylation (A) & Acyltransferase (AT)
`ADomainFeature` models both NRPS Adenylation and PKS Acyltransferase domains:
- `domain_type`: `"A"` for Adenylation, `"AT"` for Acyltransferase.
- `signature_code`: 10-residue Stachelhaus active-site code for A-domains (e.g., `DVLFAGGVAK`), or 24-residue ATSignature for AT-domains (e.g., `QWETDYSQQAGHSSGRDVAYHSNV`).
- `predicted_substrate`: Amino acid monomer (e.g., `Phe`, `Leu`, `Cys`, `Pro`, `nDodec`) or polyketide extender unit (`Malonyl-CoA`, `Methylmalonyl-CoA`, `Methoxymalonyl-CoA`, etc.).
- `metadata.stachelhaus_ties` (T110): only on the A-domain calls the Stachelhaus-NN matcher made. `[]` when its best substrate is unique; otherwise the substrates that share the best similarity, the call being the first of them (§4.2 item 4).

### 3.3 Collinear Monomer Assembly
For multi-domain NRPS, modular PKS, and Hybrid PKS-NRPS clusters, domains are sorted along the genomic scaffold by start position (and coding orientation), producing a true collinear precursor chain:
- **NRPS Example (`BGC_053`)**: `['Trp', 'Leu', 'Cys', 'Leu', 'Lys']`
- **Hybrid PKS-NRPS Example (`BGC_020`)**: `['Methylmalonyl-CoA', '3-ohLeu']`
- **Multi-domain Hybrid (`BGC_017`)**: `['Malonyl-CoA', 'nDodec', 'Pro', 'Cys', 'Orn', 'Ala', 'Lys']`

---

## 4. Native Engines & antiSMASH Harvester

Step 2 combines antiSMASH harvesting with a FunSuite nearest-neighbour heuristic (§4.2) and, with `--engine maspr` or a `funsuite maspr` predictions file, the upstream MASPR deep-learning A-domain predictor (§4.3, T37):

### 4.1 AntiSmashHarvester (NRPSPredictor & PKS AT Predictor)
1. Ingests Step 1 antiSMASH outputs (`*.genomic.json` and `*.genomic.gbk`) directly from `results/<sample>/antismash/`.
2. Extracts consensus A-domain specificities, Stachelhaus active-site signatures, and alternative substrate probability distributions from `nrpspksdomains`.
3. Extracts Minowa PKS AT-domain specificity predictions (e.g. `Malonyl-CoA`, `Methylmalonyl-CoA`) and 24-residue ATSignatures, filtering out non-extender starter domains (`SAT`, `cAT`) and inactive motifs.
4. An antiSMASH file it cannot read (a missing, empty, cut or non-UTF-8 GenBank; a truncated JSON or one with no `records` list) is never dropped silently (T115): the harvest goes on with the files it can read, and each problem is returned in the harvest's `problems`, logged at WARNING and recorded in the report and on the BGCs that depend on it (§4.8). A layout antiSMASH never writes (a `records` entry that is not an object) is a bug, not "no data": it raises.
5. **Coordinates are scaffold coordinates, whichever file is read (T150).** `ADomainFeature.start` / `end` (in `step2_predictions.json`, `fungi_bgc_consolidated_with_structures.json` and the `start` / `end` columns of `stachelhaus_nn_predictions.tsv`) are 1-based inclusive positions on the BGC's scaffold, the system of every coordinate of the Step 1 report. antiSMASH writes each `aSDomain` twice with the same `domain_id`: in the record GenBank (`<input>.gbk`, scaffold coordinates) and in the GenBank of its region (`<record>.regionNNN.gbk`, numbers relative to that file, which starts `Orig. start` bases into the record). The harvest read both and the file read last won, so the numbers depended on the order the file system listed them: on the demo sample (`NC_007199.1`) the A domains of BGC_007 carried `31950..33117`, `48317..49551` and `45186..46366`, none of them inside the BGC's `2273973..2410042`, and the other listing order gave the scaffold numbers.
   - **The rule.** A region GenBank is read **shifted by its `Orig. start`** (`antismash_region_origin`, the comment `antismash_region_span` reads), so a domain that both files hold gets the same coordinates from either (checked on the 53 `aSDomain` features of the demo sample: each region-relative value plus the region's `Orig. start` equals the record's), a directory with region files only gives scaffold coordinates too, and a record-level GenBank is read as written. Shifting was chosen over reading the record-level files only because it needs no second source and keeps working when only region files exist. The GenBank files are read in name order, region files first and record-level files last, and the JSON files in name order, so no listing order decides a value and, should the two ever disagree, the record's wins. A region GenBank without a readable `Orig. start` / `Orig. end` is read as written and listed in `problems` (`antismash-gbk`: its numbers are relative to the file).
   - **Both harvesters use it.** `RaichuRunner.harvest_module_domains` (the KR/DH/ER and TE/TD domains of the region GenBank) applies the same shift: the synthetic assembly orders those domains together with the harvested A/AT domains by `start`, so they must share one coordinate system. Before T150 they shared it only when the file system listed the region file last; with the other order the synthetic fallback attached a BGC's reduction and release domains to the wrong modules (measured on the demo sample with the region files made unparseable by RAIChU: BGC_003 lost its `TD` and BGC_009's modules came out PKS before NRPS, with another SMILES).
   - **What did not change.** No other value of Step 2 depends on these numbers: substrate calls, Stachelhaus codes, `sequence` (antiSMASH's own `/translation`), the monomer sequence, the RAIChU structures and diagrams and the warnings are identical between the code before and after T150 on the demo sample, in both listing orders of the new code. The web app displays no domain coordinate.
   - **Older reports.** A report written before T150 holds region-relative numbers for A/AT domains harvested from a region GenBank (and scaffold numbers when the other order happened); rerun `funsuite structure` to get scaffold coordinates.

6. **A domain's `sequence` is its producer's own translation or `null`, never a slice (T167).** `ADomainFeature.sequence` is the amino acid sequence antiSMASH wrote for the domain (the `/translation` of its `aSDomain` feature: 53 of 53 on the demo sample) or the `sequence` of a Step 1 domain entry. A domain with no translation of its own gets `sequence = null` and `metadata.sequence_note` (`no sequence: <producer> wrote no translation for this domain, and none is cut out of the gene protein ...`; for a domain taken from a Pfam accession of the gene, `... the Pfam accession PF00501 of the gene carries no position inside its protein, so the domain spans the gene ...`). The key exists only on those records: a record that carries its producer's sequence has no new key and is unchanged, so a report whose domains are all antiSMASH-harvested is identical to the one written before T167.
   - **What it replaced.** `StachelhausNnRunner._extract_subsequence` gave a domain without a sequence `translation[(start - gene.start) // 3 : (end - gene.start + 1) // 3]`, or the whole translation when the numbers fell outside the gene. The offset counts from the gene's *left* end whatever the strand (a minus-strand gene starts at its right end, so the slice was the mirror-image residues) and treats the genomic span as all coding (every intron before the domain shifted the slice by its length divided by 3). Whole-gene protein stood in for the domain in two more places (no usable coordinates; a Pfam accession), which `sequence` also no longer does.
   - **Why not slice correctly.** That needs the CDS structure (strand, exon list, `/codon_start`) of the gene's GenBank feature, and the consolidated `GeneFeature` keeps only `start`, `end` and `strand`. Putting it there changes the contract in three places for a value no consumer reads. FunSuite does not translate it either: antiSMASH already did, per domain.
   - **How reachable it was (checked on the demo sample and the Step 1 parsers, 2026-10-02).** The consolidated gene never carried a translation (`extract_comprehensive_gene_annotations` drops `/translation`: 0 of 165 genes of `results-full/NC_007199.1`), so the slice returned `None` on every report the pipeline wrote and could only run on a hand-built gene. The Step 1 domain entries a gene can hold are antiSMASH's `sec_met_domain` text, FunBGCeX's and f-BGM's Pfam names, each with `locus_tag`, `domain` and `source` only (175 entries on the demo sample): none writes `start`, `end` or `sequence`, so such a domain spans the gene. SMIPS writes `start` / `stop` in **amino-acid** positions of the protein, with no `locus_tag`, so the merger attaches none of them to a gene and none reaches this code. Every harvested antiSMASH domain carries its own translation. No Step 2 value on the demo samples changed.
   - **What reads it.** Only `MasprRunner`, to retry a domain on its own window of the protein when MASPR finds another number of A domains than Step 2 isolated (§4.3): a domain with no sequence is not retried and says so in `maspr_note` (`the domain has no sequence to retry with`). The slice was a real substring of the protein (the wrong one), so that retry would have asked about the wrong residues. The Stachelhaus-NN matcher reads the 10-residue code, never `sequence`.
   - **Not a `step2_warnings` entry.** A missing sequence does not make a prediction incomplete (the call does not read it) and is the normal state of every domain taken from Step 1 or from a Pfam accession, so a warning per domain would only be noise; the per-record note and MASPR's own `maspr_note` say it where the reader looks.
   - **Older reports.** Reports written before T167 are read unchanged (no key is required). Rerun `funsuite structure` to get the note.

### 4.2 Stachelhaus-NN Matcher (`StachelhausNearestNeighbour`, FunSuite heuristic)
1. **What it is**: a nearest-neighbour matcher over Stachelhaus codes, written by FunSuite. It is **not** an upstream tool and carries `method = funsuite-heuristic:stachelhaus-nn` on every value it produces; its `tool` label is `Stachelhaus-NN`.
2. **Reference table**: `adomain_context_training_data.tsv` from the MASPR repository ([abhinadduri/MASPR](https://github.com/abhinadduri/MASPR)) at commit `bf975f77b379245e0a98dbe17079389da80dbe99`, **2293 records** with 21 tab-separated columns (`substrate`, `stachelhaus_code`, `signature`, taxonomy and domain-context flags), sha256 `412e2879d9d92ecf40d08372176acc07b96927349e0cc129f63a7aeb3ed93b31` (1,881,475 bytes). The MASPR repository declares no licence (no LICENSE file; GitHub reports none), so FunSuite does not ship the table: `funsuite setup` (the `stachelhaus_nn` step, e.g. `funsuite setup --tools stachelhaus_nn`) downloads it from `https://raw.githubusercontent.com/abhinadduri/MASPR/bf975f77b379245e0a98dbe17079389da80dbe99/adomain_context_training_data.tsv` into `third_party/stachelhaus_nn/` (override: `FUNSUITE_STACHELHAUS_NN_DIR`), keeps a copy already there only when it has that checksum, and deletes a download with any other checksum and fails the step. The step needs nothing of the `maspr` step (clone, ESM-2, helper environment). `funsuite setup --check-only` and the Step 2 pre-flight report the **`stachelhaus_nn`** tool id as not ready, naming `funsuite setup --tools stachelhaus_nn`, if the file is missing, has another sha256, or any row does not have exactly 21 fields (since T37 the `maspr` id reports the upstream predictor of §4.3 instead); nothing is downloaded at run time. Until T72 the package shipped only the first 891 rows of this table (a `head`, 39 % of it), so an ensemble run after T72 can call a different substrate for an A domain antiSMASH left unassigned: an exact match or a closer neighbour now found in the other 1402 rows.
3. **Scoring**: an A-domain whose 10-residue Stachelhaus code (`aa10`, harvested from antiSMASH or taken from Step 1 domain annotations) matches a reference code exactly receives that substrate with similarity `1.0`; otherwise substrates are ranked by the minimum Hamming distance between codes and the reported `confidence` is `1 - mismatches / 10`. Substrates tied at the best similarity are reported (item 4). This similarity is not a calibrated probability. A domain without a usable code, or with no same-length reference code, keeps `predicted_substrate = null`, `confidence = null` and `method = not_computed`.
4. **Ties (T110)**: the table has 88 codes (of 868) that map to more than one substrate, and several substrates can share the best Hamming distance, so the best substrate is often not unique. The matcher never hides that. It lists every substrate at the best similarity in `metadata.stachelhaus_ties` of the domain (each name once, in table order; not cut at the five `alternative_substrates`, which stay the five best-ranked substrates), and the call is the first of them:
   - **Exact code match**: the substrate of the first row of the table that carries the code (`stachelhaus_ties` lists the substrates of every row with that code).
   - **Nearest neighbour**: among the tied substrates, the one whose first row (any similarity, any row whose code has the query's length) comes first in the table. That is the rule the matcher applied before ties were reported; T110 changed no call, only made the tie visible.
   - **Reading it**: the key exists exactly on the calls the matcher made in that run (never on antiSMASH, MASPR or external-file values, never on a domain left `not_computed`). `[]` means the best substrate is unique; two or more names mean the call is a choice by table order among equals, not a finding that the first one is likelier. `confidence` stays the similarity of the tie, not a probability, and no probability is invented for the tied substrates. `stachelhaus_nn_predictions.tsv` carries the same list in its last column (§4.5).
   - **Provenance in the report**: the Step 2 report's `metadata.stachelhaus_nn` holds `method`, `calls` (calls the matcher made), `calls_with_ties`, `tie_rule` (the text above in one sentence) and `reference_table`: `file`, `path`, `sha256` (of the file the run read; the pre-flight only lets the pinned one through, so it equals `sha256_pinned`), `sha256_pinned`, `records` (rows read), and the pinned source `repository`, `commit` and `url`. `reference_table` is `null` when the matcher made no call; the whole block is `null` for `--engine maspr` and `--engine antismash`, which never consult the matcher. `metadata.tools` keeps its list of `Name (version)` strings. Reports written before T110 have neither the block nor the key and load as before.
   - **How often (measured, T110, pinned table)**: 88 of its 868 distinct codes (10.1 %) are exact matches that tie (2 to 6 substrates; 3 of them wider than the five alternatives). Querying each code with its own rows removed, which is what a novel code looks like, gives a tie in 446 of 868 (51.4 %), 54 of them wider than the five alternatives (up to 14 substrates). On the *A. fumigatus* Af293 genome (GCF_000002655.1, antiSMASH `--annotation-profile minimal`, `funsuite structure --skip-raichu --skip-bgc-map`) the matcher called 6 A domains and 5 of those calls were ties (2, 2, 5, 7 and 7 substrates); replaying the matcher on the A domains antiSMASH left unassigned in four genomes (Af293, GCA_014839625.1, GCA_001641265.1, GCF_000585535.1) gave 29 calls, 24 of them ties. The call is the first substrate in table order among equals: the table's row order, not a stronger match, decides it. No call changed against the matcher of before T110 on any of these queries.
5. **What it does not do**: no protein-language-model embedding, no neural network and no PKS AT-domain prediction (AT substrates come only from antiSMASH). The reference table is the one published with MASPR (Adduri et al. 2025, bioRxiv, [DOI: 10.1101/2025.01.13.632878](https://doi.org/10.1101/2025.01.13.632878)); the MASPR predictor itself is wrapped separately (§4.3) and never credited for the matcher's values. Since T37 the matcher's pre-flight id is `stachelhaus_nn` (`funsuite setup` entry; the `maspr` id now means the upstream predictor), and since T68 its web progress card is `stachelhaus_nn` too (it was `maspr`, with no alias): that card counts the A domains the matcher tried and called, from the `tool = Stachelhaus-NN` rows of `step2_predictions.json`. When several reference rows share the query's code, or several substrates share the best distance, the tie is listed and the first in table order is the call (item 4).

### 4.3 MASPR Upstream A-Domain Predictor (`MasprRunner`, `funsuite maspr`; T37)
1. **What it is**: the upstream MASPR deep-learning predictor (Adduri et al. 2025, bioRxiv, [DOI: 10.1101/2025.01.13.632878](https://doi.org/10.1101/2025.01.13.632878); repository [abhinadduri/MASPR](https://github.com/abhinadduri/MASPR), no releases, pinned at commit `bf975f77b379245e0a98dbe17079389da80dbe99`), run **unmodified**: FunSuite imports upstream's `maspr_server.py` in a batch driver process of the `funsuite-maspr` helper environment and calls its route function (since T190: no server, no HTTP port). Every value it produces carries `tool = MASPR` and `method = upstream:maspr@<commit of the third_party/maspr clone>`.
2. **What upstream does**: `maspr_server.py` is a FastAPI module (read at the pinned commit, T190): importing it loads ESM-2 650M (`esm.pretrained.esm2_t33_650M_UR50D`, from the torch hub cache) and `maspr_model.pt` into `maspr_model = MASPR()` (line 152) and builds an `app = FastAPI()` that nobody serves; it defines one route function, `predict(request: PredictionRequest)` (line 163, request `{"sequence": <protein>, "k": <int>}`), whose body calls `maspr_model.predict(sequence, k)` and answers `PredictionResponse(predictions=...)` or raises `HTTPException(500, detail=str(e))`. Its bundled `aden_predict` binary (`osx_aden_predict` on macOS; both are x86-64 builds, so Apple silicon needs Rosetta 2 and linux-aarch64 cannot run MASPR) extracts every A-domain of the sequence and the ten Stachelhaus residues; the model embeds them and ranks the substrates of `substrate_smiles.py` by cosine distance in fingerprint space. The answer is `{"predictions": [[label, ...], ...]}`: one ranked list of `k` labels per A-domain found, **without probabilities** (or the refusal, whose `detail` is the text of the exception: `No A-domains found in the input sequence.`, `Error in 'aden_predict': ...`). FunSuite therefore records `confidence = null` for every MASPR call, keeps the ranking in `metadata.maspr_ranking` (labels 2..k also in `alternative_substrates`, with their `rank`) and maps the top label to the upstream SMILES by importing the clone's `substrate_smiles.py` (`metadata.maspr_smiles`).
3. **What FunSuite adds (plumbing only, `src/funsuite_bgc_np/maspr.py`, `maspr_driver.py`)**: **no server runs (T190).** A batch driver, `python -I maspr_driver.py request.json response.json`, is started with the interpreter of the `funsuite-maspr` helper environment (`workflow/envs/maspr.yaml`, built from the upstream `requirements.txt` pin for pin, `uvicorn` included although nothing serves HTTP any more and the driver never imports it; it cannot carry the funsuite package because upstream pins `numpy==1.24.3`, `pandas==1.4.2` and `scikit-learn==1.0.2`, so the driver is a file in the package, run by path, that imports the standard library, `torch` and upstream's module and nothing of FunSuite). It changes into the clone (upstream opens `maspr_model.pt` and `./aden_predict` by relative path), imports `maspr_server` (the model loads once, in that process) and answers every query of its request by calling upstream's `predict` function with upstream's `PredictionRequest`; an `HTTPException` is returned with its `detail` verbatim, any other exception ends the batch (exit status 1, no answer: the run fails, a broken install is never recorded as "this domain has no A-domain"). The request and the answer are two JSON files in a temporary directory: no port is opened, the process reads no terminal, and its output lines go to the run log. The launcher chooses which slice of a protein to send, aligns the answers with the A domains Step 2 isolated and bounds the process: `timeouts.maspr` / `--timeout-min` for `funsuite maspr`, `timeouts.step2` for `funsuite structure --engine maspr`, past which the process group is killed and the command fails. Anything MASPR cannot call keeps `predicted_substrate = null`, `method = not_computed` and the reason (upstream's own text) in `metadata.maspr_note` and in the report's `metadata.maspr.warnings`. AT domains are never sent. **One driver process per sample (T194), one load of the model.** The window retry depends on the whole-protein answer, so the request gives each gene's query the number of A domains Step 2 isolated in it (`expect`) and the windows of those domains (`then`, the follow-up queries): the driver asks a follow-up only when the answer to its parent is a refusal or ranks a number of A-domains other than `expect`, which is the same test `MasprRunner._whole_protein_rankings` applies to the answer afterwards (a test runs the real driver loop against the runner's rule, and a follow-up the runner wanted and the driver skipped would be asked in a process of its own and logged as a warning; it did not happen on any real sample below). That one comparison is all the logic in `maspr_driver.py`; the runner still chooses which windows exist. A genome whose genes all match still takes one process and asks no window; a sequence asked twice in one request (a gene shared by overlapping BGCs, a window equal to another) is answered by upstream once. The request and the answer carry a format version (`PROTOCOL_VERSION`, 2; version 1, T190, had no follow-ups and the same rows); the launcher refuses an answer of another version and any row the request did not allow. The options of the retired server are refused, not read as aliases: `--maspr-startup-timeout` / `step2.maspr_startup_timeout` / the adapter's `startup_timeout` stop with a message naming `--timeout-min`; a workflow that sets `step2.maspr_startup_timeout` stops when it is parsed.

   **Which sequence is sent.** Upstream's documented input is a gene protein sequence ("all A-domains in a given gene sequence"), so each gene's protein is sent once and the ranked lists are aligned by position with that gene's A domains. The protein is the consolidated gene translation or, when the record has none, the parent CDS translation the harvester now reads from the antiSMASH GenBank (`metadata.protein`). When upstream returns a different number of A-domains than Step 2 isolated, each domain is retried on **its own window of the same protein**: the antiSMASH `AMP-binding` feature extended downstream by `--maspr-flank` residues (default 250), accepted only when exactly one A-domain comes back. This is necessary because `aden_predict` aligns only a *complete* adenylation domain: on MASPR's own training records it reproduces their published Stachelhaus codes from `adomain_sequence` values of ~550-575 aa, while antiSMASH's feature covers ~300-400 aa and is rejected with "no alignment to a domain found". FunSuite only selects the slice upstream sees; it computes no signature and no substrate. `metadata.maspr_query` records which slice produced each call: `gene`, `window`, or `domain` when no parent protein was available and only the bare antiSMASH feature could be sent.
4. **Pre-flight (`maspr` tool id, zero downloads)**: the clone at the pinned commit with its source files, `maspr_model.pt` (6,176,124 bytes, sha256-checked), the platform `aden_predict` binary (size and executable bit), the two ESM-2 650M files in the torch hub cache (`$TORCH_HOME/hub/checkpoints`, default `~/.cache/torch/hub/checkpoints`; the same files BGC-MAC/BGC-MAP use) and the helper environment's interpreter (`FUNSUITE_MASPR_ENV`, `--maspr-env` or `step2.maspr_env`, naming the env prefix or its `bin/`), whose packages (`torch`, `fair-esm`, `fastapi`, `pydantic`, `rdkit`, `scikit-learn`, `pandas`, `numpy`: what the driver's import of upstream's module needs) are probed in that interpreter. The clone's `maspr_server.py` is also read as text (never imported: that loads ESM-2) to confirm it defines the route function, the request model and the model object the driver calls. Nothing is started and no model is loaded. `funsuite setup` / `funsuite bootstrap-maspr` clone, check out the commit and prefetch the ESM-2 files; the packages come only from `conda env create -f workflow/envs/maspr.yaml`.
5. **What it does not call.** `aden_predict` is lossy on long multi-modular fungal NRPS proteins and rejects domains it cannot align, so a run legitimately leaves some domains uncalled. On *Penicillium* cf. *maximae* GCA_014839625.1 (darwin/arm64, CPU, 2026-09-23) `funsuite maspr` called **19 of the 28 distinct** Tier A A-domains (14 `gene`, 5 `window`); the other 9 carry upstream's own message in `metadata.maspr_note` (6 "No A-domains found in the input sequence.", 2 "no alignment to a domain found", 1 with no protein sequence available). Nothing is substituted for them. A domain shared by overlapping consolidated BGCs is queried once and written once, so these counts are per distinct domain; `step2_predictions.json` still carries one record per (BGC, domain) pair.
6. **Two ways to use it**: `funsuite structure --engine maspr` relabels every A domain (all queries of the sample go to the driver before the BGC loop; AT domains keep antiSMASH's value; no RAIChU synthesis, hence no BGC-MAP score); `funsuite maspr <sample>` writes `structures/maspr_predictions.json`, the external-predictions format that `funsuite structure --maspr-output <file>` applies first under **any** engine, which is how MASPR calls, antiSMASH values, the Stachelhaus-NN matcher and RAIChU combine (§5.8). A domain the file already fills is never re-queried and never overwritten, including under `--engine maspr`. Domains MASPR could not call are listed under `uncalled` and left out of that file, so the ensemble still fills them. Neither runs in a web job: the web runner runs the ensemble engine with no `--maspr-output` file, so the web progress page has no MASPR card (T68); `--engine maspr` also runs from Snakemake (`step2.engine: maspr`).
7. **Same answers as the server it replaced (T190, measured 2026-10-06; darwin/arm64, CPU, 10 cores, ESM-2 files in the page cache).** The old path (the `uvicorn maspr_server:app` process and its loopback `POST /predict`, code of `origin/main` `5f18d65`) and the driver ran on the same real A-domains and gave the same upstream answers, ranking by ranking and message by message; the only difference is the text of a refusal in `metadata.maspr_note`, which no longer begins with the server's `MASPR server HTTP 500: `.

   | Input | A domains (called / not called) | Queries sent to upstream (rankings / refusals) | Identical upstream answers | Wall time, old server / new driver | Peak resident memory, old / new |
   |---|---|---|---|---|---|
   | `funsuite maspr`, *A. fumigatus* chromosome NC_007199.1 (the demo sample, antiSMASH JSON harvested) | 10 (8 / 2) | 9 (5 / 4) | 9 of 9; JSON identical | 20.1 s / 23.3 s | 5.60 / 5.71 GB |
   | `funsuite maspr`, GCF_000585535.1 (67 BGCs, 24 Tier A) | 18 (4 / 14) | 27 (2 / 25) | 27 of 27; JSON identical | 14.1 s / 21.8 s | 5.71 / 5.56 GB |
   | `funsuite structure --engine maspr`, GCF_000585535.1 | 18 (4 / 14) | the same 27 | `step2_predictions.json` identical in every field | 9.7 s / 22.0 s | 5.55 / 5.55 GB |
   | 33 queries from MASPR's own training table (20 whole A domains, 5 of them cut to the 300 aa head antiSMASH gives, 5 at `k` = 2, a protein with two A domains, a junk and an empty sequence) | not a sample: queries sent straight to upstream (two driver processes, one per `k`) | 33 (26 / 7) | 33 of 33 | 51.8 s / 55.7 s | 5.57 / 5.63 GB |

   The T190 driver took **two** driver processes where the window retry was needed (the three `funsuite` rows above), so it loaded ESM-2 once more than the server did: about 8 s with the weights in the page cache, about 40 s cold (the first load on this host). T194 (below) is back to one. No port is open while the driver runs: a watcher listing the INET sockets of the processes every 0.25 s saw the server's listener and its client connections in 124 of 139 samples of the old path and none in 149 samples of the driver on the 33 queries and in 118 samples of the two real-sample runs. Not run: linux-x86-64, CUDA and a web job (the web runner never runs this engine).

8. **One process per sample (T194, measured 2026-10-07; darwin/arm64, CPU, 10 cores, ESM-2 files in the page cache, `nice`, one process at a time).** The T190 driver (code of `t215-web-gcf-drawer-takes-focus-from-the-keyboard` `7359577`, a `git archive`, its `__file__` asserted) and the T194 driver ran `funsuite maspr` and `funsuite structure --engine maspr` on the same two real samples (the demo *A. fumigatus* chromosome NC_007199.1 and GCF_000585535.1, each with its antiSMASH JSON and GenBank files, read-only copies), two rounds each, the two paths interleaved. Every predictions JSON and every `step2_predictions.json` (and the `stachelhaus_nn_predictions.tsv` and `fungi_bgc_consolidated_with_structures.json` beside it) is identical field by field (214, 222, 512 and 1,707 fields; only `created_at` and the output directory differ), upstream gave the same answer to every sequence both paths asked, and the follow-ups the T194 driver asked are exactly the windows the T190 second process asked.

   | Sample | A domains (called / not called) | Proteins asked / windows declared, asked, not needed | Driver processes, T190 / T194 | Wall time, T190 / T194 (two rounds) | Peak resident memory, T190 / T194 |
   |---|---|---|---|---|---|
   | `funsuite maspr`, NC_007199.1 | 9 (8 / 1) | 6 / 9, 1, 8 | 2 / 1 | 18.8 s (first run, page cache still filling), 14.3 s / 11.4 s, 11.5 s | 5.52, 5.76 GB / 5.85, 5.72 GB |
   | `funsuite structure --engine maspr`, NC_007199.1 | 9 (8 / 1) | the same | 2 / 1 | 14.4 s, 14.4 s / 11.3 s, 11.9 s | 5.68, 5.71 GB / 5.89, 5.68 GB |
   | `funsuite maspr`, GCF_000585535.1 | 18 (4 / 14) | 14 / 16, 13, 3 | 2 / 1 | 11.9 s, 12.1 s / 8.8 s, 9.4 s | 5.59, 5.60 GB / 5.52, 5.69 GB |
   | `funsuite structure --engine maspr`, GCF_000585535.1 | 18 (4 / 14) | the same | 2 / 1 | 11.8 s, 12.1 s / 9.0 s, 9.1 s | 5.56, 5.68 GB / 5.69, 5.52 GB |

   The demo sample has 9 A domains where the T190 rows above have 10: the tenth sits in a cluster the Tractability Gate bypasses (`BGC_009_NC_007199.1`), which `funsuite maspr` does not query. Both samples exercise both branches (genes that match and need no window; genes that do not match, whose windows are asked in the same process). The saving is the second load of the model (2.5 to 3.3 s here with the weights in the page cache; about 40 s when they are not, which this check did not measure: `purge` needs root); the peak memory is one model's either way. No port was open in any of the 554 samples of the sixteen runs. `tests/test_maspr_real.py` (integration) runs the real driver on a batch whose follow-ups are asked for a mismatch and a refusal and not for a match, and checks each answer against the same sequence asked alone.

### 4.4 RAIChU Assembly-Line Drawing Engine (`RaichuRunner`)
Integrated directly into Step 2 via `RaichuRunner`, **RAIChU** (*Reaction Analysis through Illustrating Chemical Units*; Terlouw et al., "RAIChU: automating the visualisation of natural product biosynthesis", *J. Cheminform.* 2024, [DOI: 10.1186/s13321-024-00898-x](https://doi.org/10.1186/s13321-024-00898-x)) turns a module architecture and its domain substrate specificities into 2D chemical structures (SMILES) and vector diagrams. The installed release is pinned to `raichu==1.0.2` (see §5.1); `RaichuRunner.version` reports the version actually installed and it is recorded in `raichu_details.raichu_version`.

**What RAIChU is, and is not.** RAIChU performs only the reactions it is given. It predicts no substrate, and it applies a tailoring reaction or a macrocyclisation only from an explicit `TailoringRepresentation` / `MacrocyclizationRepresentation`. FunSuite supplies neither, because no tool in this pipeline localises tailoring or ring-closure atoms — so `raichu_details` records `tailoring_reactions_declared: 0` and `macrocyclisations_declared: 0`, and the structures below come from the collinear assembly line alone. `RaichuRunner` is deliberately not a `BaseTierATool`: it contributes no domain feature and no substrate call.

1. **Substrate normalisation**: exact-match lookup of the predicted substrate against RAIChU's own substrate names — amino acids including non-proteinogenics (`3-hydroxyleucine`, `ornithine`, `pipecolic acid`, `2S-aminododecanoic acid`) and polyketide units (antiSMASH's `mal` / `mmal` / `mxmal` / `emal` codes and their long spellings, plus the `acetyl`, `propionyl`, `isobutyryl`, `benzoyl` starters). Substring matching is not used: it would silently strip the modification of a residue such as `3-hydroxyleucine`. A substrate with no RAIChU equivalent, and a domain nothing called, keep RAIChU's own sentinel (`**Unknown**` for NRPS, `WILDCARD` for PKS) and are drawn with a wildcard atom (`[*]`). **No monomer is ever substituted for an absent prediction** — there is no alanine and no malonyl-CoA default.
2. **Dual representation builder**:
   - **Which region file**: the region GenBank is the one antiSMASH itself assigned to the BGC — the antiSMASH `ToolEvidence.original_id` (`regionNNN`) names `<record>.regionNNN.gbk`, and its span must overlap the BGC. Without such evidence, the region files of the scaffold are read and the one overlapping the BGC the most is used. The span is `Orig. start + 1` .. `Orig. end` of the file's `##antiSMASH-Data##` structured comment (antiSMASH writes the region's Biopython location, 0-based start, exclusive end; 1-based since T102). The region files of a scaffold are `<scaffold>.regionNNN.gbk` with a record id equal to the scaffold (`scaffold_1` never takes `scaffold_10.region001.gbk`, which a substring match did before T102), or, for a scaffold named without its version (FunBGCeX's `NC_007199`), the files of `NC_007199.1`; a lone region file without an antiSMASH span is accepted, several are not. A consolidated BGC that merges several antiSMASH regions carries one evidence per region and is drawn from the region overlapping it the most (RAIChU reads one region file). The choice is recorded in `raichu_details.region_file`. A first-match glob is never used (it handed every BGC on a scaffold `region001`: 82 of 99 BGCs on a real *A. fumigatus* run before this was fixed). The same locator serves the RiPP hunter, BGC-MAP and, since T102, Step 3's BGC-MAC and CHAMOIS (`antismash_region_lookup` also returns why no region was found).
   - **antiSMASH GenBank region parser**: `load_antismash_gbk` reads the full modular architecture from the region GenBank, preserving condensation, epimerisation, methylation and ketoreduction domain topologies. Substrates RAIChU resolved there are never overwritten, and neither are its sentinels: only `**Unknown**` / `WILDCARD` modules (RAIChU also writes `**Unknown**` for a CAL-loaded PKS starter) are offered a Step 2 domain call (antiSMASH harvest, Stachelhaus-NN, or an external predictions file), and a module nothing fills keeps RAIChU's own sentinel. A Step 2 domain is matched to a RAIChU module **by gene** (RAIChU names every domain with its locus tag) **and by position within the gene in protein order**, which is how RAIChU orders modules on either strand; a gene Step 2 did not harvest keeps its sentinel. When RAIChU cannot parse the file, `raichu_details.region_parse_error` says why (the exception type and message; RAIChU 1.0.2 raises a bare `Exception`, `Cluster is empty. This can happen with Type III PKS clusters`, for an empty file or a region with no module, and `ValueError` for a cut one), a `raichu-region` warning is recorded and the synthetic path is used (§4.8).
   - **Synthetic cluster fallback**: when no region GenBank is available or RAIChU cannot parse it, a collinear `ClusterRepresentation` is built from the harvested catalytic domains — `A` → `C-A-PCP` (no `C` on the first module), `AT` → `KS-AT-ACP` (no `KS` on the starter). KR/DH/ER and TE/TD domains are harvested from antiSMASH's own `aSDomain` features in the region GenBank and placed in the module they follow: the reductive loop in drawing order `DH-ER-KR` before the carrier protein, a release domain after it. KR stereochemistry subtypes are not read, so RAIChU applies its own default rather than a guessed `KRDomainSubtype`. **No thioesterase is injected**: a `TE`/`TD` appears only where antiSMASH annotated one (`termination_domains` per module), and `raichu_details.termination_domain_present` says whether the assembly line has one.
   - **Collinear order**: genes keep their genomic order; within a gene, domains follow protein position — ascending on the plus strand, descending on the minus strand, where the N-terminal module carries the highest coordinate. This applies to the harvested A/AT domains, `predicted_monomer_sequence` and the TSV as well; sorting everything by genomic start (the previous behaviour) reversed every minus-strand multi-module NRPS/PKS, gliP included. **A gene whose strand is not recorded (T176, T183)** has an unknown protein direction: none of its domains has a strand of `1` or `-1` (`ADomainFeature.strand` `0`), and `collinear_order` leaves them in genomic order (ascending start) without calling the gene forward. That is the order the code gave before T183 (it read `0` as `1`), now written down and tested; one domain on the minus strand still orders its gene descending. No strand is invented at the three places that used to default to `1`: a harvested domain whose `aSDomain` is absent from the antiSMASH GenBank (it has no position, `start` = `end` = `0`, either) takes its consolidated gene's strand, both GenBank readers (`harvest_domains`, `harvest_module_domains`) refuse an `aSDomain` whose location has no single strand (its parts lie on both strands: `aSDomain <id> has no single strand`, recorded as below), and the domain TSV writes `.` for a strand of `0`. The order *between* genes is not determined by coordinates: `predicted_monomer_sequence` lists genes in genomic order, whereas RAIChU decides the gene order of the drawn assembly line itself (for the gliotoxin cluster it places gliP's Phe-Ser before the `AFUA_6G09610` Trp module, while the monomer list reads Trp, Phe, Ser). `raichu_details.modules` is authoritative for the structure RAIChU drew.
3. **Assembly and release**: RAIChU performs chain elongation, the reductive loop of each PKS module and the release/cyclisation its own rules support. `predicted_structure_smiles` is the first cyclic product when RAIChU produced one, else the linear product.
4. **Per-module provenance**: `raichu_details.modules` carries one record per module — `module_index`, `module_type`, `gene`, `predicted_substrate`, `raichu_substrate`, `domain_id`, `reduction_domains`, `termination_domains`, and a `substrate_source` of `antismash-region-gbk` (RAIChU's own parse), `step2-domain-call` (with the producing `substrate_tool` and its `substrate_method`), `unmapped-domain-call` (a producer called something RAIChU has no substrate for, e.g. antiSMASH's generic `pk`; the call and its producer are kept and the module is drawn with the sentinel) or `not_computed` (nothing called it; sentinel kept). `substrates_called` counts the modules whose substrate RAIChU actually drew. When RAIChU produced a SMILES, the prediction's `method` is `upstream:raichu@<version>`. The alternative assemblies of §4.11 call the same `predict_structure` once per combination with `forced_domains`: the domains whose Step 2 call must win over the substrate the region file had resolved (the module then takes the call's RAIChU substrate, or the sentinel when RAIChU has none for it, never antiSMASH's value under a call it did not make). The headline passes none, so its assembly is unchanged.
5. **Publication-ready vector diagrams**: rendered into `<sample_dir>/structures/raichu/`:
   - `*_raichu_pathway.svg`: schematic of the multi-modular assembly line with domain architecture and substrate loadings.
   - `*_raichu_product.svg`: 2D chemical structure of the assembled scaffold.
6. **Partial structures: a wildcard atom is flagged, kept and never scored (T113, decision 19).** A module no predictor called keeps RAIChU's sentinel and RAIChU draws a wildcard atom (`[*]`) for it, so the SMILES of such a BGC (e.g. `OC(=O)C[*]` for the PKS BGC_008 of NC_007194.1) is a *fragment*, not a compound. Step 2 keeps it exactly as RAIChU wrote it and adds a flag beside it, `structure_completeness` (see the [data dictionary §7.C](data_dictionary.md#c-sub-entity-structurecompleteness-tierastructurepredictionstructure_completeness)): `status` (`partial` / `complete`), `wildcard_atoms`, `unassigned_modules` (the `module_index` of the `raichu_details.modules` left as a sentinel), the parser (`toolkit`), a `reason` and `method: funsuite-heuristic:wildcard-atom`. The flag is FunSuite's own check, not RAIChU's output, and says so in its provenance; it is set on the structure `funsuite-raichu` parses (PIKAChU, the toolkit that wrote the SMILES: atoms of type `*`; `funsuite-raichu` carries no RDKit and gains none), never by searching the string for `*`. A partial structure is **not queued for BGC-MAP** (§4.6): `bgc_map_match_score` stays `null`, `metadata.bgc_map_method` is `not_computed` and `metadata.withheld.bgc_map` holds the reason; it is not a BGC-MAP failure, so it adds no `bgc_map_warnings` entry, and it is not recorded at all when BGC-MAP was skipped. The report counts them (`metadata.raichu_structures_partial`, `metadata.bgc_map_withheld`). Steps 3 and 4 read the flag and withhold the fragment from NPClassifier, ClassyFire, PIKAChU's mass, ADMET-AI and Deep-PK too (their guides); the web draws the fragment with a "Partial structure" notice and "Not scored" where a value would be. **A report written before T113 has no flag**: it loads unchanged, nothing in it is rewritten, and every later consumer checks the SMILES itself (RDKit) before scoring or sending it, so a wildcard SMILES is not scored retroactively; re-run `funsuite structure` to get the flag.

A missing RAIChU/PIKAChU install raises `RaichuUnavailableError` naming `funsuite setup` and the `funsuite-raichu` environment; it never degrades to an empty result. Use `--skip-raichu` or `--engine maspr` to run Step 2 without structure synthesis.

Every other failure of a RAIChU or PIKAChU call is recorded, not swallowed (T115, §4.8): the assembly (`raichu_details.error`, no SMILES), a cyclic product that cannot be written as SMILES (`cyclic_products_failed`; the others are kept) and a diagram that is not drawn or not written (`raichu_details.svg_error`; the SMILES is kept). These catches stay broad on purpose: raichu 1.0.2 and pikachu-chem 1.1.6 raise `ValueError`, `RuntimeError`, `StructureError`, `DrawingError` and, for input conditions, a bare `Exception`, so there is no narrower contract to catch; what the catch recorded (`"<type>: <message>"`) is what the reader sees.

### 4.5 Tabular TSV Deliverable (`stachelhaus_nn_predictions.tsv`)
On every execution of `funsuite structure`, the pipeline automatically exports `stachelhaus_nn_predictions.tsv` directly into `<sample_dir>/structures/` (previously `maspr_predictions.tsv`):
- Contains one row per A or AT domain recorded in `a_domains`: those of every `A_ASSEMBLE` cluster and the A domains of the NRPS-like cores of an `A_PARTIAL` one (T233; a cluster on another route records none).
- Columns: `bgc_id`, `locus_tag`, `domain_id`, `gene_name`, `start`, `end`, `strand` (`+`, `-`, or `.` when it is not recorded: T183, it was `+`), `predicted_substrate`, `confidence`, `stachelhaus_code`, `alternative_substrates`, `tool`, `method`, `stachelhaus_ties` (T110; last, so files written before still read by position).
- `tool` names the producer of the row's values (`antiSMASH_NRPSPredictor`, `antiSMASH_PKSPredictor`, `Stachelhaus-NN`, `MASPR`, or the `tool` column of an external predictions file, `external_predictions` when it has none); `method` is `funsuite-heuristic:stachelhaus-nn` for matcher rows, `upstream:maspr@<commit>` for MASPR rows (whose `confidence` is `N/A`: MASPR returns a ranking, not probabilities) and `not_computed` (with `predicted_substrate` / `confidence` = `N/A`) when no producer supplied a value. There is no co-credit label (the former `antiSMASH+<engine>` value is gone): each value is attributed to exactly one producer.
- `stachelhaus_ties` is the substrates tied with the call joined by `;` in table order (`Phe;Tyr`), and `N/A` when the row was not a Stachelhaus-NN call or its best substrate is unique (the JSON's `metadata.stachelhaus_ties` tells those two apart: absent versus `[]`; §4.2 item 4).

### 4.6 BGC-MAP Cross-Modal Structure Matching (`BgcMacMapRunner`, batch driver)
Integrated into Step 2 via `BgcMacMapRunner`, **BGC-MAP** (Biosynthetic Gene Cluster-to-Metabolite Matching; Lu et al., *J. Chem. Inf. Model.* 2026, 66(1): 138–151, [DOI: 10.1021/acs.jcim.5c02082](https://doi.org/10.1021/acs.jcim.5c02082); weights Zenodo [10.5281/zenodo.20688675](https://doi.org/10.5281/zenodo.20688675)) scores whether a candidate SMILES was produced by the BGC, $P(\text{SMILES} \mid \text{BGC}) \in [0.0, 1.0]$ (`bgc_map_match_score`, provenance `upstream:bgc-map@zenodo-20688675` in `metadata.bgc_map_method`). The RAIChU SMILES of a Tier A cluster is scored against the region GenBank chosen in §4.4.

**Where it runs (T85).** BGC-MAP's stack (torch, fair-esm, rdkit and the rest of the `ml` / `bgcmac` extras) lives only in conda env `funsuite-bgc-mac-map` (`workflow/envs/bgc_mac_map.yaml`), not in `funsuite-raichu` or the root environment. Step 2 queues every (`A_ASSEMBLE` prediction, RAIChU SMILES, region GenBank) of the sample (only a SMILES RAIChU assembled for an `A_ASSEMBLE` locus can be scored, T233) and, after the last BGC, scores them all in one `python -m funsuite_bgc_np.bgc_mac_map_driver` process run with that environment's interpreter (`FUNSUITE_BGC_MAC_MAP_ENV`, which `funsuite setup` stores; unset, the running interpreter), so the MAP ensemble is loaded once per sample and the proteins of all the queued regions are embedded together, by a few calls of upstream's own `generate_embedding` (which loads ESM-2 650M on each call). The driver reads a JSON request and writes a JSON answer (per region the runner's result, or the upstream exception); its output lines go to the Step 2 log. The scores are written into the predictions (`bgc_map_match_score`, `metadata.bgc_map_match_score`, `metadata.bgc_map_method`) before the report and `fungi_bgc_consolidated_with_structures.json` are saved.

**It is the upstream code that runs (T43)**, imported from the clone `third_party/bgc_annotation` (or the directory `FUNSUITE_BGC_MAC_MAP_DIR` names, T89) inside that process:
1. **Featurisation**: `data_preparation.BGC.Bgc(gbk, database="new", product=[smiles...]).get_enzyme_list()`, one row per candidate SMILES as in upstream's multi-product mode. A CDS with `aSDomain` features contributes its domains, a CDS without them its whole translation.
2. **ESM-2 650M representations**: a call into upstream's own `data_preparation.esm2_emb_cal.generate_embedding(df, esm_ckpt)` (T132: FunSuite keeps no copy of its loop), which loads the model strictly with `load_model_and_alphabet_local` (weights and contact-regression head co-located, md5-verified first) on each call and returns the layer-33 first-token vector of every protein, in batches of 32. The driver embeds the proteins of every queued region together; see the Step 3 guide §2.6 for the CUDA-only truncation quirk and for the memory of this embedding: on the CPU one call holds the whole sample when upstream's batches fit 8000 MB above the model, otherwise the sample's proteins are sorted by length and split into the few calls whose batches fit (`metadata.bgc_map_esm_batching = "length-sorted"`; the BGC-MAP driver run peaked at 16.3 GB on three regions of GCA_014839625.1, one with a 3839-aa protein that upstream's batch would take ~49 GB for, T112).
3. **SMILES**: RDKit canonicalisation exactly as `predict_new.py::canonize_smiles`, then `experiment.train.get_smiles_index` (138-token vocabulary; unknown tokens map to the padding index, as upstream). A SMILES RDKit rejects is an error, recorded as a warning. RDKit does parse a wildcard atom, but a fragment is not a compound and its match probability would mean nothing (T113): `canonical_smiles` refuses it (`WildcardSmilesError`, a `ValueError`), so the runner never scores it: its entry has `match_score: null` and `withheld: "incomplete structure: ..."` and the other SMILES of the call are scored as they would be alone. Step 2 does not even queue a flagged structure (§4.4 item 6); the runner's check is the net for any other path (`funsuite bgc-map --smiles 'OC(=O)C[*]'`).
4. **Ensemble**: `generate_ensemblelist` (strict `load_state_dict`) and `predict_MAP` over `MAPDataset` / `MAP_collate_fn(is_training=False)`; the ensemble-mean sigmoid is the score (four decimals).
5. **Ground truth**: `funsuite bgc-map <gbk> --smiles ... --upstream-cli` runs `experiment/predict_new.py --ckpt MAP_default` unchanged and parses its `MAP_<stem>_<timestamp>.csv` (`Gbk_file, Prospective Product, Probability`). `tests/fixtures/bgc_mac/` holds a real region and upstream's CSV; the test suite requires the driver's score (and, inside `funsuite-bgc-mac-map`, the runner's) to equal it.
6. **No defaults**: when BGC-MAP produced no value (`--skip-bgc-map`, no SMILES, a partial structure (T113: recorded in `metadata.withheld.bgc_map`, not as a warning), no region file, host not ready, driver failure, upstream error, cluster without CDS translations) `bgc_map_match_score` is `null` and `metadata.bgc_map_method` is `not_computed`; every miss except an explicit skip is appended to the report's `metadata.bgc_map_warnings` (`{stage, bgc_id, message}`) and logged at WARNING level. The former `0.0` placeholder and the debug-level skips are gone.

### 4.7 Fungal RiPP Precursor Heuristic & Linear Peptide Assembly (`FungalRippPrecursorHunter` & `RaichuRippRunner`)

> **This is a FunSuite heuristic, not a tool.** `FungalRippPrecursorHunter` is a
> regular-expression scanner written for this project. It is not benchmarked against any
> curated precursor set, no published RiPP predictor is consulted, and no upstream tool
> supplies its family or cleavage calls. Every value it emits is therefore a *hypothesis*,
> named `ripp_family_hypothesis` / `cleavage_hypothesis` and labelled
> `method: funsuite-heuristic:ripp-hunter (unbenchmarked)`. Replacing it with FunBGCeX
> `-m ripps` output is tracked as remediation task T22 follow-up work.

Fungal Ribosomally synthesized and Post-translationally modified Peptides (RiPPs) — amatoxins,
phallotoxins, dikaritins (ustiloxins) and borosins — derive from short precursor open reading
frames (smORFs) that are proteolytically processed, cross-linked and often macrocyclized.
FunSuite-BGC-NP offers a first-pass hypothesis over that biology:

1. **Tailoring-enzyme keyword scan (`detect_machinery`)**:
   Matches annotation text (`product`, `note`, `function`, `gene`, `sec_met_domain`, `db_xref`)
   against keyword/Pfam-accession regexes. This is a **text match, not an HMM search**: there is
   no e-value and no domain boundary. The accessions were checked against the
   [InterPro Pfam API](https://www.ebi.ac.uk/interpro/api/entry/pfam/):

   | Signature | Pfam | InterPro short name | Meaning |
   | --- | --- | --- | --- |
   | `POPB` | `PF00326` | `Peptidase_S9` | Prolyl oligopeptidase family (POPB macrocyclase) |
   | `DUF3328` | `PF11807` | `UstYa` | Mycotoxin biosynthesis protein UstYa (the DUF3328 family) |
   | `LANTHIPEPTIDE` | `PF04738`, `PF05147`, `PF13575` | `Lant_dehydr_N`, `LANC_like`, `DUF4135` | Lantibiotic dehydratase / lanthionine synthetase C-like / LanM domain |
   | `RRE` | `PF05402` | `PqqD` | PqqD-like fold of the RiPP Recognition Element |
   | `RADICAL_SAM` | `PF04055` | `Radical_SAM` | Radical SAM superfamily |

   Three accessions were wrong before T22 and have been corrected: `PF11796` is `DUF3323`
   (not DUF3328), and `PF00583` (`Acetyltransf_1`, a GNAT acetyltransferase) and `PF17417`
   (`Glycoprot_B_PH2`, a herpesvirus glycoprotein domain) had nothing to do with the RRE.
   The `copper amine oxidase` keyword was likewise removed from the `DUF3328` signature: UstYa
   proteins are not copper amine oxidases.
2. **Precursor smORF extraction (`extract_candidate_smorfs`)**:
   Collects annotated CDS translations and performs a six-frame `ATG…stop` translation of the
   region, keeping peptides of 15–140 aa composed only of the 20 standard amino acids.
   A region GenBank the hunter cannot read (missing, empty, cut inside its feature table, not UTF-8)
   raises `RippInputError` naming the file (T115): in Step 2 the BGC keeps its prediction with
   `raichu_details = {source_mode: "none", error: ...}` and a `ripp-hunter` warning (§4.8), and
   `funsuite ripp` stops with the reason (exit code 2). A record without sequence, or ORFs with a codon
   that is not DNA (Biopython's `TranslationError`), are skipped and named in the hunter's `warnings`.
   Each candidate has a `strand`: `1` / `-1` for the strand a smORF was found on, and for an annotated CDS
   the strand of its location, or `null` when the CDS has no single strand (a `join` of parts on both
   strands): the declared translation is still a candidate, but no orientation is invented for it (T183;
   it was written as `1`). Step 2 and the `funsuite ripp` result read the candidate's sequence, never its strand.
3. **Motif-guided leader/core boundary hypothesis (`predict_core_peptide`)**:
   - **MSDIN (amatoxins & phallotoxins)**: `MSDIN`-like N-terminus or detected POPB, core taken
     as the C-terminal `[A-Z]{6,9}P` window (`cleavage_hypothesis: prolyl_cleavage`).
   - **Dikaritin / ustiloxin**: with DUF3328 or UstH keywords, the longest aromatic-containing
     `[KR]`-flanked window (`basic_cleavage`).
   - **Borosin**: with a methyltransferase keyword, the C-terminal `[A-Z]{8,14}[VP]` window.
   - **Generic**: a C-terminal window containing Cys/Ser/Thr (`terminal_cleavage`).
   - **No motif**: a peptide of ≤15 aa is hypothesised to be its own core; anything longer gets
     **no core at all** (`core_peptide: null`, both hypothesis fields `null`). The former
     `seq[-10:]` fallback invented a boundary and was deleted in T22.
   `heuristic_rank_score` on each candidate is an arbitrary ordering weight used to sort
   candidates inside one record. It is not a probability, an e-value or a calibrated confidence.
4. **RAIChU linear peptide assembly (`RaichuRippRunner`), the standalone `funsuite ripp` only (T233).** Step 2 no longer assembles anything from a RiPP precursor (decision D11): its `A_PARTIAL` record holds the hunter's core-peptide candidates in `raichu_details` (`source_mode`, `core_peptide`, `full_precursor`, `ripp_family_hypothesis`, `cleavage_hypothesis`, `ripp_hunter_method`, `machinery`; the key keeps its name because the page reads it there, and none of RAIChU's own fields is claimed), `predicted_structure_smiles` is `null`, `metadata.engine` is `ripp_hunter` and the status string stays `Eligible - RiPP Precursor Assembly`. A RiPP is `A_PARTIAL` only with a precursor ORF (FunBGCeX's `RiPP PP`, decision item 28); without one it is `REVIEW` and the hunter does not run. The command `funsuite ripp` keeps the step below:
   - Builds the core peptide with `raichu.ripp.RiPPCluster` + `make_peptide()` and emits its
     SMILES, then renders `*_ripp_product.svg`.
   - **The product is linear.** RAIChU closes rings only from explicit
     `MacrocyclizationRepresentation` atom pairs, and nothing in this pipeline determines the
     ring-closure atoms of a fungal RiPP, so `is_cyclic` is always `false` and `cyclic_smiles`
     is always empty. The pre-T22 code searched the graph for any free amine and any free
     hydroxyl and bonded them, which fabricated a macrocycle that no tool had predicted.
   - A missing RAIChU/PIKAChU install raises `RaichuUnavailableError` telling the user to use the
     `funsuite-raichu` environment or run `funsuite setup`; it never degrades silently.
   - A RAIChU failure is returned in the result's `error` (assembly) or `svg_error` (diagram), with the
     exception type and message; `funsuite ripp` prints them (`status` is then `Precursor found, RAIChU assembly
     failed`, not `Success`). Step 2 no longer calls it (T233), so a Step 2 record has no `ripp-structure` /
     `ripp-svg` warning.
5. **Cross-modal validation**: none in Step 2 (T233): a RiPP record has no SMILES, so BGC-MAP has nothing to score.


### 4.8 Problems Step 2 records (T115)

No Step 2 failure is visible only at DEBUG level. A failure is loud (it raises), or it is recorded with its reason where the reader of the output sees it, and the BGC it concerns is still predicted, never dropped:

| Where it happens | What the reader sees |
| :--- | :--- |
| An antiSMASH GenBank or JSON the harvest cannot read (`AntiSmashHarvester.harvest_domains`; a GenBank holding an `aSDomain` with no single strand is one, T183), or a region GenBank without a readable `Orig. start` / `Orig. end` (read as written: its coordinates are relative to the file, §4.1 item 5) | `antismash-gbk` / `antismash-json` / `antismash-dir` warning: in the report's `metadata.step2_warnings` once, and in `metadata.step2_warnings` of each BGC that depends on the file (the JSON concerns every NRPS/PKS BGC, a region GenBank only its own BGC). The domains it would have given fall back to what Step 1 recorded. |
| KR/DH/ER and TE/TD domains of the region GenBank (`harvest_module_domains`), or one of them with no single strand (T183) | `region-domains` warning; the synthetic modules lack those domains. |
| RAIChU cannot parse the region GenBank (`build_cluster_from_region`) | `raichu_details.region_parse_error` and a `raichu-region` warning; the structure comes from the harvested domains (`source_mode` `synthetic`). |
| RAIChU assembly raises (`predict_structure`) | `raichu_details.error`, a `raichu-structure` warning, the BGC has no SMILES and is counted in `metadata.raichu_structures_failed`. |
| A cyclic product cannot be written as SMILES | `raichu_details.cyclic_products_failed` and a `raichu-cyclic` warning; the other products are kept. |
| A pathway or product diagram is not drawn or not written | `raichu_details.svg_error` and a `raichu-svg` warning; the SMILES is kept. |
| An alternative assembly (§4.11) RAIChU cannot make, or whose changed domain it did not draw with the substrate it was asked for | the alternative stays in `structure_alternatives` with no `smiles` and its `error`, and a `raichu-alternative` warning; the headline is unaffected. |
| The RiPP region GenBank cannot be read | `raichu_details.error` and a `ripp-hunter` warning (§4.7). (`ripp-structure` / `ripp-svg` belonged to the RAIChU peptide Step 2 no longer assembles, T233.) |
| The structure route of a BGC could not be computed (a bug; the cause is in the message) | `routing` warning; the record has no route fields, is Bypassed and no engine ran for it (T233). |
| A file the per-core routing evidence is read from is there and cannot be read: a region GenBank, FunBGCeX's `<genome>_analysis.csv` (whole, or rows that were read and not kept), the antiSMASH JSON's `active_site_finder` module (T227, §4.9); also a BGC whose antiSMASH evidence promises a region GenBank that the directory lacks, or that merges several antiSMASH regions | `routing-evidence` warning; that evidence is absent from `cores`. A file already reported as `antismash-gbk` / `antismash-json` is not reported again; a file that is simply not there (a tool that did not run, a run with no antiSMASH JSON) is no problem and no entry. |
| RAIChU/PIKAChU not installed | `RaichuUnavailableError` stops the run (never recorded and continued past). |

Each entry is a [`Step2Warning`](data_dictionary.md#f-sub-entity-step2warning-step2_warnings) (`stage`, `bgc_id`, `file`, `message`) and is also logged at WARNING, so the web job log shows it; the web RAIChU and RiPP tool cards count them (`N warning(s) in metadata.step2_warnings`), RAIChU failing on every BGC it was given marks the card `failed`, and the structure view of the BGC lists its own problems above the structure. Exceptions are caught by what the call raises: Biopython's `SeqIO.parse` gives `OSError` and `ValueError` (`UnicodeDecodeError` is one) and, for an empty or non-GenBank file, no record and no error, which is checked for; `json.load` gives `JSONDecodeError` and `UnicodeDecodeError`; Biopython's `Seq.translate` raises `TranslationError`, which is not a `ValueError`. Only the RAIChU and PIKAChU calls keep a broad `except Exception` (§4.4), each recording what it caught. Not recorded: no antiSMASH directory given or found (`--antismash-dir` omitted on a sample without one: the report's `metadata.antismash_dir` is `null`), and a BGC with nothing to assemble (`raichu_details.error` says so, it is no failure).

### 4.9 Routing evidence: what each core protein carries (`routing_evidence.py`, T227)

Structure routing ([`step_02_structure_routing.md`](step_02_structure_routing.md), decisions D1 to D18, phase 1a) gives each core enzyme a route from evidence that Step 1 has already written to disk and the repository parsers did not keep. T227 reads that evidence and records it; T228 turns it into a route and T233 lets the route decide the engines (§2). `predict_bgc` harvests it first, for every BGC, and every record carries it whatever its route (an assembled, a partial and a bypassed record alike). When T227 recorded it, it changed no other field of any record (§4.9 "What did not change" below describes that run).

**Where it is recorded.** `TierAStructurePrediction.cores` (one [`CoreEvidence`](data_dictionary.md#h-sub-entity-coreevidence-tierastructurepredictioncores) per core protein) and `ADomainFeature.predictor_calls`. A report written before T227 has neither and loads unchanged; `cores` `null` means "not harvested", `[]` "harvested, no routing tool named a core".

**What is read, and from where** (all of it parsed from files; nothing is run, nothing downloaded):

| Source | File | What is read |
| :--- | :--- | :--- |
| antiSMASH 8.0.4 | the region GenBank of the BGC, chosen exactly as RAIChU chooses it (`antismash_region_lookup`: the BGC's antiSMASH evidence, else coordinate overlap) and shifted by its `Orig. start` (`antismash_region_origin`, T150) | per CDS the rule that nominated the protein (`gene_functions`: `biosynthetic (rule-based-clusters) NRPS: Condensation` is rule `NRPS`); the `aSModule` records (`type`, `complete` / `incomplete`, `starter_module`, `final_module`, `iterative`, domains); the NRPS/PKS `aSDomain` features (`aSTool` `nrps_pks_domains`) with their `domain_subtypes` (`Iterative-KS`...); the `region` qualifier `contig_edge` |
| antiSMASH | `<sample>/antismash/*genomic.json`, else `*.json` (`antismash_json_files`, the harvester's own rule) | `modules["antismash.modules.active_site_finder"].pairings`: the PKS, thioesterase and p450 checks, read once per sample |
| FunBGCeX 1.0.1 | `<sample>/funbgcex/results/<genome>_results/CSVs/<genome>_analysis.csv` (auto-detected next to the consolidated report like `antismash/`; the `..._analysis_modified.csv` twin is not read) | per protein `core` (one class, or two joined by `,`) and `domain_organization` (the domain order). The file's 0-based start is converted to the 1-based inclusive coordinate |
| f-BGM | `ToolEvidence.metadata.putative_core_enzyme` of the consolidated report | the `{locus_tag: [family]}` map (`Other` names no core) |

CoreFinder's and BGC-MAC's product classes, icsbgc's and SMIPS's anchors and CASSIS's boundaries are not read: they nominate no core (decision D10, answer 11).

**Who is a core.** A protein that antiSMASH (a rule), FunBGCeX (a `core` class) or f-BGM (a family) nominated: the union rule, in which another tool's silence is not a conflict, keyed by the locus tag. A FunBGCeX class counts for a BGC only when the protein lies inside one of the FunBGCeX clusters of that BGC (`allBGCs.csv` span, or its end locus tags): FunBGCeX drops a cluster that is a single `PPPS` or `RiPP PP` gene but keeps the protein in `<genome>_analysis.csv`, so the 3 `PPPS` proteins of `Rickiella_edulis` BGC_008, BGC_023 and BGC_031 are nominated by antiSMASH's `terpene-precursor` rule and not by FunBGCeX. A protein antiSMASH nominated with a rule that names a pathway enzyme and not a scaffold (`NRP-metallophore` also nominates the siderophore enzyme, `RICKED_008327`) is recorded as nominated; deciding it is a component is the routing's work.

**The module counts** (`module_counts`, decision D7: the initiation module counts). antiSMASH: an `aSModule` of type `nrps` with an adenylation domain and a carrier protein, using antiSMASH's own sets (`ADENYLATIONS` = `AMP-binding`, `A-OX`; `CARRIER_PROTEINS` = `ACP`, `ACP_beta`, `PCP`, `PKS_PP`, `PP-binding`, from `detection/nrps_pks_domains/module_identification.py`, 8.0.4). The card words the carrier as `PCP`, `PP-binding` or `ACP`; antiSMASH names the carrier of the reductase-ending NRPS-like enzyme `AFUA_6G08560` `PKS_PP`, and a count that ignored it would disagree with FunBGCeX there for no reason. FunBGCeX: the number of adjacent `A`, `T` tokens in the protein's `domain_organization`. A module is counted on the protein that carries its first domain (two PKS modules of `Rickiella_edulis` span two genes). Each count is kept per protein so that the routing can sum the NRPS proteins of a locus as one assembly line (answer 3).

**Integrity** (`integrity`, decision D16). antiSMASH's `active_site_finder` runs because Step 1 passes `--asf`, and covers PKS domains, thioesterases and p450s only: nothing exists for an NRPS A, T or C domain, so an NRPS is `not_assessed`. The flag is FunSuite's reading of the `PKS_*` domains' checks (`failed` for any `: False`, `passed` for a `: True` and no `False`), antiSMASH's sentences are kept unchanged in `checks`, and the flag gates nothing (a PKS never assembles).

**Missing is not unreadable.** A file that is not there (a tool that did not run for the sample, an antiSMASH run with region files and no JSON) leaves its evidence empty and says so in the record: `region_file` and `contig_edge` `null` for a BGC with no antiSMASH region (55 of the 116 BGCs of the author's host; the routing turns this into `no_antismash_region`), a module count `null` for a source that did not see the protein, `integrity.checks` empty. A file that is there and cannot be read (cut, empty, not UTF-8, not the expected layout) is a `routing-evidence` warning (§4.8) and that evidence is absent; the BGC is still written.

**`predictor_calls`** (decision D17). Every predictor that called an A or AT domain is listed with its tool, `method`, substrate, confidence as it gave it (`null` allowed) and `rank` (1 is the headline, then the others in the engine's order of preference): an external predictions file, antiSMASH's non-`X` consensus, the Stachelhaus-NN match (for an A domain under `ensemble` / `raichu` it is looked up also where antiSMASH had called the domain, a cheap in-process lookup that changes no headline) and MASPR. The headline `tool` / `method` stay the single producer. Real data: the demo BGC_008's domain `AFUA_6G12080_AMP-binding.1` is `4clBza` by antiSMASH (rank 1, headline) and `Ala` by Stachelhaus-NN (0.6, rank 2): two predictors that disagree, which was invisible before.

**What did not change.** Run on the four real samples of the author's host (the demo `NC_007199.1` and `NC_007198.1`, `Rickiella_edulis`, `GCF_000585535.1`; 116 BGCs) with the code before and after T227, `structures/step2_predictions.json` is identical (`jq -S`, `created_at` and the run's directory normalised) once `predictions[].cores` and `predictions[].a_domains[].predictor_calls` are removed, `stachelhaus_nn_predictions.tsv` is byte-identical and the RAIChU SVGs differ only by matplotlib's timestamp and random clip ids. 81 of the 116 BGCs have at least one core, 61 have an antiSMASH region (57 with `contig_edge` false, 4 true) and 55 have none.

```bash
# the evidence of the demo sample's NRPS cores (module counts of both sources)
funsuite structure results/NC_007199.1 --skip-bgc-map
jq '.predictions[] | {bgc_id, cores: [.cores[] | {locus_tag, labels: [.source_labels[] | .tool + ":" + .label], module_counts}]}' results/NC_007199.1/structures/step2_predictions.json
```

### 4.10 What a BGC offers in place of a structure: the analog hit and the hint SMILES (T229, phase 1c)

A locus on a `B_*`, `A_PARTIAL`, `REVIEW` or `SKIP` route gets no structure from Step 2, and even an `A_ASSEMBLE` one gets only a backbone. T229 records, as **two separate objects** on every record that has one (whatever the route), the two things the files already on disk say about the compound: the closest characterised cluster **by name**, and antiSMASH's own guess at the core structure. Neither is a prediction: they never fill `predicted_structure_smiles`, nothing scores or classifies them, and no component shows either yet (the Step 2 tab does, in T236).

**`analog_hit`** (decision D4; [`AnalogHit`](data_dictionary.md#s-sub-entity-analoghit-tierastructurepredictionanalog_hit)). The reference accession, compound name and similarity of the BGC's MIBiG KnownClusterBlast top hit (`mibig_top_hit`: `accession`, `description`, `cluster_type`, `similarity`) and/or FunBGCeX's Similar BGC (`funbgcs_similar_bgc`: a FunBGCs id, the metabolite name, FunBGCeX's similarity score), and **no structure** (`structure` is always `null`): `funsuite setup` downloads no MIBiG structures and FunBGCs holds none. The two sources are told apart by the accession (`is_funbgcs_accession`), never by the field they were stored in, because a report written before T134 keeps a FunBGCs entry in `mibig_top_hit` (7 of the 116 BGCs); `similarity_basis` says which of the two numbers `similarity` is, because the KnownClusterBlast cluster similarity and FunBGCeX's score are never compared. It is cluster-level (`scope` `cluster`): neither source is per core enzyme. A `B_CLASS` locus keeps its closest reference too, so a PKS plus a terpene synthase that reads "class only" still points at its PKS neighbour.

**`hint_smiles`** (decision D15; [`HintSmiles`](data_dictionary.md#t-sub-entity-hintsmiles-tierastructurepredictionhint_smiles)). antiSMASH's `nrps_pks` module chains the consensus substrate of every module of a region, in the gene order it found, into a SMILES (`modules["antismash.modules.nrps_pks"].region_predictions[<region number>]` of its JSON: `sc_number`, `polymer`, `docking_used`, `smiles`, `ordering`). Step 2 reads it from that JSON (never from the GenBank `cand_cluster` qualifier, which Biopython cuts when it is long), for the region the BGC reads (the region RAIChU reads, chosen by `antismash_region_lookup` like every other piece of the routing evidence: the file name `<record id>.region<NNN>.gbk` selects the record and the number), in the same pass over the JSON as the `active_site_finder` checks. It is recorded as a **hint**:

* `collinearity_assumed` is always `true`: every module is used once, in order, which is false for an iterative PKS and a guess for a hybrid. `polymer` and `ordering` show what was assumed.
* A module with no substrate call is a wildcard atom, so a hint is often a fragment (`C([*])C(-O)` for an HR-PKS, `NC([*])C(=O)O` for an NRPS-like enzyme). `structure_completeness` counts the wildcard atoms on the structure **PIKAChU parses** (T113; `funsuite-raichu` has no RDKit; never a search for `*`), exactly as it does for RAIChU's SMILES.
* It is **never scored and never offered to a consumer**: `withheld` names BGC-MAP, NP-Classifier, ClassyFire, the PIKAChU mass, ADMET-AI and Deep-PK with the reason. (The record's own `metadata.withheld` speaks of its predicted SMILES, so the hint carries its own.) Steps 3 and 4 read `predicted_structure_smiles` and nothing else, and a test scans `src/` for the name.
* An empty prediction (antiSMASH writes `""` for a candidate cluster it built nothing for) is not a hint. A region without a prediction, a missing JSON and a BGC without an antiSMASH region give none and are not problems; an unreadable JSON is one `routing-evidence` entry of `step2_warnings` (§4.8) that says the active-site checks **and** the hints are missing.
* `method` is `upstream:antiSMASH@<version>` (the `version` the JSON writes): the SMILES is antiSMASH's value.

**Real data** (the 116 BGCs of the author's host, `funsuite structure --skip-bgc-map` in `funsuite-raichu`):

| | demo `NC_007199.1` | demo `NC_007198.1` | `Rickiella_edulis` | `GCF_000585535.1` | all |
| :-- | --: | --: | --: | --: | --: |
| BGCs | 9 | 1 | 39 | 67 | 116 |
| with an `analog_hit` | 5 | 0 | 6 | 12 | **23** (MIBiG 10, FunBGCs 18, FunBGCs only 13, both 5) |
| ... on a `B_*` route | 2 | 0 | 5 | 10 | **17** of 45 (a MIBiG accession 8, a FunBGCs entry only 9) |
| with a `hint_smiles` | 5 | 0 | 16 | 12 | **33** (8 with a whole SMILES, 25 only a wildcard fragment; 36 entries) |
| ... by route | | | | | `B_HOMOLOGY` 16, `A_PARTIAL` 11, `B_CLASS` 5, `A_ASSEMBLE` 1 |

The approved appendix (`step_02_structure_routing_impact.md` §7) counted 37 hints (12 whole, 25 wildcard-only; 18 `B_HOMOLOGY`, 13 `A_PARTIAL`): the four extra BGCs are four regions for which antiSMASH wrote an **empty** SMILES (`Rickiella_edulis` BGC_009 and BGC_022, `GCF_000585535.1` BGC_025 and BGC_045: two `A_PARTIAL`, two `B_HOMOLOGY`), which the scratch count took for "whole" because they have no wildcard atom. An empty string is no structure, so they carry no hint. Everything else equals the appendix: 23 analog hits, 17 of 45 on a `B_*` route, 25 wildcard-only hints, the per-sample figures of the demo.

`step2_predictions.json` and `fungi_bgc_consolidated_with_structures.json` are identical to the build before T229 (`jq -S`, `created_at` and the run's directory normalised) once `predictions[].analog_hit` and `predictions[].hint_smiles` are removed; `stachelhaus_nn_predictions.tsv` is byte-identical; the 66 RAIChU SVGs differ only by matplotlib's timestamp and random clip ids. The 115 stored Step 2 predictions written before T227 to T229 load with both lists empty.

```bash
# the closest characterised cluster (names only) and antiSMASH's core structure (a hint) of every BGC of a sample
funsuite structure results/NC_007199.1 --skip-bgc-map
jq -r '.predictions[] | [.bgc_id, .structure_route, ([.analog_hit[] | .accession + " " + .name] | join("; ")), ([.hint_smiles[] | .region + " " + .smiles] | join("; "))] | @tsv' results/NC_007199.1/structures/step2_predictions.json
jq '.predictions[] | select(.hint_smiles | length > 0) | {bgc_id, predicted_structure_smiles, hint: [.hint_smiles[] | {region, smiles, polymer, wildcard_atoms: .structure_completeness.wildcard_atoms, collinearity_assumed}]}' results/NC_007199.1/structures/step2_predictions.json
```

### 4.11 Alternative assemblies where the predictors disagree (T234, phase 1e)

Gate G5 lets **any** predictor's call count (decision D17), so an A domain can be called by antiSMASH's consensus, by a Stachelhaus-NN match and by an external MASPR file, and the three can differ. The headline assembly takes one reading (the first call in the engine's order of preference, except where RAIChU keeps the substrate antiSMASH's region file had already resolved, §4.4), and until T234 the other readings were only a list in `a_domains[].predictor_calls`. Now, for an `A_ASSEMBLE` locus only, Step 2 also **assembles the other readings**, with the same `RaichuRunner`, up to a cap, and records them beside the headline. Nothing of RAIChU is reimplemented, and nothing is added to the headline: `predicted_structure_smiles`, `structure_completeness`, `raichu_details`, the SVGs, the TSV and the BGC-MAP score are byte for byte what they were (see Real data below).

**The rule** (`src/funsuite_bgc_np/assembly_alternatives.py`, pure; the orchestration is `Step2StructurePredictor._alternative_assemblies`):

1. **Which A domains.** One whose `predictor_calls` hold two substrates that differ. Two spellings of one amino acid (`Ala`, `alanine`) do not; one predictor alone disagrees with nobody, however many alternatives it recorded; a domain nobody called is gate G5's `REVIEW` and never reaches this step; an `AT` domain is never varied.
2. **Which options.** For each such domain: the substrate the headline structure used (RAIChU's own record, `raichu_details.modules`) is option 0, then each predictor's call in `predictor_calls` order (rank 1 first), then the headline tool's recorded top-k (`alternative_substrates`, five for MASPR and for antiSMASH's NRPSPredictor). Substrates RAIChU is **told the same thing** for are one option (`also_spelled`): the spellings of one amino acid, and every substrate RAIChU has no name for (`4clBza`, `2clBza`, `Hyv-d`, `hydrophobic-aliphatic`), all drawn as its wildcard sentinel, so an unmappable substrate costs one assembly however many spellings there are.
3. **How many.** `combinations` = the product of the option counts of the disagreeing domains, the headline's own combination included. **At most `assembly_cap` (8) RAIChU assemblies per BGC**, the headline's included: up to the cap every combination is assembled (`attempted` = `combinations` - 1); **above it none is**, the headline stands alone, `combinatorial_cap_exceeded` is `true` and `not_tried` = `combinations` - 1. `assembly_cap` is `TOOL_DEFAULTS["structure_routing"]["assembly_cap"]`, read through `RoutingParameters.from_defaults()` and recorded in the report's `routing` (`tests/test_step2_assembly_alternatives.py` pins that no other module spells the number); it has no command-line option, no `config.yaml` key and no web setting (decision item 8).
4. **In which order.** The alternatives are ranked from 2: first by how many disagreeing domains they change from the headline (fewest first), then by the option index of each domain in genomic and protein order. Nothing depends on a set's iteration order or on the order the calls were stored in: the same calls always give the same ranks (a test shuffles them).
5. **What is recorded** ([`StructureAlternative`](data_dictionary.md#w-sub-entity-structurealternative-tierastructurepredictionstructure_alternatives), [`AlternativesSearch`](data_dictionary.md#u-sub-entity-alternativessearch-tierastructurepredictionalternatives_search)): per alternative the substrate chosen for each disagreeing domain with the predictors behind it, the SMILES (RAIChU's, cyclic product first), its T113 `structure_completeness` (a fragment is kept and flagged `partial`), `method` `upstream:raichu@<version>`; a combination RAIChU cannot assemble is kept with `smiles` `null`, its `error` and a `raichu-alternative` warning (§4.8); a combination whose SMILES repeats the headline's or an earlier alternative's is not listed twice (`duplicates_dropped`; ranks stay contiguous). A changed domain that RAIChU's record of the assembly does not show drawn with the substrate it was asked for is an error too: a SMILES is never kept under a combination it is not. No SVG is drawn for an alternative.
6. **What does not happen.** An alternative is **not the predicted structure**. It is never queued for BGC-MAP, and Steps 3 and 4 (NP-Classifier, ClassyFire, PIKAChU's mass, ADMET-AI, Deep-PK) read `predicted_structure_smiles` and nothing else; each alternative says so in `withheld`, and a test scans `src/` for the field name (T113: a new consumer of a SMILES goes through `structure_completeness`). Nothing runs for `--skip-raichu` or for the engines without RAIChU (`--engine maspr`, `--engine antismash`), and no other route has a search (`alternatives_search` is `null`; `structure_alternatives` `[]`).

The report counts the cost: `metadata.raichu_alternatives_attempted` (the extra RAIChU assemblies of the whole run) and `metadata.raichu_alternatives_cap_exceeded` (BGCs that kept the headline alone). The log has one line per BGC that has a disagreement: `the predictors disagree on N A domain(s) (...): C substrate combination(s), assembly cap 8`.

**Real data** (the 116 BGCs of the author's host; `funsuite structure --skip-bgc-map` in `funsuite-raichu`). Only demo BGC_008 is `A_ASSEMBLE` (4 A-T modules), so it is the only record that can have a search; in a default run (antiSMASH and Stachelhaus-NN) the predictors disagree on **one** of its four domains, `AFUA_6G12080_AMP-binding.1`:

| Run | Disagreeing domain: options (option 0 = headline) | Combinations | RAIChU assemblies | Headline | Alternatives |
| :-- | :-- | --: | --: | :-- | :-- |
| default (antiSMASH + Stachelhaus-NN) | `4clBza` + `2clBza` (antiSMASH, both `**Unknown**` to RAIChU), `Ala` (Stachelhaus-NN, similarity 0.6) | 2 | 2 | a fragment (the `4clBza` module is a wildcard atom) | rank 2: `Ala`, **whole** (a cyclic tetrapeptide of Ala, Ala, Trp, Ala; no wildcard atom) |
| with `--maspr-output` (MASPR from `funsuite maspr`) | `Trp` (MASPR, headline), `4clBza` + `Hyv-d` (antiSMASH), `Ala` (Stachelhaus-NN), `Phe`, `Pro` (MASPR's recorded top-k) | 5 | 5 | **whole** (MASPR's `Trp`) | rank 2 `4clBza` (the fragment above), 3 `Ala` (whole), 4 `Phe` (whole), 5 `Pro` (whole) |

The cap is not reached on the host (the most is 5 of 8); the three other samples have no `A_ASSEMBLE` locus, so no search. Against the T233 build, `step2_predictions.json` and `fungi_bgc_consolidated_with_structures.json` of all four samples are identical (`jq -S`, `created_at` and the run's directory normalised) once `predictions[].structure_alternatives` and `predictions[].alternatives_search` (and the two counters of the report's `metadata`) are removed; `stachelhaus_nn_predictions.tsv` is byte-identical; the pathway SVG of BGC_008 is byte-identical and the product SVG differs only by matplotlib's date and clip ids. The same holds for the run that feeds MASPR's calls (`--maspr-output`). The combinatorial cases (2, 8 and 9 combinations, a fragment, an alternative RAIChU cannot assemble) are covered by `tests/test_step2_assembly_alternatives.py` on synthetic records.

```bash
# the search of every A_ASSEMBLE locus of a sample (the headline is unchanged; a default run needs no MASPR)
funsuite structure results/NC_007199.1 --skip-bgc-map
jq '.predictions[] | select(.alternatives_search != null and (.alternatives_search.domains | length) > 0) | {bgc_id, headline: .predicted_structure_smiles, search: (.alternatives_search | {cap, combinations, combinatorial_cap_exceeded, attempted, not_tried, duplicates_dropped}), alternatives: [.structure_alternatives[] | {rank, choices: [.choices[] | {domain_id, substrate, raichu_substrate}], smiles, completeness: .structure_completeness.status, error}]}' results/NC_007199.1/structures/step2_predictions.json
# with MASPR's calls as a second opinion (MASPR runs in funsuite-maspr; about 6 GB and 10 to 20 s on the demo)
export FUNSUITE_MASPR_ENV="$HOME/miniforge3/envs/funsuite-maspr"
funsuite maspr results/NC_007199.1
funsuite structure results/NC_007199.1 --maspr-output results/NC_007199.1/structures/maspr_predictions.json --skip-bgc-map
```

---

## 5. Command-Line Execution Reference

**Pre-flight.** Before any work, `funsuite structure` verifies every engine the run will call and aborts with a `funsuite setup` instruction if one is not ready (no downloads at run time): `stachelhaus_nn` (the reference table `funsuite setup` downloads, with its pinned sha256 and 21 fields per row; no packages or weights) for `--engine ensemble`, `maspr` (pinned clone, model, platform `aden_predict`, ESM-2 650M files and the `funsuite-maspr` helper environment named by `FUNSUITE_MASPR_ENV` / `--maspr-env`; §4.3) for `--engine maspr` and for `funsuite maspr`, `raichu` (packages) for `--engine ensemble|raichu` unless `--skip-raichu`, and `bgc_mac_map` (upstream clone, BGC-MAC/BGC-MAP checkpoints, ESM-2 650M weights and contact-regression head at their published sizes, md5-verified again before loading, and the packages probed in the interpreter of `FUNSUITE_BGC_MAC_MAP_ENV`) unless `--skip-bgc-map` (`--engine maspr` runs no RAIChU, so it gates neither `raichu` nor `bgc_mac_map`). The web runner, which runs in the root environment, runs Step 2 as `funsuite structure` with the ensemble defaults and the interpreter of the environment `FUNSUITE_RAICHU_ENV` names (`funsuite-raichu`, stored by `funsuite setup`), and applies the same gate with that interpreter before it starts (T87). The Snakemake `onstart` pre-flight checks the composite `structure` entry (the ensemble's three tools) or, for another `step2.engine`, exactly the tools that engine calls, with the same interpreter, in one probe (T93): Snakemake runs in the root environment, which has no RAIChU, while the `step2_structure_prediction` rule runs in Snakemake's copy of `workflow/envs/raichu.yaml`, which `funsuite setup` builds from the same spec as `funsuite-raichu` (phases 1 and 3). Without `FUNSUITE_RAICHU_ENV` the probe runs in the root environment and stops the run on `raichu`, naming the variable and `funsuite setup --tools raichu`. The Python packages of Step 2 come from the `structure` extra (`pikachu-chem`, `timeout-decorator`) of `pyproject.toml`, which `workflow/envs/raichu.yaml` installs (`-e ../..[structure]`); BGC-MAP's come from the `ml` (`torch`, `fair-esm`, `hydra-core`, `rotary-embedding-torch`) and `bgcmac` (`rdkit`, `tensorboard`, `pytz`, `gradnorm-pytorch`: what the upstream BGC-MAP code imports) extras, which only `workflow/envs/bgc_mac_map.yaml` installs (T85); `raichu==1.0.2` itself is installed pinned and hash-checked with `pip install --no-deps --require-hashes` by `workflow/envs/raichu.post-deploy.sh` when that environment is created (Snakemake runs the script; after a manual `conda env create` run it once), because it pins `biopython==1.76`. The root environment (`environment.yml`) deliberately does not carry RAIChU: run `funsuite structure` inside `funsuite-raichu` (the Snakemake `step2_structure_prediction` rule does, and the web runner launches it there through `FUNSUITE_RAICHU_ENV`), or pass `--skip-raichu` / `--engine maspr` in the root environment. Nothing is pip-installed at run time.

**Logs (T119).** `funsuite.step2` writes its INFO lines once, to the terminal (stderr) only; the tool log under `results/<sample>/logs/run-<timestamp>-<pid>/step_02_*/` (the run's log directory, T129) holds the reporter's progress lines. The logger does not propagate: PIKAChU, which RAIChU calls, runs `logging.basicConfig()` through its module-level `logging.info()` calls, and a propagating logger printed every line after the first RAIChU structure a second time (`INFO:funsuite.step2:...`). See the Step 4 guide, *Logs*.

FunSuite-BGC-NP standardizes all pipeline operations through the unified `funsuite` CLI entry point.

### 5.1 Standard Execution (Recommended: Ensemble Mode)
To route the cores, harvest antiSMASH catalytic predictions (A and AT domains), match unassigned A-domain Stachelhaus codes with the Stachelhaus-NN heuristic, and synthesize chemical structures and SVG diagrams via RAIChU for the loci whose route is `A_ASSEMBLE`:
```bash
# Pass the sample directory directly (automatically resolves consolidated JSON, antiSMASH, and outputs)
funsuite structure results/GCA_014839625.1

# The BGC-MAP driver runs of the sample are bounded by --timeout-min (default 1440 min, `timeouts.step2`
# for Snakemake; the web runner bounds the whole `funsuite structure` run by the same value): past it
# their process group is killed and the command fails (T88); so are the MASPR driver runs of --engine maspr (T190).
funsuite structure results/GCA_014839625.1 --timeout-min 2880

# Every available CPU by default (T100): the BGC-MAP driver's torch/BLAS pools and the MASPR driver
# run with --cpus threads (RAIChU and the Stachelhaus-NN matcher are single-threaded Python).
# --cpus N caps it; the Snakemake rule passes its `threads` (`snakemake --cores N`), the web job its CPU slider.
funsuite structure results/GCA_014839625.1 --cpus 4
```

Or target the consolidated JSON explicitly with custom output:
```bash
funsuite structure results/GCA_014839625.1/consolidated/fungi_bgc_consolidated.json \
    --output results/GCA_014839625.1/structures/step2_predictions.json \
    --engine ensemble
```

### 5.2 Specificity Engine Selection
FunSuite-BGC-NP supports four engine modes via `--engine`:
- `--engine ensemble` (Default): antiSMASH NRPSPredictor / PKSPredictor values when Step 1 harvested them, the Stachelhaus-NN code matcher for A domains antiSMASH left unassigned, and RAIChU chemical synthesis. Each value keeps the `tool` and `method` of its single producer.
- `--engine maspr`: A-domain substrates from upstream MASPR (§4.3, a local batch driver, no server) for every A domain (antiSMASH A-domain calls and the Stachelhaus-NN matcher are not used; AT domains still come from antiSMASH); no RAIChU synthesis. Needs the `funsuite-maspr` helper environment (`--maspr-env` or `FUNSUITE_MASPR_ENV`); `--maspr-k` sets the ranked labels per domain (upstream default 5), `--maspr-flank` the residues added to an antiSMASH feature when a domain is retried on a protein window (default 250); the driver's time limit is `--timeout-min` (`timeouts.step2`), and `--maspr-startup-timeout` was removed in T190 (no server to wait for; it is refused, naming `--timeout-min`).
- `--engine antismash`: Extracts catalytic domain specificities strictly from Step 1 antiSMASH annotation files (`*.genomic.json` and `*.genomic.gbk`).
- `--engine raichu`: Focuses strictly on RAIChU enzymatic assembly and chemical structure generation.

```bash
# Upstream MASPR for every A domain (batch driver in the funsuite-maspr helper env; no server, no port)
# FUNSUITE_MASPR_ENV is stored in the funsuite environments by `funsuite setup` (funsuite-maspr)
funsuite structure results/GCA_014839625.1 --engine maspr --maspr-k 5

# Force antiSMASH-only harvester mode
funsuite structure results/GCA_014839625.1 --engine antismash
```

### 5.3 RAIChU Customization Options
- `--skip-raichu`: Skip chemical structure synthesis (SMILES) and SVG diagram generation (useful for high-throughput specificity screening).
- `--svg-dir <path>`: Specify a custom directory for pathway and product SVG vector diagrams (defaults to `<sample_dir>/structures/raichu`).

```bash
# Skip SVG diagram generation and chemical synthesis
funsuite structure results/GCA_014839625.1 --skip-raichu

# Save SVGs to a custom directory
funsuite structure results/GCA_014839625.1 --svg-dir results/GCA_014839625.1/figures/svg
```

### 5.4 BGC-MAP Cross-Modal Matching Options
- `--skip-bgc-map`: Skip cross-modal BGC-to-chemical structure matching with BGC-MAP.
- Standalone CLI command `funsuite bgc-map`: Query any BGC GenBank directly against one or multiple candidate SMILES; `--upstream-cli` runs upstream's unmodified `experiment/predict_new.py` instead and parses its CSV (ground-truth mode). A candidate with a wildcard atom (`[*]`) is a fragment and is not scored (T113): the driver mode prints `none` with the reason and the JSON entry carries `withheld`; `--upstream-cli` cannot withhold one of a list and refuses it before running, naming the SMILES.

```bash
# Match candidate SMILES directly against a cluster GenBank
funsuite bgc-map results/GCA_014839625.1/antismash/WIWV01000005.1.region001.gbk \
    --smiles "CC(=O)NC1C(O)C(O)C(CO)OC1O"

# Batch matching against a file of candidate SMILES with TSV output
funsuite bgc-map results/GCA_014839625.1/antismash/WIWV01000005.1.region001.gbk \
    --smiles-file candidates.txt \
    --output bgc_map_rankings.tsv

# Ground truth for one candidate: upstream's predict_new.py (--ckpt MAP_default), its MAP_*.csv parsed
funsuite bgc-map results/GCA_014839625.1/antismash/WIWV01000005.1.region001.gbk \
    --smiles "CC(=O)NC1C(O)C(O)C(CO)OC1O" --upstream-cli

# Run Step 2 pipeline with BGC-MAP matching enabled (default), inside funsuite-raichu; BGC-MAP runs
# in funsuite-bgc-mac-map through FUNSUITE_BGC_MAC_MAP_ENV (stored by `funsuite setup`; pass it
# explicitly until setup has stored it):
conda activate funsuite-raichu
FUNSUITE_BGC_MAC_MAP_ENV="$(conda info --base)/envs/funsuite-bgc-mac-map" funsuite structure results/GCA_014839625.1

# Run Step 2 pipeline without BGC-MAP matching
funsuite structure results/GCA_014839625.1 --skip-bgc-map
```

### 5.5 Fungal RiPP CLI & Standalone Options
- `--skip-ripp`: Skip the RiPP precursor hunter in Step 2. Since T233 the hunter reports core-peptide candidates only (route `A_PARTIAL`, no SMILES, no RAIChU), so `--skip-raichu` and `--engine maspr|antismash` leave it running; only `--skip-ripp` (or a BGC with no region GenBank) stops it, and the record then says `ripp_hunter_method: not_computed`.
- Standalone CLI command `funsuite ripp`: Mine smORFs, tailoring machinery, and draw RAIChU's linear core peptide directly from any regional GenBank file (the standalone command keeps the RAIChU step that Step 2 dropped in T233).

```bash
# Standalone RiPP mining and 2D chemical structure synthesis
funsuite ripp results/GCA_014839625.1/antismash/WIWV01000006.1.region001.gbk

# Standalone execution saving rendered SVGs and JSON report
funsuite ripp results/GCA_014839625.1/antismash/WIWV01000006.1.region001.gbk \
    --svg-dir results/GCA_014839625.1/structures/raichu \
    -o results/GCA_014839625.1/structures/ripp_prediction.json

# Run Step 2 pipeline skipping the RiPP precursor hunter
funsuite structure results/GCA_014839625.1 --skip-ripp
```

### 5.6 Execution with an External Specificity Predictions File
To map pre-computed A/AT-domain specificity predictions (TSV, CSV, or JSON; columns `domain_id`, `predicted_substrate`/`substrate`, `confidence`, optional `alternative_substrates`, `stachelhaus_code`, `tool`) onto the assembly lines, before the built-in engines:
```bash
funsuite structure results/GCA_014839625.1 \
    --maspr-output path/to/external_specificity_predictions.tsv
```
Rows from this file are labelled with their `tool` column, or `external_predictions` when it has none, and keep their `method` column when they carry one (an invalid label aborts the run).

*Note: Command aliases `funsuite predict-structure` and `funsuite step2` are also supported.*

### 5.7 Programmatic Python API
```python
from pathlib import Path
from funsuite_bgc_np.step2_structure_predictor import Step2StructurePredictor

predictor = Step2StructurePredictor()
report = predictor.process_sample(
    input_path=Path("results/GCA_014839625.1/consolidated/fungi_bgc_consolidated.json"),
    output_path=Path("results/GCA_014839625.1/structures/step2_predictions.json"),
    antismash_dir=Path("results/GCA_014839625.1/antismash"),
    output_svg_dir=Path("results/GCA_014839625.1/structures/raichu"),
    engine="ensemble",
    skip_raichu=False,
)

print(f"Total BGCs: {report.total_bgcs}")
print(f"Tier A (assembled or partial): {report.tier_a_eligible_count}")
print(f"Bypassed: {report.tier_a_bypassed_count}")

# Inspect predicted SMILES structures
for pred in report.predictions:
    if pred.predicted_structure_smiles:
        print(f"[{pred.bgc_id}] SMILES: {pred.predicted_structure_smiles}")
        print(f"  Pathway SVG: {pred.raichu_pathway_svg}")
        print(f"  Product SVG: {pred.raichu_product_svg}")
```

### 5.8 MASPR Calls Combined with the Ensemble (`funsuite maspr`)
`funsuite maspr` isolates the A domains the structure route allows (§2.2: the NRPS assembly line that passed gates G1, G3, G4 and G6, and the NRPS-like cores of an `A_PARTIAL` locus; the router and its evidence are those of `funsuite structure`) exactly as `funsuite structure` does (same extractor, same antiSMASH harvest, same `domain_id`s), queries upstream's predictor once per gene (batch driver, one process, `--timeout-min` / `timeouts.maspr`) and writes `structures/maspr_predictions.json` (`predictions` rows with `substrate`, `confidence: null`, `alternative_substrates`, `smiles`, `maspr_ranking`, `tool: MASPR`, `method: upstream:maspr@<commit>`; `uncalled` domains with their reason; `warnings`). Feeding that file to the ensemble keeps MASPR's provenance on the domains it called and leaves the rest to antiSMASH, the matcher and RAIChU:
```bash
# FUNSUITE_MASPR_ENV is stored in the funsuite environments by `funsuite setup` (funsuite-maspr)
funsuite maspr results/GCA_014839625.1 --k 5          # -> results/GCA_014839625.1/structures/maspr_predictions.json
conda run -n funsuite-raichu funsuite structure results/GCA_014839625.1 \
    --maspr-output results/GCA_014839625.1/structures/maspr_predictions.json
```
