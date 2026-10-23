# Development plan from 2026-10-27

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

## 1. Confirmed bugs (essential, small, they make everything after them measurable): about 5–6 h

| # | Card | What | Audit | Effort |
| --- | --- | --- | --- | --- |
| 1 | **T442** | One shared parser for antiSMASH `Orig. start/end` that strips `<`/`>` and records the fuzzy flag. It is called by `chemical_structure`, `routing_evidence` and `bigscape`. An unparseable comment is an error, not origin 0. Regression on `NC_007199.1.region004` (`<2273972`). 16 of 43 Af293 regions and 8 of the 21 characterised clusters are affected, gliotoxin included. | C01 | M |
| 2 | **T447** | Annotators are not detectors. CoreFinder, BiG-SCAPE and the MIBiG search are left out of `tool_count` and the tier. The TSV shows `tool_count` = JSON + 1 in 53 of 53 rows. | C10 | S |
| 3 | **T449** | The multi-argument `importlib.resources` `joinpath` fails on Python 3.10/3.11. Add a CI matrix on the declared minimum. Make the unit tier hermetic (it writes `~/.funsuite`). Add an **Af293 scientific regression test**: coordinates, tool counts, the BGC_050 split, the gliotoxin label. Every later card measures itself against it. | C16, C17 | M |
| 4 | **T452** | Each step has a status level, `complete`, `degraded` or `failed`, in the log, the report and the web. REST-service results are labelled non-reproducible. ClassyFire classified 0 of 4 and the step still said "successful". Folds in the Progress ClassyFire card that omits the recorded message (T429 finding). | C19 | M |

## 2. Scientific inconsistencies that change results (essential): about 25–30 h

Order matters. T443 changes every gene set downstream, so the evidence cards come after it, or rebase on it.

| # | Card | What | Audit | Effort |
| --- | --- | --- | --- | --- |
| 5 | **T443** *(decision first)* | Each consensus BGC gets two nested extents: a **core** and the **envelope** (today's union). A component with more than one independent core anchor is split (fumagillin + pseurotin + fumitremorgin in BGC_050). Tiers are by evidence *type*, not tool count; per-gene support is reported. CASSIS and FunBGCeX borders feed the core. Calibrated on held-out genomes. Also fixes CHEM-03: gliotoxin is demoted to class-only by a swept-in terpene synthase. | C02, C11, C21 | XL (split: a. extents + split, b. tiers, c. calibration) |
| 6 | **T445** | Swiss-Prot experimental evidence is read per sentence. ECO:0000269 on an activity sentence, or on CATALYTIC ACTIVITY or EC, gives E1. Cluster-membership-only evidence is an E3 qualifier. 27 of 44 such E1s are membership-only today. | C05 | M |
| 7 | **T438** *(decision D-A1/D-A2)* | Transfer reliability is separated from catalytic integrity: only `degraded`/`truncated` blocks E1. 169 candidates are blocked today, gliP at 100% among them. EC depth scales with identity: 3 digits at 0.40–0.50, 4 digits at 0.60 or more. | C06, C09 | M |
| 8 | **T437** | Every reference hit gets a taxon tier and a transfer relation (same strain, same species, genus …) from a pinned taxdump and a synonym table. E-levels are reported with and without same-species donors. 43 of 72 E1s rest on *A. fumigatus* references. | C03 | L |
| 9 | **T444** | MIBiG / KnownClusterBlast hits record:<ul><li>`self_match` / `conspecific_match`</li><li>the KCB `data_version` per hit</li><li>size- and coverage-aware metrics (a 2-gene sesterfisherol entry scores "100%" on the 37-gene gliotoxin region)</li></ul>"No hit" is never read as novel. Also: the translation fallback uses `/codon_start` and `/transl_table`, and the MIBiG search's per-BGC status is recorded (T431's gap). Track MIBiG 5.0. | C03, C04, C23 | L |
| 10 | **T453** | Confidence-aware, fungus-aware substrate selection. Every call gets `score_type`, and constants and probabilities are never compared. A calibrated score above a floor wins among drawable calls. `selection_basis` and `implausible_for_taxon` are recorded. FmqA should resolve to anthranilate. | C25, C29 (CHEM-01/02) | M |
| 11 | **T454** *(named here)* | "complete" means only "no wildcard atom". A structure without tailoring is labelled a **scaffold** (`tailoring_modelled` is false for all 53), and the label reaches NPClassifier, BGC-MAP and ADMET-AI. A class-only locus still harvests its A-domain evidence (gliP: 0 domains harvested today). | CHEM-06, CHEM-04 | S–M |
| 12 | **T455** *(named in §4.3)* | BGC-MAC / BGC-MAP abstain below a confidence, never override the backbone class, and are re-scored on core extents after T443. BGC-MAC calls Terpene for 27 of 53 and agrees with 6 of 21 characterised clusters. | CHEM-05 | M |

## 3. Reproducibility (essential / strongly recommended): about 12–15 h plus one `funsuite setup` rebuild

| # | Card | What | Audit | Effort |
| --- | --- | --- | --- | --- |
| 13 | **T448** | A per-sample run manifest: input sha256, FunSuite commit, effective parameters, which tools a CLI or Snakemake run asked for (T431's gap), tool and database versions, resolved envs. Content-addressed reuse: the cache key is a hash of input, parameters, versions and commit. The annotator key is static `0.1.0` today. | C13, C14 | L |
| 14 | **T450** | Locked environments: Snakemake `.pin.txt`, strict conda-forge/bioconda, a versioned env for the core rules, a `runtime` resource taken from measured times. **Do it in one batch:** any env-file change renames Snakemake's envs and forces `funsuite setup` on every host. | C15, C20 | L |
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
- **Lane D:** T453, then the web backlog.
- **Phase 3 (T448, T450):** starts when lanes A–C have merged, because T450 forces a setup rebuild.
- **Phase 4:** after T443, T437 and T444.
