# Development plan from 2026-10-27

> **Superseded on 2026-11-04 by [`open_cards_2026-11-04.md`](open_cards_2026-11-04.md)** (board decision 77), which orders every open card after the board review of that day. The text below is the state of 2026-10-28.

Written 2026-10-23 against `main` `d869e892` (merge round 10). It compiles **every open card and open item** of the board with the
cards of the scientific assessment of 2026-10-23 (`audit_2026-10-23/`), in one priority order: confirmed bugs first, then the
scientific inconsistencies that change results, then the essential features, then reproducibility, then the web backlog.

## How this list was made

- **Task files:** `grep -m1 '^\*\*Status:\*\*' docs/remediation/tasks/T*.md`. 34 cards are `todo` or `part done`; every other card
  with a status line is `done`.
- **Board index:** the index in `README.md` holds the status of T00–T185, whose task files have no status line. Every one of them
  is `done`, `dropped`, `removed` or `superseded`. T113, T126 and T130–T132 say `decided`: they were decision cards, applied by later
  cards.
- **The orchestrator's notes:** questions and findings that never became a card, listed in §5.
- **The audit:** `audit_2026-10-23/scientific_assessment_report.md`, `INDEX_audit_cards.md` and `T453`.
  - The audit's card numbers T437–T453 are free on the board (T437 and T435 were reserved this week and not used) and are kept as
    the audit gave them.
  - T454 and T455 are named here for the chemistry findings the report points at but did not write as cards.
- **Not in the repository:** the audit's detailed card texts for T437–T441 and its two specs (A: curated gene-annotation retrieval;
  B: curated BGC product retrieval) are artifacts in Claude Science. **Download them into `docs/remediation/audit_2026-10-23/`
  before those cards start.** Every other audit card is written from the report's §3 and §8, which give the evidence, the code lines
  and the recommendation; its first step is to write its task file from that section.

## Time estimates

The estimates are agent wall-clock on this Mac at the pace measured this week with sonnet agents:

| Effort | Wall-clock |
| --- | --- |
| XS | 15 min |
| S | 30–60 min |
| M | 1–2 h |
| L | 3–6 h (often split into 2 cards) |
| XL | 1–2 days with calibration |

Add about 45 min for each merge round: dry-run merge, gates, conflicts.

Compute for the held-out genomes is separate machine time. A full five-step run takes 3–5 h per genome here: InterProScan
1–1.5 h, eggNOG about 40 min, f-BGM about 40 min.

## 0. Before the first card (Tuesday morning, about 1 h, mostly your answers)

**Update 2026-10-23:** Claude Science answered every Phase 0 question. The answers are digested in §7 below; the full text goes in `audit_2026-10-23/phase0_answers.md`. Each answer is a **recommendation until you confirm it**. §7 lists what still needs your yes. Decision 55 (BGC-MAC retired from the web, opt-in on CLI and Snakemake) is already yours and is card T455.

**Update 2026-10-28:** you answered every `[you]` item of §7 (decision 56; BGC-MAP stays with its caveat stated, the T443 rules are provisional, the web shows the tier codes as they are). The `[PI]` items stay open. PR #333 is merged.

1. **Merge this PR.** It holds this plan, the audit material and decision 54.
2. **Download the Claude Science artifacts** T437–T441 and specs A/B into `docs/remediation/audit_2026-10-23/`.
3. **Answer the decisions that block the order below.** Each comes with a recommendation in its card or in the report.
   - **T443:** how the core extent is defined: k detector *types*, or the FunBGCeX/CASSIS extent around the core genes; the split
     rule; which genomes calibrate it.
   - **T438 (D-A1, D-A2):** may an own-species record give E1 without a catalytic rule? EC depth by identity.
   - **T440 (D-B1):** does `mibig_chemical_class` follow S1/S2 donors instead of the KnownClusterBlast top hit?
   - **T446:** f-BGM absolute threshold or quantile, and on which held-out genomes.
   - **T453:** the floor for a calibrated score (proposed 0.60). This settles the parked PARAS questions: PARAS's rank among the
     predictors, and a floor for its top-5 alternatives.
   - **Held-out genomes for calibration:** *A. nidulans* FGSC A4, *A. niger*, *P. rubens* Wisconsin 54-1255, plus one
     non-Eurotiomycete. The accessions are pinned in T441.
   - **PI:** T348, the class-map review, still gates T282. T386 (cd12148 as PF04082) is the PI's.

## 0b. Annotation pack 2026-10-28 (decision 58: in front of every other open card)

The pack is `annotation_pack_2026-10-28/README.md`: decisions U1–U8, measurements, a draft Methods text with verified references, and the relation to the existing board. Its task files are in `tasks/`. Ids T468–T470, T472 and T473 of the pack were renumbered T489–T493. **Next free id: T494.** About 45 agent-hours; the EC deliverable is T474 and the naming deliverable is T476.

