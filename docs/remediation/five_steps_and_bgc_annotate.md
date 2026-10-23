# Board cards T249–T291 — five steps, single runs in Step 1, and the BGC Annotate step

Written 2026-10-19 against base `f1f9320` (branch `t239-…`, 2026-10-16) of the local clone. These cards replace the annotation card pack v1.4.1 (decision 37). Imported on 2026-10-19 by a board-maintenance commit. The pack numbered these cards T246–T288; T246, T247 and T248 were already taken by cards merged the same day (PRs #209–#211), so every id of the pack was shifted by +3 on import (the user's choice, 2026-10-19): T246 → T249 … T288 → T291. References to older cards (T204, T227, T232, T243–T245) are unchanged. The live status of each card is the `**Status:**` line of its task file (list them with `grep -H -m1 '^\*\*Status:\*\*' docs/remediation/tasks/T*.md`).

## How to run them

- Same protocol as the existing board: one fresh session per card, one branch, one commit, and the card's own `**Status:**` line. Card branches never edit the board README.
- T249 (rename table) and T262 (annotation spec) are decided (2026-10-19, decisions 30 and 38); they still write their spec files.
- Cards that stop to ask after measuring:
  - T255, if you want to drop members after seeing sizes;
  - T257, MEME 4.11.2 vs 4.12.0 differences;
  - T258, the 13-toggle regression;
  - T264, the gold-label review;
  - T270, the FunBGCs licence;
  - T271, if the eggNOG-mapper v3 beta fails;
  - T276, the TF roles.
- **Stacking (decision 39, 2026-10-19).** Each card is based on the previous card's branch and pushed with a pull request whose base is that branch; a step 0 "check T<n> merged" means "T<n> is in the stack below". Order of the stack: board → T249 → T262 → decision 40 → T293 → T292 → T250 → T251 → T252 → T253 → T254 → T263 → T265 → T266 → then the rest of the default path. T292 (rename BGC-MAC/BGC-MAP's `bgc_annotation` names) was added on 2026-10-19.
- **Decision 41 (2026-10-20).** InterProScan runs only on the consolidated BGCs' proteins, inside BGC Annotate; SMIPS reads that run and leaves BGC Mining; pathways keep MetaCyc and fungal Reactome only; TMbed or DeepTMHMM2 by measurement. Implemented by T316, T325 and T329, queued right after T276 (T316 first: T277 onwards read its run).
- **Decision 42 (2026-10-21).** The user's 44 answers to the decision sheet: G1–G4 answer T264's gold-label review, so T282 is unblocked (T348 first confirms the class map with the PI); reconciliation switches `reconcile_merops_min_unit_coverage = 0.5` (T340) and `reconcile_p7_family_level = true` (T342); T350 and T352 serve evidence rows per BGC through endpoints; new cards T367 (unknown config sub-keys refused), T368 (BGC Annotate's results in every output), T369 (the CASSIS prediction with the most genes), T370 (no antiSMASH TFBS rows), T371 (the role from every source, stacked on T353) and T372 (FunBGCeX's own RiPP precursor call). Each decided card says what applies in its Decided section.
- **Decision 43 (2026-10-21, night).** Six answers asked directly: T342 keeps TCDB class 9 in P7; T379 drops `--tfbs` and every bacteria-only option from the `full` antiSMASH profile (amends decision 35); T378 retires `dirs:`; T365 adds a rule on PF07993; T331's TF counts stay on BGC genes; #269–#276 merged, #273 held for T333.
- **Decision 44 (2026-10-21, night).** T392: P4 keeps a role the gene's class gives at E3 or better (flag only); T390: icsbgc keeps cassis.pl's first row; T388: PF00450's aspartate supporting, CPY a reference; T387: `--cb-subclusters` leaves every antiSMASH profile.
- **Decision 45 (2026-10-22).** CUPP 2023 (Rust) release confirmed; T395: a CAZy class from at least two of dbCAN, CUPP and eggNOG-mapper agreeing, dbCAN alone still enough; eggNOG's CAZy column becomes evidence.
- **Decision 46 (2026-10-22).** T396 as built; T399: a dbCAN-sub or dbCAN-HMM family alone votes in the CAZy consensus (never DIAMOND alone); T365's ABC references kept; the PI has not answered (T282, T386 on hold).
- **Decision 47 (2026-10-22).** T402 part 3: a GFF3 Name is a gene label only on gene lines; T400: one GO term on one gene is one P14 support item; T399's edge consequence on AFUA_6G00510 accepted.
- **Decision 48 (2026-10-22).** T318 card under the track (kept visible, collapsed, span strips); T402 Name equal to the locus tag is no label; T352 cited rows only; T401 TE table confirmed, rule rows auto, redundant counts table dropped; T409 group GFF3 CDS lines by ID first.
- **Decision 49 (2026-10-22).** T415: the completion dialog becomes a modal dialog, cancelled and failed jobs get a status panel with the same summary, and a completed job with a failed card says so in its heading.
- **Decision 50 (2026-10-22).** T351: the fifth step tab is added and the navigation strip scrolls (no icon or padding change), against the recommendation.
- **Decision 51 (2026-10-22).** T368: the annotated copies in `bgc_annotate/exports/` are the "upstream outputs" for the TSV, GFF3 and GenBank; `consolidated/` is not rewritten.
- **Decision 52 (2026-10-22).** T429: a tool that could not run is said in the web with its recorded reason; no empty component.
- **Decision 53 (2026-10-23).** T433: a Deep-PK failure is recorded per BGC and Bioactivity & Properties still writes its report.
- **Decision 54 (2026-10-23).** The scientific assessment is imported (`audit_2026-10-23/`) and every open card is ordered in `development_plan_2026-10-27.md`.
- **Decision 55 (2026-10-23).** T455: BGC-MAC leaves the web; opt-in on the CLI and in Snakemake, with its correctness stated.
- Two merge trains:
  - **Renumbering:** T250 → T251 → T252 → T253 → T254, merged together with T265 + T266, so `main` never shows five steps without Step 2. Steps 2 and 3 run in parallel after Step 1.
  - **antiSMASH/CASSIS:** T257 → T258 → T259 → T260. T258 re-takes the Steps 3–5 baselines and needs your acceptance of the differences.
