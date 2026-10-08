<!-- Reference supplied by the user on 2026-10-07; superseded where docs/step_02_structure_routing.md says so. -->
# Card: core-enzyme routing for structure prediction (Tier A / Tier B)

| Field | Value |
|---|---|
| Card ID | TBD (assign from the pack's numbering; do not reuse an existing ID) |
| Written against | FunSuite-BGC-NP pack docs v1.4.1 (five-step layout) |
| Step | Structure Prediction. This is "Step 3" in current orchestration and "Step 2" in the earlier pipeline report. Refer to it by function in code (rule: step numbers live only in orchestration) |
| Status | Proposed, 2026-10-07 |
| Reads | Step 1 frozen catalog, Step 2 exports (I02), plus the new architecture fields in section 8 |
| Profile | The routing logic is `default`. Each tool it triggers keeps its own profile (section 4) |

---

## 0. Decisions (the questions that triggered this card)

| Case | Route | Why |
|---|---|---|
| **PR-PKS** called by FunBGCeX | **Not Tier A.** `B_HOMOLOGY` | Fungal PKS are iterative: one set of domains is reused across cycles. Chain length, reduction level and methylation per cycle ("programming") cannot be read from domain architecture. A rule-based assembler would have to be told the programming, and nothing can supply it from sequence alone |
| **PKS-NRPS hybrid** called by antiSMASH | **Not Tier A as a whole.** `B_HOMOLOGY` for the polyketide part, plus `A_PARTIAL` for the NRPS module | A fused fungal PKS-NRPS pairs an iterative PKS with a single NRPS module. The amino-acid building block is predictable. The polyketide chain is not |
| antiSMASH `T1PKS` / `T1PKS+NRPS` label, taken alone | Undecidable. Route by architecture | The label is the same for modular (bacterial-style) and iterative (fungal) systems. See rule R2 |
| Multi-module, collinear NRPS | **Tier A** if the gate in section 5 passes | The collinearity rule holds, and A-domain prediction is the only uncertain input |

**Tier A in fungi is a narrow set.** It is the peptide backbone of multi-module, collinear NRPS, plus conditional partials (NRPS-like, fungal RiPP). Most fungal polyketide, terpene and meroterpenoid loci route to Tier B. That reflects the biochemistry and is not a tooling gap. Tier B still produces outputs (class, homology analog, ranked known compounds). It never produces a "predicted SMILES".

---

## 1. Vocabulary and a naming collision to avoid

The pack already uses **T1-T5 for evidence tiers** (e.g., A00 tiers antiSMASH TFBS output as T5, A03 is "the only T1 path"). "Tier A/B" here means something different: how predictable a product is. Use "Tier A/B" in prose for the PI, but in code, config and schemas use `structure_route` with these values:

| Route (code) | Tier (prose) | Meaning |
|---|---|---|
| `A_ASSEMBLE` | A | Assemble a backbone structure from module architecture and building-block predictions |
| `A_PARTIAL` | A-partial | Report building blocks only (substrates, core peptide). No assembled SMILES |
| `B_HOMOLOGY` | B | No de novo SMILES. Offer a labelled analog from a characterized homolog if one passes thresholds |
| `B_CLASS` | B-class | Class-level only (e.g., terpene scaffold class). Analog if one passes thresholds |
| `REVIEW` | review | Evidence is missing, tools disagree, or the system is unexpected. Needs a human |
| `SKIP` | skip | Out of scope for structure prediction. Class-level and BGC-level tools only |

---

## 2. Rules

- **R1. Route per core enzyme, then roll up to the locus** (section 7). A locus label is not enough: one locus can hold an NRPS and an HR-PKS.
- **R2. Architecture decides. Labels only nominate.** Tool labels give candidates and provenance. They can never move a core toward `A_ASSEMBLE`. Only the architecture gate in section 5 can.
- **R3. Conservative default.** Missing evidence, failed integrity check, contig-edge truncation or tool disagreement gives `REVIEW` or Tier B. Never A.
- **R4. The catalog is immutable.** Routing never edits `bgc_type` or boundaries (rule N2). Routes live in Step 3 outputs only. CoreFinder and BGC-MAC product classes are Step 2 votes and cannot set a route. They can only raise a conflict (G6).
- **R5. No new tool execution to compute a route** (rule N1). Consume what Steps 1 and 2 already produced: harvested antiSMASH domains (A00), InterProScan (A01), A-domain predictions (B04), catalytic integrity (B05), characterized-reference hits (A03), CoreFinder roles (A13).
- **R6. Identifiers.** Follow the input files' identifiers (locus_tag, protein_id) end to end. Annotate each protein once, even when several miners found it.
- **R7. Wrapper rule.** Call the real tools (RAIChU, DeepSeMS, etc.) through their real interfaces. Never reimplement their logic to fill a gap.
- **R8. antiSMASH runs with `--hmmdetection-strictness relaxed`**, so some `NRPS-like`/`PKS-like` calls will be weak. This is another reason for the integrity gate (G2).

---

## 3. Canonical core-enzyme classes and label normalization

Normalize every miner's label into one canonical class per core enzyme, and keep the original labels as provenance.

| Canonical class | antiSMASH 8 rule(s) | FunBGCeX / FunBGCs | Other signals |
|---|---|---|---|
| `NRPS_MODULAR` | `NRPS` (architecture-confirmed) | NRPS | CoreFinder/BGC-MAC "NRP" (vote only) |
| `NRPS_ITERATIVE` | `NRPS` (flagged by homology, G3) | NRPS | A03 hit to an iterative family |
| `NRPS_LIKE` | `NRPS-like` | NRPS-like, if emitted | |
| `PKS_HR` / `PKS_PR` / `PKS_NR` | `T1PKS` (refined by architecture) | HR-PKS / PR-PKS / NR-PKS | CoreFinder/BGC-MAC "Polyketide" (vote only) |
| `PKS_T1_UNRESOLVED` | `T1PKS` | | |
| `PKS_NRPS_FUSED` | `T1PKS` + `NRPS` hits on the same protein | PKS-NRPS | |
| `PKS_NRPS_MODULAR` | same, with several KS modules and several C-A-T modules in collinear order | | rare in fungi |
| `PKS_T3` | `T3PKS` | | |
| `PKS_BACTERIAL_TYPE` | `T2PKS`, `transAT-PKS`, `HR-T2PKS` | | |
| `TERPENE_SYNTHASE` | `terpene` | terpene cyclase families (e.g., Pyr4-family) | |
| `INDOLE_DMATS` | `indole` | DMATS | |
| `RIPP_FUNGAL` | `fungal-RiPP` (and `RiPP-like` in a fungal genome) | | precursor ORF evidence |
| `ICS` | `isocyanide` | | Fungal_ICSBGCs anchor |
| `NO_CORE` | none | `--no_core` hits | SMIPS-anchor-only loci |
| `OTHER` | everything else | | |

Notes for implementation:

- **Do not hand-type the antiSMASH list.** Enumerate rule names from the locked antiSMASH 8.x install (`--help-showall` / region JSON) and fail the build on any rule missing from this table. Unknown rules default to `REVIEW`.
- **FunBGCeX output schema is unverified.** The README documents `allBGCs.csv` and the `all_clusters/` GenBank files but not the CSV columns. Read the real columns before writing the mapping. Do not assume a "PR-PKS" column exists.
- **f-BGM** reports seven core-enzyme families. Their names were not verified here. Map them after reading its output spec.
- CoreFinder and BGC-MAC emit product classes (Alkaloid, NRP, Polyketide, RiPP, Saccharide, Terpene, Other). Those do not distinguish modular from iterative. Use them for conflict checks only.

---

## 4. Routing matrix

| Canonical class | Route | Gate / condition | Runs | Does not run |
|---|---|---|---|---|
| `NRPS_MODULAR` | `A_ASSEMBLE` | Gate G1-G6 (section 5) passes | Ingest A-domain predictions (PARAS/PARASECT, MASPR, via exports); **RAIChU** assembly (default); DeepSeMS and PRISM 4 as second opinions (additional); BGC-MAP ranking | Final-structure claims. Tailoring is not modelled by default, so set `tailoring_modelled=false` |
| `NRPS_MODULAR`, gate fails | `REVIEW` (or `B_CLASS` if the cause is G3) | Any gate failure | Ingest only | RAIChU |
| `NRPS_ITERATIVE` | `B_HOMOLOGY` | Homology to an iterative family (enniatin/beauvericin-type cyclooligomer depsipeptide synthetases, ferrichrome-type siderophore synthetases) | Analog transfer; BGC-MAP ranking | RAIChU (module order is not collinear) |
| `NRPS_LIKE` | `A_PARTIAL` | Single module | Substrate prediction, `low_confidence` flag | Assembly. These enzymes may activate non-amino-acid substrates (e.g., keto or aryl acids) outside what the predictors were trained on |
| `PKS_HR`, `PKS_PR`, `PKS_NR` | `B_HOMOLOGY` | none | Analog transfer; BGC-MAP ranking; antiSMASH core-structure ingested as `hint_smiles` only | RAIChU (programming unresolved) |
| `PKS_T1_UNRESOLVED` | `B_HOMOLOGY` | Try to resolve HR/PR/NR first | same | same |
| `PKS_NRPS_FUSED` | `B_HOMOLOGY` for the PKS part, `A_PARTIAL` for the NRPS module | none | A-domain substrate for the single NRPS module; release-domain type recorded; analog transfer | RAIChU on the whole protein |
| `PKS_NRPS_MODULAR` | `REVIEW` | Needs manual confirmation. Could be misannotation or a bacterial-origin cluster | Ingest only | RAIChU, until a curator promotes it to `NRPS_MODULAR`-style handling |
| `PKS_T3` | `B_HOMOLOGY` | none | Analog transfer | RAIChU |
| `PKS_BACTERIAL_TYPE` | `REVIEW` | Not expected as a fungal core enzyme (transATor is already excluded on this basis). Check for false positive, contamination or HGT | Ingest only | All assembly |
| `TERPENE_SYNTHASE` | `B_CLASS` | none | Scaffold class from the antiSMASH terpene module (as hint) and from homology; analog transfer if the homolog passes thresholds | De novo cyclization prediction (no tool does it) |
| `INDOLE_DMATS` | scaffold from the NRPS core if present (`NRPS_*` routing), else `B_CLASS` | Always set `tailoring_modelled=false` | | Final-structure claims |
| `RIPP_FUNGAL` | `A_PARTIAL` | Precursor ORF found | Core-peptide candidates only | SMILES, unless the family is in a curated table of fungal RiPP chemistries. RiPPMiner misclassifies fungal precursors, so it must not decide the class |
| `ICS` | `B_CLASS` | none | Class label; ICS dataset comparison | Assembly |
| `NO_CORE` | `SKIP` | none | BGC-level class and bioactivity tools | Everything compound-level |
| `OTHER` / unknown rule | `REVIEW` | default | Ingest only | Assembly |

Why `PKS_HR/PR/NR` are never `A_ASSEMBLE`, with documented exceptions. Fungal PKS products are "in all cases found to date" from iterative type I PKS for the complex reduced class (lovastatin, T-toxin, fumonisin, squalestatin), and the tenellin HR-PKS needs a trans-acting ER for activity. Rare non-iterative fungal PKS exist (the lovastatin diketide synthase performs a single round). Because the exception cannot be recognized from sequence alone, the rule is a conservative default and not a biological absolute. Document it as such.

Run-profile proposal (confirm against the pack's rules): routing logic `default`; RAIChU `default`; DeepSeMS `additional` (trained on marine metagenomes, no fungal validation); PRISM 4 `additional` (bacterial-dominant validation).

---

## 5. Gate for `NRPS_MODULAR` to `A_ASSEMBLE`

All of G1-G6 must pass. Record a reason code for each failure.

- **G1. Modules.** At least 2 complete elongation modules (C-A-T), ordered consistently with protein domain order (single protein) or gene order (several proteins).
- **G2. Integrity.** The B05 catalytic-integrity result passes for every domain the model uses (A, T, C). Failure gives `REVIEW`.
- **G3. No iterative signature.** No hit above the configured threshold to a curated iterative NRPS family (enniatin/beauvericin-type, ferrichrome-type), and module count is consistent with the nearest characterized homolog when one exists. With no homolog, pass but set `iterative_risk=unknown`.
- **G4. Complete.** The region is not truncated by a contig edge (use the catalog or antiSMASH edge flag).
- **G5. Substrates.** Every A domain has at least one predictor output with a confidence value. Where predictors disagree, keep top-k alternatives and enumerate assemblies up to a configurable cap (placeholder: 8). Above the cap, emit top-1 plus a `combinatorial_cap_exceeded` flag.
- **G6. No class conflict.** CoreFinder/BGC-MAC product-class votes do not contradict the architecture (e.g., a "Polyketide" vote on a locus whose only core is `NRPS_MODULAR` gives `REVIEW`).

Evidence base for the substrate inputs (use these numbers in the docs, do not oversell):

- PARAS/PARASECT were trained on A domains in which fungal domains were underrepresented (252 fungal vs 2,900 bacterial before 494 fungal domains were added from MIBiG).
- MASPR reports top-5 out-of-distribution accuracy of 63.1% in its bacteria-to-fungi benchmark. Treat predictions as ranked candidates, never as a single answer.
- RAIChU's published validation (100% drawing correctness on 5,000 random PKS/NRPS systems and on MIBiG) is **drawing correctness, not product-prediction accuracy**. The accuracy of a Tier A structure is bounded by the A-domain predictors, not by RAIChU.

---

## 6. Tier B and A_PARTIAL handling

**Analog transfer (`B_HOMOLOGY`, `B_CLASS`).**

- Take hits from the A03 characterized-reference search. Do not re-run the search (N1). Confirm whether FunBGCs is part of A03's reference set, in addition to the MIBiG protein set.
- If a hit passes thresholds, export the reference's product as `structure_source=homology_transfer`, with the reference ID, `analog_identity` and `analog_coverage`. Starting values (identity 60%, coverage 80%) are **placeholders, not literature-derived**. Calibrate them on the leakage-free benchmark (V01).
- An analog is never counted as a prediction in any summary statistic.

**antiSMASH core-structure output.** antiSMASH derives its "predicted core structure" from detected modules of modular PKS/NRPS. For iterative PKS, ingest it into a separate `hint_smiles` column with `collinearity_assumed=true`. Never put it in the `smiles` column that Steps 4-5 read.

**BGC-MAP as the Tier B fallback.** BGC-MAP ranks candidate compounds you supply (MIBiG, the NPAtlas fungal subset, DeepSeMS output). For Tier B loci without an analog, it gives a dereplication ranking. Export it as a ranking, never as a structure. Its training is MIBiG-based (bacteria-dominant), so rankings are hypotheses.

**Downstream consequences.**

- Steps 4-5 compound-level tools (NPClassifier, ClassyFire, ADMET, Chemprop) run only on rows with a non-empty `smiles`. Propagate `structure_source` to every downstream table.
- BGC-level tools (CHAMOIS, BGC-MAC, the fungal-adapted bioactivity model, the FunBGCeX `sre`/`human` signals) run for every route except `SKIP`, with no dependence on a structure.

---

## 7. Locus roll-up

1. Scaffold-forming cores are PKS, NRPS, terpene synthase, ICS and RiPP precursor. Tailoring cores are P450, DMATS, FMO, methyltransferases and similar, identified from CoreFinder gene roles and antiSMASH gene kinds. Tailoring cores are excluded from the roll-up.
2. If every scaffold-forming core is `A_ASSEMBLE`, the locus is `A_ASSEMBLE`.
3. If any scaffold-forming core is `B_*`, the locus takes the worst `B_*` route. `A_PARTIAL` cores add building-block evidence but never raise the locus.
4. If any scaffold-forming core is `REVIEW`, the locus is `REVIEW`.
5. Always export the per-core routes alongside the locus route (`mixed_locus=true` when they differ).

Examples: separate HR-PKS plus NRPS genes in one locus give `B_HOMOLOGY` with an `A_PARTIAL` contribution from the NRPS. An NRPS plus DMATS plus P450 locus gives `A_ASSEMBLE` for the backbone with `tailoring_modelled=false`.

---

## 8. Data contract

**Step 2 must export (owner: BGC Annotation, "owns meaning"; extend I02, do not let Step 3 read evidence tables, per N5).** Per core gene, keyed by input identifiers and Step 1 `bgc_id`:

- `core_class` (canonical), `source_labels` (list of tool:label)
- `domain_architecture` (ordered, with coordinates), `n_ks_modules`, `n_cat_modules`, `has_sat`, `has_pt`, `release_domain`
- `integrity_flag` (from B05), `iterative_risk`, `analog_hits` (from A03)

Decision for the PI: B04 (core-enzyme deep) is an *additional* profile, but routing needs these fields in the *default* profile. Either add a default-profile card that computes `core_class` and architecture, or move the minimal architecture classifier into an existing default card. Do not duplicate the work in Step 3.

**Step 3 writes** (per core and per locus): `structure_route`, `route_reasons[]` (reason codes), `structure_source` (`assembled` | `homology_transfer` | `tool_hint` | `none`), `smiles`, `hint_smiles`, `tailoring_modelled`, `iterative_risk`, `mixed_locus`.

Check the existing I02 schema first and add fields without breaking current consumers.

---

## 9. Pipeline-rule compliance checklist

- N1: no recomputation. Routing reads exports only.
- N2: catalog unchanged. Add a test that hashes the catalog before and after.
- N3/N5: architecture and meaning come from Step 2 exports. Step 3 applies policy.
- N4: antiSMASH is not re-run.
- N6: extend `tests/pipeline/test_step_overlap.py` so any new tool-by-function overlap fails.
- Tool versions are the latest, locked, recorded in the run manifest.

---

## 10. Tests (acceptance criteria)

Use real curated entries as fixtures (take sequences from FunBGCs or MIBiG and confirm each entry's metadata before use):

| Fixture | Expected route |
|---|---|
| Lovastatin HR-PKS (LovB-type) | `B_HOMOLOGY` |
| A fungal NR-PKS (SAT-KS-AT-PT-ACP-TE) | `B_HOMOLOGY` |
| 6-MSAS-type PR-PKS | `B_HOMOLOGY` |
| Tenellin-type fused PKS-NRPS | `B_HOMOLOGY` + `A_PARTIAL` on the NRPS module |
| Multi-module collinear NRPS (e.g., ACV-synthetase type) | `A_ASSEMBLE` |
| Enniatin/beauvericin-type synthetase | `B_HOMOLOGY` (G3) |
| antiSMASH `T1PKS+NRPS` region whose PKS and NRPS are separate genes | per-core routes, locus `B_HOMOLOGY`, `mixed_locus=true` |
| A core failing B05 integrity | `REVIEW`, never `A_ASSEMBLE` |
| NRPS core plus CoreFinder "Polyketide" vote | `REVIEW` (G6) |
| An antiSMASH rule absent from the table | `REVIEW` plus a build warning |

Property tests: routing is deterministic and idempotent. No core reaches `A_ASSEMBLE` without passing G1-G6. `smiles` is empty whenever `structure_source` is `tool_hint` or `none`. The same protein found by several miners yields exactly one routed record.

Add a test that fails if any wrapper contains its own prediction logic instead of calling the real tool (the starfish failure mode).

---

## 11. Verify before implementing (do not assume)

1. Real columns in FunBGCeX `allBGCs.csv`. Whether PKS subclass labels are emitted at all. Note that `--no_core` is documented as under development and limited to the `target` and `pfam` modes.
2. How RAIChU consumes antiSMASH output, how it represents fungal NRPS features (N-methylation, epimerization, C-terminal cyclizing condensation domain), and which tailoring reactions it supports. Its RiPP support may not cover fungal families.
3. Whether PARAS/PARASECT can run locally (the project currently reaches MASPR and similar services through remote APIs, which conflicts with the offline-runtime rule for HPC).
4. DeepSeMS input requirements and licence.
5. Whether FunBGCs is in A03's reference set.
6. The names of f-BGM's seven core-enzyme families.
7. The card template and numbering in the pack, so this file can be reformatted to match.