| # | Card | What | Lane | Effort |
| --- | --- | --- | --- | --- |
| 1 | T477 | MEROPS non-peptidase homologues (X.9nn) are not peptidases; S10 an E2 source | Bugs | M |
| 2 | T478 | eggNOG 7 COG 'S' means "no COG assigned" and informs no level | Bugs | S |
| 3 | T489 | ExPASy ENZYME pinned, EC normaliser, IUBMB accepted names | EC | S–M |
| 4 | T490 | Swiss-Prot Fungi build: per-EC evidence codes and KEGG cross-references | EC | M |
| 5 | T471 | HIT-EC v2.0.0 EC-predictor annotator, default-on (supersedes T286's ML slot in part) | EC | L |
| 6 | T492 | KofamScan annotator (KO-specific adaptive thresholds) | EC | M |
| 7 | T493 | KO specificity flags R1–R4, KO support S1/S2, a corroborated P4 | EC | M |
| 8 | T474 | EC consensus across method families (P17) | EC | L |
| 9 | T475 | Gene product: an informative input product is kept; FunSuite names only the rest | Naming | M |
| 10 | T476 | Predicted product names (P18): ENZYME first, then a ranked ladder | Naming | L |
| 11 | T491 | MIBiG 5.0rc1 fungal reference set for `reference_homology` | MIBiG | L |
| 12 | T479 | KnownClusterBlast analogue eligibility and one-to-one similarity (from T444) | MIBiG | M |
| 13 | T480 | BGC-level similarity to MIBiG 5.0rc1 fungal entries | MIBiG | M |
| 14 | T481 | Localisation: partial-sequence flag, classical secretion, ER retention, GPI proxy | Localisation | M |
| 15 | T482 | DeepTMHMM2 memory pre-flight, emulation record, full-length check; SignalP mode | Localisation | S–M |
| 16 | T483 | GO hygiene and over-propagation tags | Orthology | M |
| 17 | T485 | Transporters: subject coverage, a capped call without TM source, class 9 putative | Families | M |
| 18 | T484 | TF and fused-gene-model review flags (no level change) | Families | M |
| 19 | T486 | PF00135 carboxylesterase triad rule | Families | M |
| 20 | T487 | Exact DIAMOND pin for reference homology, eggNOG seed identity, DIAMOND 2.1.24 exception. **Done except the env-file pin**: the pre-flight of `refhits`, `merops`, `tcdb` and `tf_known_regulators` fails when the runtime DIAMOND is not the one that built their databases, the eggNOG summary reports the seed identity beside every KEGG-ortholog and P4 statistic and records the 2.1.24 exception; `workflow/envs/mibig_blast.yaml` `diamond>=2.1.21` -> `diamond==2.2.8` waits for T450 (its row below lists it) | Provenance | S |
| 21 | T488 | Low-severity bundle | Provenance | M |

**Lanes:**
- Bugs: T477, T478.
- EC: T489 → T490 → T471 → T492 → T493 → T474.
- Naming: T475 (any time), then T476 after T474.
- MIBiG: T491 → T480; T479 independent.
- Localisation: T481, T482.
- Rest: T483, T485, T484, T486 (after T477), T487 (with T450), T488.

**Hot spots:**
- `reconcile.py` / `annotation_policies.yaml`: stack in the order T477 → T478 → T489 → T493 → T474 → T475 → T476 → T485 → T484 → T480. Each bumps the policy version.
- `setup_tools.py`: T489, T490, T491, T471, T492, T483.
- `refhits_db.py`: T490 → T491 → T487.
- `consolidation/models.py`: T474, T475, T480, T481.

## 1. Confirmed bugs (essential, small, they make everything after them measurable): about 5–6 h

| # | Card | What | Audit | Effort |
| --- | --- | --- | --- | --- |
| 1 | **T442** | One shared parser for antiSMASH `Orig. start/end` that strips `<`/`>` and records the fuzzy flag. It is called by `chemical_structure`, `routing_evidence` and `bigscape`. An unparseable comment is an error, not origin 0. Regression on `NC_007199.1.region004` (`<2273972`). 16 of 43 Af293 regions and 8 of the 21 characterised clusters are affected, gliotoxin included. **Acceptance includes re-running Chemical Structure on Af293 and diffing `structure_routes.tsv`, with the diff reviewed in the PR** (Claude Science: missing issue 5). | C01 | M |
| 2 | **T447** | Annotators are not detectors. CoreFinder, BiG-SCAPE and the MIBiG search are left out of `tool_count` and the tier. The TSV shows `tool_count` = JSON + 1 in 53 of 53 rows. | C10 | S |
| 3 | **T449** | The multi-argument `importlib.resources` `joinpath` fails on Python 3.10/3.11. Add a CI matrix on the declared minimum. Make the unit tier hermetic (it writes `~/.funsuite`). Add an **Af293 scientific regression test**: coordinates, tool counts, the BGC_050 split, the gliotoxin label. Every later card measures itself against it. | C16, C17 | M |
| 4 | **T452** | Each step has a status level, `complete`, `degraded` or `failed`, in the log, the report and the web. REST-service results are labelled non-reproducible. ClassyFire classified 0 of 4 and the step still said "successful". Folds in the Progress ClassyFire card that omits the recorded message (T429 finding). | C19 | M |

## 2. Scientific inconsistencies that change results (essential): about 25–30 h

Order matters. T443 changes every gene set downstream, so the evidence cards come after it, or rebase on it.

| # | Card | What | Audit | Effort |
| --- | --- | --- | --- | --- |
| 5 | **T443** *(decision first)* | Each consensus BGC gets two nested extents: a **core** and the **envelope** (today's union). A component with more than one independent core anchor is split (fumagillin + pseurotin + fumitremorgin in BGC_050). Tiers are by evidence *type*, not tool count; per-gene support is reported. CASSIS and FunBGCeX borders feed the core. Calibrated on held-out genomes. Also fixes CHEM-03: gliotoxin is demoted to class-only by a swept-in terpene synthase. | C02, C11, C21 | XL, split along Claude Science's seam: **a.** per-gene support vector, envelope unchanged (no behaviour change); **b.** core extent and the routing switch (Steps 3–5 read the core); **c.** splitting; **d.** evidence tiers. Context-dependent DMATS role (Q9.5) goes with b. |
| 6 | **T445** | Swiss-Prot experimental evidence is read per sentence. ECO:0000269 on an activity sentence, or on CATALYTIC ACTIVITY or EC, gives E1. Cluster-membership-only evidence is an E3 qualifier. 27 of 44 such E1s are membership-only today. | C05 | M |
| 7 | **T438** *(decision D-A1/D-A2)* | Transfer reliability is separated from catalytic integrity: only `degraded`/`truncated` blocks E1. 169 candidates are blocked today, gliP at 100% among them. EC depth scales with identity: 3 digits at 0.40–0.50, 4 digits at 0.60 or more. | C06, C09 | M |
| 8 | **T437** | Every reference hit gets a taxon tier and a transfer relation (same strain, same species, genus …) from a pinned taxdump and a synonym table. E-levels are reported with and without same-species donors. 43 of 72 E1s rest on *A. fumigatus* references. | C03 | L |
| 9 | **T444** | MIBiG / KnownClusterBlast hits record:<ul><li>`self_match` / `conspecific_match`</li><li>the KCB `data_version` per hit</li><li>size- and coverage-aware metrics (a 2-gene sesterfisherol entry scores "100%" on the 37-gene gliotoxin region)</li></ul>"No hit" is never read as novel. Also: the translation fallback uses `/codon_start` and `/transl_table`, and the MIBiG search's per-BGC status is recorded (T431's gap). Track MIBiG 5.0. | C03, C04, C23 | L |
| 10 | **T453** | Confidence-aware, fungus-aware substrate selection. Every call gets `score_type`, and constants and probabilities are never compared. A calibrated score above a floor wins among drawable calls. `selection_basis` and `implausible_for_taxon` are recorded. FmqA should resolve to anthranilate. **Also:** two fields, `substrate_called` and `substrate_drawn` (a data-model change: missing issue 6); for fungal genomes the order is PARAS, antiSMASH, Stachelhaus-NN, MASPR; PARAS is default-on (`--no-paras`); PARAS alternatives below a vote fraction of 0.05 are dropped, top 3 kept; the `implausible_for_taxon` flag comes from the pinned references (a review marker, never a veto). | C25, C29 (CHEM-01/02) | M |
| 11 | **T454** *(named here)* | "complete" means only "no wildcard atom". Per Claude Science Q9.2: `structure_completeness.status` becomes `wildcard_status` (`no_wildcards` / `has_wildcards`), and a new `structure_scope` (`core_scaffold` / `tailored_product`) is carried into every derived record. A structure without tailoring is labelled a **core scaffold** (`tailoring_modelled` is false for all 53), and the label reaches NPClassifier, BGC-MAP and ADMET-AI. A class-only locus still harvests its A-domain evidence (gliP: 0 domains harvested today). | CHEM-06, CHEM-04 | S–M |
| 12 | **T455** *(decided: decision 55; task file written)* | **BGC-MAC retired from the web**: the web job no longer runs it, and every component, column, card and text about it leaves the frontend. It becomes **opt-in on the CLI and in Snakemake**, with its measured correctness stated (6 of 21 on Af293, probability not informative, trained on MIBiG 4.0), and it never sets a class. Independent of T443, so it can start in Phase 1. BGC-MAP is outside the decision: ask on 2026-10-27. | CHEM-05 | M |

## 3. Reproducibility (essential / strongly recommended): about 12–15 h plus one `funsuite setup` rebuild

| # | Card | What | Audit | Effort |
| --- | --- | --- | --- | --- |
| 13 | **T448** | A per-sample run manifest: input sha256, FunSuite commit, effective parameters, which tools a CLI or Snakemake run asked for (T431's gap), tool and database versions, resolved envs. Content-addressed reuse: the cache key is a hash of input, parameters, versions and commit. The annotator key is static `0.1.0` today. | C13, C14 | L |
| 14 | **T450** | Locked environments: Snakemake `.pin.txt`, strict conda-forge/bioconda, a versioned env for the core rules, a `runtime` resource taken from measured times. **Do it in one batch:** any env-file change renames Snakemake's envs and forces `funsuite setup` on every host. **Env-file changes already owed to this batch (make them in the same commit, so the one rebuild covers them):** (1) **T487**: `workflow/envs/mibig_blast.yaml`, `diamond>=2.1.21` -> `diamond==2.2.8`, and the header comment that says "diamond >= 2.1.21 is the bound the root environment…" (lines 4-9) to say the exact pin and why (the DIAMOND databases of `refhits`, `merops`, `tcdb` and `tf_known_regulators` are searched only by the DIAMOND that built them); the code is done: their pre-flight (`diamond_build_problem`, `mibig_blast.py`) refuses a runtime DIAMOND that differs from the manifest's `diamond_version`, so a host whose env is rebuilt with 2.2.8 and whose databases were built with another DIAMOND fails the pre-flight until `funsuite setup` builds the four again (about 112 MB downloaded for `refhits`); this host already has 2.2.8 everywhere, so nothing rebuilds here; (2) **T488's deferred C11**: the comment of `workflow/envs/deeploc2.yaml` on the `setuptools` / `pkg_resources` boundary (setuptools 80.9.0 and 81.0.0 ship `pkg_resources/__init__.py`, 82.0.0 does not: the boundary is >= 82, not >= 81). Neither changes a pin of the DeepLoc env or the DIAMOND of `funsuite-eggnog` (2.1.24 stays: a recorded exception, `docs/bgc_annotate.md` §18 item 2). | C15, C20 | L |
| 15 | **T446** *(decision)* | f-BGM: an absolute score threshold calibrated on held-out genomes replaces the per-genome 1% quantile (12 of 21 backbones today). Report the fraction of genes selected. | C07 | M + compute |
| 16 | **T451** | BiG-SCAPE: for a single genome, run with MIBiG references or report no `gcf_id`. GCFs are kept for multi-genome cohorts. | C12 | M |

## 4. Essential features: curated retrieval (your feature) and benchmark: about 18 h plus about 15–25 h of compute

| # | Card | What | Effort |
| --- | --- | --- | --- |
| 17 | **T439** | MIBiG entry metadata, retired-but-valid entries (gliotoxin BGC0000361), pinned compound and occurrence tables. | L |
| 18 | **T440** *(decision D-B1)* | A `curated_products` annotator and a `known_structures` field with labels S1–S4. It never overwrites a predicted structure. 9 BGCs reach 100% same-species similarity, and 7 of them have no structure. | L |
| 19 | **T441** | Benchmark hold-out modes: leave-own-species-out and leave-own-genus-out reference sets, plus a validation report. It calibrates T443, T438, T446 and T453. | L + compute |
| 20 | **T282** *(waits for the PI, T348)* | Annotation benchmark, threshold calibration and CI regression. Merge its scope with T441 when it opens. | L |

## 5. Existing board backlog and uncarded items: about 15 h

**Web, decision-free (S each unless marked):**
- **Structure tab and viewer:**
  - **T434** (M): record whether the analog-hit, hint and FunBGCeX lookups ran.
  - **T214:** a long token in the badge widens the page.
  - **T219:** the fullscreen viewer is not modal.
  - **T213:** Tier A constants. *Verify first: T430 probably made it obsolete; close it if so.*
- **Listing pages:**
  - **T436:** BGC Annotate cells.
  - **T418:** the CASSIS island has no accessible name.
  - **T421:** the dialog in a window under 400 px high.
- **Genomic track:**
  - **T208** (M): the tool names take 94 of 244 px at 320 px.
  - **T209:** no touch drag.
- **Chemical-space scatter:**
  - **T210:** the popover is placed from drawing units.
  - **T211:** the ticks stop at 800 Da.
- **Export:**
  - **T223:** interactive scaffolding left in the SVG.
  - **T224:** two variants of the PNG header.

**Web, each needs a yes:**
- **T217:** a long GenBank qualifier gets a blank. Choose the fix.
- **T220, T221** (XS): the locus tag in a gene's name; a squeezed tag.
- **T222:** 11 rays of the focus ring are under 3:1. Accept with a perimeter measure, or change the ring.

**Uncarded, to become one small card each (XS–S):**
- **T456** (web):
  - `Cache-Control: no-cache` on `index.html`. A browser kept the old page after the update of 2026-10-22: "Cannot read properties of undefined (reading 'interproscan_ready')".
  - One rule for where a route to a BGC lands. T351's rows scroll to the top; the Explorer, Dashboard and Discovery links keep the scroll position.
- **T457** (audit, optional):
  - C18: label eggNOG-mapper 3.0.0-beta6 as a pre-release.
  - C22: a context-dependent DMATS role; 89% of genes are E3 and none E4.
  - C24: README citations.
- **Open questions (no card yet):**
  - Should an opt-in PARAS failure record and continue, like Deep-PK (decision 53)? T433 recommends keeping the stop.
  - `--paras-output` is not built.
  - The viewer's "Download SVG" saves the raw RAIChU file.
  - Homology analog "Synthesis Engine: Not run" wording: *verify against T430's tool states first.*

**Blocked on you or the PI, or parked:**
- **T348** (PI) gates T282.
- **T386** (PI).
- **T306:** Phobius needs your licensed copy.
- **T324:** a second gold source: "future work", parked.
- **T330, T337:** decided as built. Verify that only docs remain, then close.
- **T283–T291** (LATER, your go; ConTP T285 "not now").
- **T232:** part (b) was T243, so close it.

**Last:** **T300** (M), the sweep of old step numbers in wording. It touches many files, so run it after every card above has merged.

## 6. Totals and calendar

| Phase | Agent wall-clock | Compute |
| --- | --- | --- |
| 0 Before the first card | 1 h (your answers) | — |
| 1 Confirmed bugs (4 cards) | 5–6 h | — |
| 2 Scientific inconsistencies (8 cards) | 25–30 h | about 3 h for Af293 re-runs |
| 3 Reproducibility (4 cards) | 12–15 h | `funsuite setup` rebuild, 1–2 h |
| 4 Curated retrieval and benchmark (4 cards) | about 18 h | 15–25 h (3–5 held-out genomes) |
| 5 Backlog (about 25 small cards + T300) | about 15 h | — |
| Merge rounds (about 8) | about 6 h | — |
| **Total** | **about 80–90 agent-hours** | **about 20–30 h** |

With 3–4 agents in parallel, that is **about 3 to 4 weeks of calendar time**. This week's usage rate is the real limit, so plan on the order of 2–3 weekly allowances at sonnet rates: this week took the module from T292 to T436.

**Suggested parallel lanes (they touch different files):**
- **Lane A:** T442 → T443 → T455 → T454.
- **Lane B:** T447, T449, T452.
- **Lane C:** T445 → T438 → T437 → T444.
- **Lane D:** T455 (decided, can start first), T453, then the web backlog.
- **New prerequisites from the answers:** T458 (pinned NCBI taxdump) before T437 and T444. T459 (Af293 ground truth in the repository) before T449's regression test. T460 (metric reporting discipline) with T441.
- **Phase 3 (T448, T450):** starts when lanes A–C have merged, because T450 forces a setup rebuild.
- **Phase 4:** after T443, T437 and T444.

## 7. Phase 0 answers (Claude Science, 2026-10-23): digest

Full text: `audit_2026-10-23/phase0_answers.md`. Every Af293 number is in-sample. Af293 is in MIBiG and FunBGCs, and in the training data of f-BGM and BGC-MAC.

`[decided 56]` marked an answer that needed your yes, as Claude Science flagged it. **You decided every one on 2026-10-28 (decision 56):** each now reads `[decided 56]`. The `[PI]` items stay open. The answers without a tag go straight into the card's Decided section.

### New measurements Claude Science made (M1–M12)

| # | Finding |
| --- | --- |
| M1 | f-BGM is trained on FunBGCs (snapshot of 2024-06-22, 735 BGCs) plus MIBiG 3.1 (128 BGCs). |
| M2 | 104 of the 872 FunBGCs entries in FunSuite's pinned release are numbered above FBGC00768, so they post-date that snapshot. |
| M3 | BGC-MAC and BGC-MAP are trained on MIBiG 4.0. |
| M4 | antiSMASH's active-site finder made 53 pairings, all PKS-type and none on an A domain. They are only in `antismash/<sample>.json`, never in the region GenBanks. |
| M5–M6 | Curated material and accessions for the held-out genomes (Q8.1). |
| M7 | Licences: MIBiG CC BY 4.0, MITE CC0, FunBGCs MIT, Swiss-Prot CC BY 4.0, COCONUT CC0, LOTUS CC0. **NPAtlas is CC BY-NC 4.0 from release 2024_09** (CC BY up to 2024_03). |
| M8 | Detector mixes behind the 53 BGCs: FunBGCeX+antiSMASH 21, +f-BGM 16, FunBGCeX alone 10, antiSMASH alone 3, +icsbgc 3. |
| M9 | 17 BGCs have 2 or more core genes; 9 have more than one core class. |
| M10 | BGC-MAC correctness against its top probability: 1/5 below 0.6, 2/10 at 0.6–0.8, 3/6 at 0.8 or above. |
| M11 | 7,099 of the 12,724 experimental Swiss-Prot Fungi entries carry an EC. |
| M12 | No pinned NCBI taxdump exists in the codebase. |

### Q1, T443: extents, splitting and tiers

- **Core extent:** genes with 2 or more distinct detector *types*, plus the tightest cluster prediction that contains a backbone gene (FunBGCeX, else the CASSIS island). Take the union and record `core_basis`. It is applied per contiguous run: a gap of more than 2 unsupported genes starts a new run. The envelope stays today's union. `[decided 56: provisional, the PI may revise]`
- **Detector types:** `rule_hmm` (antiSMASH), `curated_homology` (FunBGCeX), `learned` (f-BGM), `promoter` (CASSIS, `cassis.pl`), `anchor` (icsbgc). CASSIS counts as a type for **boundaries only**; for the tier it is folded into `rule_hmm`, because antiSMASH seeds it. A BGC with only an `anchor` never rises above the lowest tier.
- **What each step reads:** BGC Annotate annotates the **envelope**, with per-gene `in_core` and `support_types`. Steps 3–5 consume the **core**, with a config switch back to the envelope.
- **Split rule:**
  - Split when there are 2 or more independent core anchors separated by a gap of **2 or more genes** that no prediction containing both anchors spans.
  - An anchor is a scaffold-forming core (NRPS, PKS, terpene synthase, ICS, or DMATS when it is the only core) that is not in the same antiSMASH protocluster or FunBGCeX cluster as another anchor. Tailoring cores are never anchors.
  - antiSMASH protoclusters are always candidate split points.
  - It is a hybrid only when one antiSMASH hybrid rule, or one curated donor entry, contains both anchors. `[decided 56: provisional, the PI may revise]`
- **Tiers:**

  | Tier | Rule |
  | --- | --- |
  | `curated_match` | a non-self donor covers the backbone and at least 50% of the donor's genes |
  | `multi_evidence` | 2 or more types |
  | `single_evidence` | 1 type |
  | `anchor_only` | anchor or promoter only |

  `tier_rule_version` is recorded. `[decided 56: the codes as they are]`
- **CASSIS:** it refines the **core only**. Use the prediction antiSMASH kept; otherwise the best `cassis.pl` prediction as upstream's `CassisToClusters.py` reads it; never the widest or the narrowest.
- **Starship captains:** flag them (`starship_captain`), never exclude them by rule. `[decided 56: provisional, the PI may revise]`
- **Calibration:** on the held-out genomes, never Af293, which is the regression fixture. Pass when:
  - core median Jaccard is 0.60 or more;
  - under-extension is 10% or less;
  - no curated cluster is split;
  - there is at most 1 merge per genome;
  - backbone recall loses nothing.

  Report Wilson 95% intervals.
- **Fields:**
  - extents: `core_*`, `envelope_*`, `contig_edge` for both extents;
  - per gene: `gene_support[gene] = {support_types, in_core, core_basis, detectors}`;
  - split: `split_from`, `split_rule_version`;
  - tier: `tier`, `tier_basis`, `tier_rule_version`, `policy_version`;
  - provenance: `anchors[]`, `boundary_sources` with their `method:`, `starship_captain_genes[]`, and `donor_relation` on curated hits.

### Q2, T438: E1 gating and EC depth

- **Integrity and E1:** `not_assessed` does **not** block E1 for any relation. Only `degraded` (and `truncated_model`, see the refinement below) blocks. E1 without a check carries `integrity_checked: false` and the phrase `e1_without_integrity_check`, which the web shows. `[decided 56]`
- **Refinement:** `truncated_model` warns instead of blocking, unless the truncation covers the catalytic position itself. `[decided 56]`
- **EC depth table** (both coverages 0.80 or more). Family-specific rows stay **empty** until T441 and T282 calibrate them. `[decided 56]`

  | Relation | Identity | EC digits |
  | --- | --- | --- |
  | R0 | 0.98 or more | 4 |
  | R1 | 0.80 or more | 4 |
  | R1 | 0.60–0.80 | 3 |
  | R2–R3 | 0.70 or more | 4 |
  | R2–R3 | 0.50–0.70 | 3 |
  | R2–R3 | 0.40–0.50 | 2 |
  | R4 | 0.60 or more | 3 |
  | R4 | 0.40–0.60 | 2 |
  | any | below 0.40 | none |

- **Swiss-Prot activity evidence without a FunSuite class:** first through the EC; second through a PI-signed `resources/refhits/reference_name_to_class.tsv`, seeded from gliK, gliT, ayg1, arp1, tpcI/K/L and helE. The pipeline emits the list of unmapped entries. `[PI owns the table]`
- **antiSMASH active-site finder:** ingested as integrity evidence for PKS-type domains, per domain, read from the **antiSMASH JSON** (`antismash.modules.active_site_finder`), as `method: upstream:antismash-asf@<v>`. The KS "scaffold matched GSSS" line is a separate qualifier. An unrecognised message fails loudly. A domains stay `not_assessed`.

### Q3, T445: claim-level ECO

- **Categories:** `activity` / `pathway_membership` / `phenotype` / `localisation` / `other`. Only `activity` gives E1. Membership and phenotype become E3 qualifiers.
- **What an activity sentence is:** its predicate makes the protein the agent of a chemical transformation or binding, judged from a reviewed verb list. A membership pattern wins unless the protein is the subject of "catalyzes". A hedge **inside** the activity clause gives `activity_hedged`, which supports E2 or E3 only. The patterns are versioned in `resources/refhits/function_sentence_patterns.yaml`. Validate on 150 or more randomly drawn sentences with two annotators; the pass is `activity` precision of 0.90 or more. `[PI: approve the verb and pattern lists]`
- **Transporters:** a direct transport assay. **Regulators:** a DNA-binding or direct-control assay (EMSA, ChIP, reporter). A knockout phenotype is not enough for either.
- **Other sections:** CATALYTIC ACTIVITY with ECO:0000269 is enough. An EC alone is not. A Rhea reference counts only on an experimental CATALYTIC ACTIVITY line.
- **Rollout:** a policy-version bump. Tabulate the movement of the 72 Af293 E1 genes and check 20 of the demotions by hand.

### Q4, T437/T444: taxon relation and MIBiG/KCB

- **Relation tiers:**

  | Tier | Rule |
  | --- | --- |
  | `R0_own_record` | same taxid, identity 0.98 or more, both coverages 0.95 or more |
  | `R1_same_strain` | same taxid or the same assembly/BioSample, which can be a paralogue: AFUA_1G10370 at 0.546 |
  | `R2_same_species` | same species |
  | `R3_same_genus` | same genus |
  | `R4_same_family_order` | same family or order |
  | `R5_other` | anything else |

  Lineages come from a **pinned NCBI taxdump**: new card **T458**, a prerequisite. Synonyms are read from the taxdump's `names.dmp`, plus a small reviewed `taxon_synonyms.tsv` with a reason per row (for example the *P. chrysogenum* → *P. rubens* revision). Record `ref_taxid_source`. MITE and FunBGCs carry no taxid, so they are resolved by name.
- **Defaults:** same-strain and same-species hits **count by default, flagged `non_independent`**. The report shows both numbers, for example "E1: 72 (29 with non-self donors)". Add `--exclude-reference-taxon <taxid>` for benchmarks. `[decided 56]`
- **KCB metrics:** beside antiSMASH's unchanged upstream score, record `ref_genes_total`, `ref_genes_hit/ref_genes_total`, `query_genes_hit/query_genes_in_bgc` and `core_gene_hit`, as `funsuite-heuristic:kcb-coverage`. A hit propagates a class or product only when the backbone is hit, the reference has 3 or more genes, and the query coverage is 0.20 or more (provisional). Otherwise it is `weak_small_reference`.
- **No novelty claim anywhere.** The status is `known_cluster: curated_match | weak_similarity | no_reference_match`, with the wording: "No qualifying match in MIBiG 4.0 or FunBGCs (<release>) … Absence of a match is not evidence of novelty …". `[decided 56]`
- **MIBiG 5.0:** the KnownClusterBlast route waits for antiSMASH's data. MIBiG 5.0 goes into FunSuite's own `refhits` now. Record `kcb_data_version` and `refhits_mibig_release` separately. Retired entries are indexed with their `status` and reason, as `weak_similarity` only. `[decided 56]`
- **Translation:** use the shared `genome_io` translator. It is a consistency fix, not a correctness fix, unless a genome shows a difference.

### Q5, T439/T440: curated products

- **Class precedence:** `known_structure_class` (S1/S2) > backbone rule class > `mibig_chemical_class` (KCB). BGC-MAC is removed from the precedence by decision 55. Both classes are shown when they disagree, with `class_disagreement`. `[decided 56]`
- **Labels:**

  | Label | Rule | Structure |
  | --- | --- | --- |
  | **S1** `same_species_complete` | R0–R2, backbone identity 0.95 or more with coverages 0.90 or more, `ref_found_fraction` 0.90 or more, no missing core gene, donor active | **attaches a structure** as `known_structures` |
  | **S2** `same_genus_complete` | R3, 0.80 or more, 0.80 or more, no missing core gene | **attaches as `analog_of`** |
  | **S3** `related_partial` | 0.50 or more on either measure | name and class only |
  | **S4** `weak` | — | nothing propagated |

  A missing core gene caps the label at S3. Missing tailoring genes are listed with the structure. Nothing is ever written to `predicted_structure_smiles`. The pass is S1 precision of 0.95 or more and S2 of 0.80 or more, under leave-own-species-out. `[decided 56]`
- **Sources:**
  - **primary:** MIBiG compound SMILES (already parsed, only the name kept today), FunBGCs names resolved through PubChem;
  - **corroboration only:** COCONUT and LOTUS (both CC0);
  - **NPAtlas:** opt-in only, or pinned at 2024_03 (CC BY), because of the NC licence. `[decided 56]`
- **Known and predicted structures:** a known structure is profiled **beside** the predicted scaffold, with `structure_origin` on every derived record. An S1 structure becomes the headline chemistry.

### Q6, T446: f-BGM threshold

- **Threshold:** ship `pred_score_threshold = 0.5` (absolute) as a provisional default, with the quantile unset. Upstream has no default either way. Record `selection_rule`, `threshold_value`, `selected_gene_fraction` and `threshold_basis`. `[decided 56]`
- **Calibration:** genome-level hold-out is impossible, because every candidate genome is partly in f-BGM's training data. Stratify every metric into `in_fbgm_training` and `post_snapshot`; the post-snapshot set has about 4 entries in the candidate species. Compare at a matched gene budget per Mb.
- **Per run, record:** the rule, the value, a summary of the score distribution, genes scored and selected, the fraction and per-Mb rate, the commit and model, and the basis.

### Q7, T453: substrate selection

- **`score_type`:** antiSMASH `none` (FunSuite constants), Stachelhaus-NN `match_rank`, MASPR `none`, PARAS `vote_fraction`, PARASECT `interaction_probability`. PARAS's vote fraction is a monotone score, **not** a calibrated probability.
- **Floor:** a provisional 0.60 for PARAS, replaced by T441's precision-against-vote-fraction curve (the lowest bin with precision 0.80 or more). `selection_basis` is recorded. Confidence in 0.60 is low-medium: it separates only 18 domains. `[decided 56]`
- **Order for fungal genomes:** PARAS, antiSMASH, Stachelhaus-NN, MASPR. `substrate_called` and `substrate_drawn` are separate fields.
- **PARAS default-on** for fungal genomes, with `--no-paras`. `[decided 56]`
- **PARAS alternatives:** drop those below a vote fraction of 0.05 and keep the top 3. The full top 5 stays recorded.
- **`implausible_for_taxon`:** derived from the fungal entries of the pinned references (the Stachelhaus table's kingdom column, MIBiG, FunBGCs). It is a review marker, never a veto.
- **PARAS failure:** keep the stop for a driver or env failure. A domain PARAS declines to call is recorded `null` and the run continues.

### Q8, T441: held-out genomes

- **Genomes** (accessions resolved 2026-10-23). `[PI: confirm the list; F. fujikuroi or Alternaria are alternatives]`

  | Species | Strain | Assembly | Taxid |
  | --- | --- | --- | --- |
  | *A. nidulans* | FGSC A4 | GCF_000011425.1 | 227321 |
  | *A. terreus* | NIH2624 | GCF_000149615.1 | 341663 |
  | *P. rubens* | Wisconsin 54-1255 | GCF_028828025.1 | 500485 (strain; 1108849 is the species, T458) |
  | *F. graminearum* | PH-1 | GCF_000240135.3 | 229533 |
  | *B. cinerea* | B05.10 | GCF_000143535.2 | 332648 |

  *A. niger* (GCF_000002855.4) is the reserve.
- **Leakage:**
  - f-BGM: every candidate is partly in its training data.
  - BGC-MAC/MAP: trained on MIBiG 4.0, so no clean evaluation is possible.
  - CoreFinder: assume the same.
  - Reference databases: the hold-out modes remove the leakage.
- **Ground truth:** two classes, `experimentally_bounded` and `literature_gene_set`, never pooled unnamed. Minimum evidence is a primary DOI, a locus-tag mapping and the evidence class. Backbone-only clusters count for recall only. `[PI: sign off each genome's set]`
- **Leave-out runs:** LOSO and LOGO, beside the production numbers. Filter Swiss-Prot Fungi, MIBiG, MITE and FunBGCs, plus their neighbours at 95% identity or more. Do not filter TCDB or MEROPS. Re-search, because the audit's LOSO numbers are provisional.
- **Metrics:** each stage has a statistic and a minimum n; below the minimum, print "not assessed at this depth" (new card **T460**).
- **Reduced calibration profile `calibration_reduced`:**
  - full runs: antiSMASH, FunBGCeX, f-BGM, the consolidation, the KCB search, Chemical Structure routing and its predictors, `reference_homology`, `catalytic_integrity`;
  - off: eggNOG, DeepLoc, SignalP, CUPP, Deep-PK, CHAMOIS.

  That is about 2.5–4 h per genome.

### Q9: secondary decisions

- **Q9.1 BGC-MAC:** Claude Science recommended a secondary opinion with no threshold now. **You decided to retire it from the web and make it opt-in on the CLI and in Snakemake, with its correctness stated (decision 55, T455).**
- **Q9.2 T454:** `wildcard_status` + `structure_scope`, in the words "core scaffold". Scaffolds still go to NPClassifier, BGC-MAP and ADMET-AI, with the label carried. Physicochemical values say "of the predicted core scaffold, not of the final metabolite". `[decided 56]`
- **Q9.3 T451:** a single genome runs BiG-SCAPE with MIBiG references and reports a `reference_family` at cutoff 0.30. `gcf_id` is reserved for cohorts.
- **Q9.4 T452:**

  | Status | Meaning |
  | --- | --- |
  | `complete` | every asked tool returned a result for every eligible item |
  | `degraded` | the output was made, but at least 1 item lacks a result from an asked tool, with counts and reasons |
  | `failed` | no output was made, or a required tool failed |

  A tool you did not ask for is `not_requested`. REST results are labelled in both the report and the web, with a response hash.
- **Q9.5:** the DMATS role depends on context (it goes with T443 b). `[PI]` The E3/E4 split waits until T438 and T445 have landed.

### Premature or to be split (Claude Science)

1. The **0.60 floor** is provisional. T441's curve is a blocking input before it is called a default.
2. **T455 split:** superseded by decision 55. BGC-MAC is retired from the web, so no threshold is needed.
3. **T443:** split a–d as above.
4. **EC table:** the family rows stay empty.
5. **S1/S2 numbers:** provisional, with a recorded version.

### Issues the plan missed, now in it

| # | Issue | Now covered by |
| --- | --- | --- |
| 1 | BGC-MAC/MAP are trained on MIBiG 4.0 | T455, a documented limitation |
| 2 | The active-site finder is only in the JSON | T438 (Q2.5) |
| 3 | No taxdump | **T458**, a prerequisite of T437 and T444 |
| 4 | NPAtlas licence | Phase 0 decision before T439 |
| 5 | Re-run Chemical Structure after T442 | T442 acceptance |
| 6 | `substrate_called` / `substrate_drawn` | T453 |
| 7 | The Af293 ground truth is not versioned | **T459**: put `af293_ground_truth.csv` and its citations in the repository; changes require a PR |
| 8 | Metric reporting discipline | **T460**: below the minimum n, print "not assessed at this depth" |

### New cards (no task files yet)

| Card | What | Effort | Comes before |
| --- | --- | --- | --- |
| T458 | Pinned NCBI taxdump in `funsuite setup` (URL + sha256, a refresh procedure, `names.dmp` synonyms) | M | T437, T444 |
| T459 | The Af293 ground truth versioned in the repository with its citations (the T449 fixture) | S | T449 |
| T460 | Metric reporting discipline in the benchmark reports | S | with T441 |

Next free id: **T461** (then; T494 since the annotation pack of 2026-10-28, §0b).