- Open cards T243 (in progress), T244 and T245 touch Step 2 (structure) files. Merge or rebase them before T251 renames those files. (All three, and T246–T248, were merged to `main` on 2026-10-19: PRs #207–#211.)

## Default path, in order

1. T249, T262: write the decided specs (`docs/pipeline_five_steps.md`, `docs/bgc_annotate.md`).
2. T250–T254 (renumbering train), T265 + T266 (Step 2 skeleton).
3. T255 → T256 (InterProScan once, extended); T261 (identity only from input files); T257 → T258 → T259 → T260 (antiSMASH 13 toggles, CASSIS once).
4. T263 (contract) → T264 (gold set).
5. T267, T268, T269 (ingest Step 1 outputs; no tool runs).
6. T270, T271, T272, T273, T274 (sequence annotators), T275 (localization), T276 (TFs), T277 (integrity), T278 (P450).
7. T279 (reconciliation) → T280 (exports, Step 3–5 reader) → T281 (web tab) → T282 (benchmark, CI).

Later cards (open only on your go): T283–T291.

## Cards

| Card | Title | Feature | Effort | Depends on |
|---|---|---|---|---|
| [T249](tasks/T249-five-steps-inventory-names-and-migration-plan-decision-card.md) | Five steps: inventory, names and migration plan (decision card) | Five steps | M | none (the user's go) |
| [T292](tasks/T292-bgc-mac-map-rename-the-names-that-say-annotation.md) | BGC-MAC/BGC-MAP: rename the names that say "annotation" to `bgc_mac_map` | Five steps | S–M | T262 (stacked) |
| [T293](tasks/T293-licensed-tools-signalp6-and-deeploc2-installed-from-the-users-copies.md) | Licensed tools from the user's own copies: SignalP 6 (fast) and DeepLoc 2.1 installed by setup; a standalone `funsuite deeploc2` | BGC Annotate (Step 2) | L | T262 (stacked) |
| [T250](tasks/T250-five-steps-config-keys-by-function-numeric-keys-removed.md) | Five steps: config keys by function; numeric keys removed | Five steps | M | T249 (approved plan) |
| [T251](tasks/T251-five-steps-code-rules-and-cli-named-by-function-numbers-only-in-orchestration.md) | Five steps: code, rules and CLI named by function; numbers only in orchestration | Five steps | L | T250 |
| [T252](tasks/T252-five-steps-persisted-names-by-function-old-results-trees-not-read.md) | Five steps: persisted names by function; old results trees not read | Five steps | M | T251 |
| [T253](tasks/T253-five-steps-web-stages-and-labels-from-one-catalogue.md) | Five steps: web stages and labels from one catalogue | Five steps | L | T252 |
| [T254](tasks/T254-five-steps-docs-renamed-by-function-with-stubs-rules-and-guides-say-five-steps.md) | Five steps: docs renamed by function with stubs; rules and guides say five steps | Five steps | M | T253 |
| [T255](tasks/T255-interproscan-6-install-the-extended-application-set-at-setup.md) | InterProScan 6: install the extended application set at setup | Step 1: one run per tool | L | T254 (merged renumbering); the user's container engine |
| [T256](tasks/T256-interproscan-6-one-genome-wide-run-per-sample-in-step-1-smips-reads-it-and-becomes-default.md) | InterProScan 6: one genome-wide run per sample in Step 1; SMIPS reads it and becomes default | Step 1: one run per tool | L | T255 |
| [T257](tasks/T257-one-meme-suite-for-every-cassis-run-meme-4-11-2.md) | One MEME Suite for every CASSIS run: MEME 4.11.2 | Step 1: one run per tool | M | T254 |
| [T258](tasks/T258-antismash-all-13-analysis-toggles-relaxed-strictness-cassis-with-the-shared-meme.md) | antiSMASH: all 13 analysis toggles, relaxed strictness, CASSIS with the shared MEME | Step 1: one run per tool | L | T257 |
| [T259](tasks/T259-consolidation-read-antismash-cassis-subregions-as-boundary-evidence.md) | Consolidation: read antiSMASH CASSIS subregions as boundary evidence | Step 1: one run per tool | M | T258 |
| [T260](tasks/T260-cassis-once-per-anchor-gene-cassis-pl-only-for-anchors-antismash-did-not-seed.md) | CASSIS once per anchor gene: cassis.pl only for anchors antiSMASH did not seed | Step 1: one run per tool | M | T259 |
| [T261](tasks/T261-input-files-give-identity-only-stop-reading-functional-annotations-from-them.md) | Input files give identity only: stop reading functional annotations from them | Step 1: one run per tool | M | T254 |
| [T262](tasks/T262-bgc-annotate-the-spec-scope-evidence-levels-roles-policies-decision-card.md) | BGC Annotate: the spec — scope, evidence, levels, roles, policies (decision card) | BGC Annotate (Step 2) | M | T249 approved (names) |
| [T263](tasks/T263-bgc-annotate-the-data-contract-in-code.md) | BGC Annotate: the data contract in code | BGC Annotate (Step 2) | M | T262 (decided) |
| [T264](tasks/T264-bgc-annotate-gold-set-and-test-fixtures.md) | BGC Annotate: gold set and test fixtures | BGC Annotate (Step 2) | M | T263 |
| [T265](tasks/T265-bgc-annotate-the-step-2-skeleton-strategy-command-rule-runner-pre-flight.md) | BGC Annotate: the Step 2 skeleton — strategy, command, rule, runner, pre-flight | BGC Annotate (Step 2) | L | T263; merged with the renumbering train |
| [T266](tasks/T266-bgc-annotate-the-web-runner-and-the-step-2-stage-of-a-job.md) | BGC Annotate: the web runner and the Step 2 stage of a job | BGC Annotate (Step 2) | M | T265, T253 |
| [T267](tasks/T267-annotation-harvest-every-antismash-annotation-of-the-step-1-run-no-tool-runs.md) | Annotation: harvest every antiSMASH annotation of the Step 1 run (no tool runs) | BGC Annotate (Step 2) | M | T265, T258 |
| [T268](tasks/T268-annotation-ingest-the-genome-wide-interproscan-run-and-the-smips-anchors.md) | Annotation: ingest the genome-wide InterProScan run and the SMIPS anchors | BGC Annotate (Step 2) | M | T265, T256 |
| [T269](tasks/T269-annotation-ingest-corefinder-big-scape-mibig-hits-funbgcex-and-starfish-captains.md) | Annotation: ingest CoreFinder, BiG-SCAPE, MIBiG hits, FunBGCeX and starfish captains | BGC Annotate (Step 2) | S | T265 |
| [T270](tasks/T270-annotation-characterized-references-diamond-against-mibig-mite-swiss-prot-fungi-and-funbgc.md) | Annotation: characterized references — DIAMOND against MIBiG, MITE, Swiss-Prot Fungi and FunBGCs | BGC Annotate (Step 2) | L | T265, T264 |
| [T271](tasks/T271-annotation-orthology-kegg-cog-go-and-ec-with-the-latest-eggnog-mapper-and-eggnog-database.md) | Annotation: orthology, KEGG, COG, GO and EC with the latest eggNOG-mapper and eggNOG database | BGC Annotate (Step 2) | L | T265, T264 |
| [T272](tasks/T272-annotation-cazymes-with-run-dbcan.md) | Annotation: CAZymes with run_dbcan | BGC Annotate (Step 2) | M | T265, T264 |
| [T273](tasks/T273-annotation-peptidases-with-merops.md) | Annotation: peptidases with MEROPS | BGC Annotate (Step 2) | M | T265, T264 |
| [T274](tasks/T274-annotation-transporters-with-tcdb.md) | Annotation: transporters with TCDB | BGC Annotate (Step 2) | M | T265, T264 |
| [T275](tasks/T275-annotation-localization-and-topology-from-the-interproscan-run-plus-peroxisomal-signal-rul.md) | Annotation: localization and topology from the InterProScan run plus peroxisomal-signal rules | BGC Annotate (Step 2) | M | T268 |
| [T276](tasks/T276-annotation-transcription-factors-from-the-pi-s-domain-list.md) | Annotation: transcription factors from the PI's domain list | BGC Annotate (Step 2) | L | T268 |
| [T277](tasks/T277-annotation-catalytic-site-and-integrity-checks-on-hmm-alignments.md) | Annotation: catalytic-site and integrity checks on HMM alignments | BGC Annotate (Step 2) | M | T268 |
| [T278](tasks/T278-annotation-cytochrome-p450-clades-housekeeping-and-fusions.md) | Annotation: cytochrome P450 clades, housekeeping and fusions | BGC Annotate (Step 2) | M | T268, T271 |
| [T279](tasks/T279-annotation-reconciliation-one-role-level-and-summary-per-gene-and-per-bgc.md) | Annotation: reconciliation — one role, level and summary per gene and per BGC | BGC Annotate (Step 2) | L | T267–T278 (synthetic evidence where a tool is not merged yet) |
| [T280](tasks/T280-annotation-exports-and-the-reader-steps-3-5-use.md) | Annotation: exports and the reader Steps 3–5 use | BGC Annotate (Step 2) | M | T279 |
| [T281](tasks/T281-web-the-bgc-annotate-tab-of-a-bgc-and-the-gene-table.md) | Web: the BGC Annotate tab of a BGC and the gene table | BGC Annotate (Step 2) | L | T280, T261 |
| [T282](tasks/T282-annotation-benchmark-threshold-calibration-and-ci-regression.md) | Annotation: benchmark, threshold calibration and CI regression | BGC Annotate (Step 2) | L | T279, T264 (gold labels reviewed) |
| [T283](tasks/T283-later-a-fungal-sm-family-hmm-library-pyr4-cyclases-fsa2-diels-alderases-lepi-pericyclases-.md) | LATER: a fungal SM family HMM library (Pyr4 cyclases, Fsa2 Diels–Alderases, LepI pericyclases, MBL thioesterases, dirigent hydrolases, ICS and KEP rules) | BGC Annotate (Step 2) | L | T268, T275 |
| [T284](tasks/T284-later-core-enzyme-sub-annotation-step-3-does-not-already-provide-nr-pks-product-template-g.md) | LATER: core-enzyme sub-annotation Step 3 does not already provide (NR-PKS product-template groups, terpene synthase class) | BGC Annotate (Step 2) | M | T267, T270 |
| [T285](tasks/T285-later-transporters-with-contp-contrastive-tc-and-substrate-prediction.md) | LATER: transporters with ConTP (contrastive TC and substrate prediction) | BGC Annotate (Step 2) | M | T274, T275 |
| [T286](tasks/T286-later-ec-predictions-with-deepectransformer-and-clean.md) | LATER: EC predictions with DeepECtransformer and CLEAN | BGC Annotate (Step 2) | M | T265 |
| [T287](tasks/T287-later-structural-neighbours-with-foldseek-prostt5-and-esmfold-and-p450-structural-recall.md) | LATER: structural neighbours with Foldseek (ProstT5) and ESMFold, and P450 structural recall | BGC Annotate (Step 2) | L | T265, T278 |
| [T288](tasks/T288-later-self-resistance-targets-with-funarts.md) | LATER: self-resistance targets with FunARTS | BGC Annotate (Step 2) | M | T265 |
| [T289](tasks/T289-later-promoter-motifs-in-bgc-loci-with-the-one-meme-suite-4-11-2-and-jaspar-2026-fungi.md) | LATER: promoter motifs in BGC loci with the one MEME Suite (4.11.2) and JASPAR 2026 fungi | BGC Annotate (Step 2) | M | T257, T276 |
| [T290](tasks/T290-later-co-evolution-with-funorder.md) | LATER: co-evolution with FunOrder | BGC Annotate (Step 2) | M | T279 |
| [T291](tasks/T291-later-ripp-precursor-orf-rescue-in-step-1-kex2-processed-repeat-precursors.md) | LATER: RiPP precursor ORF rescue in Step 1 (KEX2-processed repeat precursors) | Step 1: one run per tool | M | T256 |

## Card pack v1.4.1 → board cards

| Pack card | Fate | Board card(s) |
|---|---|---|
| F00 Bootstrap | replaced by the spec and decisions; no second rulebook | T262, decisions 30–38 |
| S00 Split & renumber | rewritten on the real layout (the pack's premises about BGC-MAC, BGC-MAP and CoreFinder were wrong) | T249–T254 |
| M01 Step 1 order & profiles | covered by default tool lists and the DAG changes of T256/T260; profiles follow decision 15 (opt-in) | T256, T260 |
| M02 BGC catalog & handoff | dropped: consolidation is the catalog; sequence-key dedup lives in the Step 2 runner | T265 |
| M03 Add a miner | dropped: FunBGCeX, ICSBGC, f-BGM and CASSIS are already integrated | — |
| M04 ORF rescue | later, Step 1 | T291 |
| F02 Framework | rebuilt as strategy + adapters + factories + runner | T265, T266 |
| F03 DB & version manager | dropped: `funsuite setup` steps and `tool_asset_root` per tool card | each tool card |
| F04 Gold set & fixtures | kept | T264 |
| A00 antiSMASH harvest | kept, reusing the existing parsers | T267 |
| A01 InterProScan | rewritten: one genome-wide run in Step 1, ingested in Step 2 | T255, T256, T268 |
| A02 eggNOG-mapper | kept (decision 33) | T271 |
| A03 Reference homology | kept | T270 |
| A04 CAZy · A05 MEROPS · A06 TCDB | kept | T272 · T273 · T274 |
| A07 ConTP | later | T285 |
| A08 Localization | rewritten: from the InterProScan run plus PTS rules; DTU standalone later | T275 |
| A09 Starship adapter | rewritten captain-only (decision 36) | T269 |
| A10 EC predictors · A11 Structure | later | T286 · T287 |
| A12 BiG-SCAPE | dropped as a tool card: already integrated; its families are ingested | T269 |
| A13 CoreFinder & BGC-MAC | rewritten: CoreFinder ingested; BGC-MAC stays in Chemical Classification | T269 |
| B01 P450 | kept (TM-align recall later) | T278, T287 |
| B02 TFs | kept (ortholog level fixed to E3) | T276 |
| B03 SM families | later | T283 |
| B04 Core-enzyme deep | shrunk to what Step 3 lacks | T284 |
| B05 Catalytic integrity | kept | T277 |
| X02 FunARTS | later (runtime decision) | T288 |
| X03 Promoter motifs | later, MEME 4.11.2 only (decision 35) | T289 |
| X04 Cluster homology / co-evolution | cblaster dropped (one genome per sample); FunOrder later | T290 |
| I01 Reconciliation | kept (primary-metabolism filter from eggNOG KOs; levels E1–E5) | T279 |
| I02 Exports | rewritten into the existing exports; Starbase tables dropped | T280, T281 |
| I03 Workflow & HPC | wiring is in each card | — |
| V01 Benchmark | kept | T282 |

## Facts the cards rely on (checked 2026-10-19 on `f1f9320`)

- 110 tracked files outside `docs/remediation/` hold 1,739 step-number tokens (374 "Step N" strings in web sources).
- The CLI aliases are `step1` (mine), `step2` (structure), `step3` (classify) and `step4` (bioactivity); `annotate` is a deprecated alias of consolidation.
- Persisted step names: `step2_predictions.json`, `step3_classification.json`, `step4_bioactivity.json`, `step2_warnings`; web jobs use `PIPELINE_STEPS` with four entries. Old results need not load after the renumbering (the user, 2026-10-19).
- InterProScan 6.0.2.2 is installed with 5 members (InterPro 110.0, Docker images); `smips` is opt-in; `smips.interproscan_tsv` exists.
- antiSMASH 8.0.4:
  - 13 analysis toggles in its source; the repository's `comprehensive` profile uses 9;
  - CASSIS requires MEME exactly 4.11.2;
  - `--executable-paths` exists;
  - the `isocyanide` and `isocyanide-nrp` rules use DIT1_PvcA (PF05141).
- MEME: `funsuite-meme` is 4.12.0; `cassis.pl` parses both FIMO header formats; bioconda has MEME 4.11.2 py311/perl 5.32 builds (`_9`) for linux-64 and osx-64, none for osx-arm64.
- ICSBGC runs `cassis.pl` on every PF05141 anchor (T36).
- Input annotations: 4 of 9 genomes are fully annotated in their notes, 1 partially, 4 carry none; they are read by `genome_io.extract_comprehensive_gene_annotations` (called from `merger.py`).
- CoreFinder enforces 127 CDS per input (`MAX_CDS_PER_INPUT`); the largest of 172 real BGCs has 33 genes.
- eggNOG-mapper v3 is a pre-release (portal `v3.0.0-beta6`, eggNOG 7); JASPAR 2026 is the 11th release, with 193 fungal CORE profiles.

## Not verified here (each card measures it)

- Sizes and run times of the extended InterProScan set.
- Whether antiSMASH accepts `--clusterhmmer` and `--fullhmmer` together.
- `cassis.pl` and ICSBGC results with MEME 4.11.2 versus 4.12.0.
- The exact JSON shape of antiSMASH CASSIS subregions.
- eggNOG 7 downloader behaviour today.
- Licences of FunBGCs, TCDB, MEROPS and the TMbed/DTU options.
- Runtime of the 13-toggle antiSMASH run on the host samples.
