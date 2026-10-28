# T443 · BGC Mining: each consensus BGC gets a core extent and an envelope, split rules and evidence tiers

**Status:** part (a) done (branch `t443a-per-gene-detector-support`, this commit; pytest 5728 passed, ruff 0, web tests 1720 passed and build ok; A/B on the real Af293 and Rickiella runs: the JSON equals the base's once the new keys are removed and the TSV, GFF3 and GenBank are byte-identical; no web view built (T467) and nothing rendered in a browser); parts (b)-(d) todo

**Feature:** BGC Mining (consolidation) and every step that reads a BGC's genes

Python and web · effort XL, split a-d along Claude Science's seam · essential · audit issues C02, C11, C21 and CHEM-03 · decision 56 (accepted, provisional) · calibration needs T441 (held-out genomes) · the evidence cards T445, T438, T437, T444 come after it or rebase on it

## Why this card exists

- **C02 (boundaries).** The consensus takes the union of every prediction that overlaps by 1 bp (`consolidator.sweep_consensus_windows`, `TOOL_DEFAULTS["consolidation"]["min_overlap_bp"]` 1), so its gene-level Jaccard against the 19 boundary-defined Af293 clusters equals antiSMASH's: median 0.259, against 0.700 for FunBGCeX alone, 0.603 for f-BGM (n=14) and 0.444 for CASSIS. The consensus adds a median of 22 genes and misses none. `BGC_050_NC_007201.1` (58 genes) merges the fumagillin, pseurotin and fumitremorgin clusters. Exploratory, post hoc on the test genome and not validated: genes supported by at least 2 detectors give median Jaccard 0.600 and recall 1.0. Every downstream step (BGC Annotate, Chemical Structure, Chemical Classification, Bioactivity & Properties) runs on gene sets about 3-4 times too large, neighbouring clusters get one class and one MIBiG hit, and a Starship captain is annotated as a BGC member.
- **C11 (tiers).** The consensus tier counts tools, not independent evidence, and `High` (4 or more tools) is unreachable (Af293: High 0, Medium 40, Low 13).
- **C21.** CASSIS borders are carried as evidence (`cassis_boundary_evidence`, T259) and never refine the consensus; starfish in one genome cannot delimit a Starship.
- **CHEM-03.** Wide boundaries suppress structures: in the gliotoxin BGC (`BGC_044`) the cores `AFUA_6G09610` and `gliP` (`AFUA_6G09660`) are `A_ASSEMBLE` at core scope, but the locus is demoted to `B_CLASS` with `mixed_locus=True` because the union also swept in the terpene synthase `AFUA_6G09770`. Two of 53 BGCs show this pattern and one is a characterised cluster. It is the clearest argument for routing on a core extent.
- Sources: `development_plan_2026-10-27.md` §2 row 5 and §7 "Q1, T443: extents, splitting and tiers"; `audit_2026-10-23/scientific_assessment_report.md` C02, C11, C21 and CHEM-03 (§3, §8).

## Decided (board decision 56, 2026-10-28)

**T443 (Q1): the core extent, the run gap, the split rule, the hybrid rule and the Starship flag are accepted as Claude Science gave them, as provisional values. They live in `TOOL_DEFAULTS`, are versioned (`split_rule_version`, `tier_rule_version`) and are calibrated on the held-out genomes; the PI may revise a number without a code change. Tier words in the web: the codes as they are (`curated_match`, `multi_evidence`, `single_evidence`, `anchor_only`, with a glossary entry), against the recommendation of plain words.**

The rules as given (plan §7 Q1):

- **Core extent:** genes with 2 or more distinct detector *types*, plus the tightest cluster prediction that contains a backbone gene (FunBGCeX, else the CASSIS island). Take the union and record `core_basis`. It is applied per contiguous run: a gap of more than 2 unsupported genes starts a new run. The envelope stays today's union.
- **Detector types:** `rule_hmm` (antiSMASH), `curated_homology` (FunBGCeX), `learned` (f-BGM), `promoter` (CASSIS, `cassis.pl`), `anchor` (icsbgc). CASSIS counts as a type for **boundaries only**; for the tier it is folded into `rule_hmm`, because antiSMASH seeds it. A BGC with only an `anchor` never rises above the lowest tier.
- **What each step reads:** BGC Annotate annotates the **envelope**, with per-gene `in_core` and `support_types`. Steps 3-5 consume the **core**, with a config switch back to the envelope.
- **Split rule:** split when there are 2 or more independent core anchors separated by a gap of **2 or more genes** that no prediction containing both anchors spans. An anchor is a scaffold-forming core (NRPS, PKS, terpene synthase, ICS, or DMATS when it is the only core) that is not in the same antiSMASH protocluster or FunBGCeX cluster as another anchor; tailoring cores are never anchors. antiSMASH protoclusters are always candidate split points. It is a hybrid only when one antiSMASH hybrid rule, or one curated donor entry, contains both anchors.
- **Tiers:** `curated_match` (a non-self donor covers the backbone and at least 50% of the donor's genes); `multi_evidence` (2 or more types); `single_evidence` (1 type); `anchor_only` (anchor or promoter only). `tier_rule_version` is recorded.
- **CASSIS:** it refines the **core only**. Use the prediction antiSMASH kept; otherwise the best `cassis.pl` prediction as upstream's `CassisToClusters.py` reads it; never the widest or the narrowest.
- **Starship captains:** flag them (`starship_captain`), never exclude them by rule.
- **Calibration:** on the held-out genomes, never Af293, which is the regression fixture. Pass when core median Jaccard is 0.60 or more, under-extension is 10% or less, no curated cluster is split, there is at most 1 merge per genome and backbone recall loses nothing; report Wilson 95% intervals.
- **Fields:** extents `core_*`, `envelope_*` and `contig_edge` for both extents; per gene `gene_support[gene] = {support_types, in_core, core_basis, detectors}`; split `split_from`, `split_rule_version`; tier `tier`, `tier_basis`, `tier_rule_version`, `policy_version`; provenance `anchors[]`, `boundary_sources` with their `method:`, `starship_captain_genes[]` and `donor_relation` on curated hits.
- **Q9.5:** the DMATS role depends on context and goes with part (b). The PI's still: a revision of these numbers (T443), the DMATS role, the held-out genome list and each genome's ground-truth set (Q8).

## Task

Four parts, in this order. Each leaves every older report loadable (additive fields, absent = not recorded) and ships with the contract change in all three places (`consolidation/models.py` -> `web/src/types/bgc.ts` -> `docs/data_dictionary.md`) and `web/src/tests/dataIngestion.test.mjs`.

**a. Per-gene support vector, envelope unchanged (no behaviour change).** For every gene of every consensus BGC, record which detectors put the gene inside one of their predictions and their detector types (raw, and what a tier would count), versioned in the report metadata. `in_core` and `core_basis` are part (b)'s. DONE, see Outcome.

**b. Core extent and the routing switch.** `core_*` and `envelope_*` extents with `contig_edge`; the core by the rule above, with CASSIS and FunBGCeX borders refining it; `in_core` and `core_basis` on every gene; Steps 3-5 read the core, with a config switch (and a CLI flag and a web job default) back to the envelope; BGC Annotate keeps annotating the envelope and carries `in_core` / `support_types`. The context-dependent DMATS role (Q9.5). Calibration constants (k, the run gap of 2 genes) in `TOOL_DEFAULTS["consolidation"]`, with `split_rule_version` / `tier_rule_version` recorded. Fixes CHEM-03 (gliotoxin routed on its core) and is the regression for it.

**c. Splitting.** A component with more than one independent core anchor is split (`split_from`, `split_rule_version`, `anchors[]`); antiSMASH protoclusters are candidate split points; the hybrid rule (one antiSMASH hybrid rule or one curated donor entry holds both anchors). `BGC_050` becomes three BGCs (fumitremorgin; fumagillin plus pseurotin if the hybrid rule holds them, else separately). Starship captains flagged, never excluded.

**d. Evidence tiers.** `tier`, `tier_basis`, `tier_rule_version`, `policy_version`, `boundary_sources`, `donor_relation` on curated hits (needs T437's taxon relation); the four tier words as codes with a glossary entry in the web (decision 56); the old tool-count tier stays readable.

## Acceptance criteria

- (a) Every existing field is byte-identical, the new fields are the only difference, an old report loads and says "not recorded"; the vector counts types, never annotators; the rule has one version in one place.
- (b)-(d) On the held-out genomes (T441): core median Jaccard 0.60 or more, under-extension 10% or less, no curated cluster split, at most 1 merge per genome, backbone recall loses nothing, with Wilson 95% intervals. Af293 stays the regression fixture: `BGC_044` routes `A_ASSEMBLE` on its core; `BGC_050` splits.
- The PI can change a number in `TOOL_DEFAULTS` without a code change; the version moves with it.

## Validation / tests

(a) `tests/test_gene_detector_support.py` (the rule on synthetic BGCs, with 9 source mutants), `web/src/tests/dataIngestion.test.mjs` (the three places, with 7 mutants) and the A/B on the real Af293 run below. (b)-(d): the held-out calibration report, the regression of `BGC_044` and `BGC_050`, and the web tests of whatever view the part adds.

## Outcome

### Part (a): the per-gene support vector (this commit)

**What was built.**

- `src/funsuite_bgc_np/consolidation/detector_support.py` (new): the one place of the support rule. `GENE_SUPPORT_RULE_VERSION = "1"`; the tool table `DETECTOR_TYPE_BY_TOOL_KEY` (FunBGCeX `curated_homology`, f-BGM `learned`, CASSIS `promoter`, icsbgc `anchor`; antiSMASH `rule_hmm` by prefix); `TIER_TYPE_FOLD = {"promoter": "rule_hmm"}`; `compute_gene_support(...)` and `gene_support_metadata(...)`.
- `consolidation/models.py`: `DetectorType`, `DETECTOR_TYPES`, `GENE_SUPPORT_METHOD` (`funsuite-heuristic:gene-detector-support`), `GeneDetector`, `GeneSupport`, `GeneSupportMetadata`; `GeneFeature.detector_support: GeneSupport | None = None`; the report validates `metadata["gene_support"]`.
- `merger.py`: `ConsensusMerger._consolidate_genes` writes `detector_support` on every gene it makes. `etl.py`: `consolidate_sample` writes `metadata["gene_support"]` (`rule_version`, `method`, `detector_types`, `tier_fold`, `membership`).
- Contract in the other places: `web/src/types/bgc.ts` (`DetectorType`, `GeneDetector`, `GeneSupport`, `GeneSupportMetadata`, `GeneFeature.detector_support`), `docs/data_dictionary.md` (§1.G, the §3 row, §3.A, §3.A2), `docs/bgc_mining.md` §4.2.1, `CLAUDE.md` (the entity list of the data-contract test).

**Choices made (and why).**

- **Shape.** The vector is a field of the gene (`bgc.genes[i].detector_support`), not a dict on the BGC keyed by gene: it travels with the gene when part (c) moves genes between BGCs, and every gene consumer already has the gene. The plan's `gene_support[gene]` is that field. `in_core` and `core_basis` are **left out of the model**, not `null`: a `null` would read as "not in the core" or "not computed" before part (b) exists; part (b) adds them as new fields.
- **Raw and tier types.** `support_types` counts `promoter` (the types of a boundary); `tier_types` folds it into `rule_hmm` (what a tier counts). Both are recorded because part (b) counts the first and part (d) the second.
- **"Inside a prediction"** is the tool listing the gene (`all_genes`, `core_genes`) **or** the gene lying wholly inside the prediction's span, with the way recorded (`membership`). Listing alone would miss almost every FunBGCeX gene: FunBGCeX's `allBGCs.csv` gives only the first and last locus tag of a cluster (`Locus tag start` / `Locus tag end`), so the existing `origins` hold two genes per FunBGCeX cluster. Span alone would miss the genes of an antiSMASH region whose GenBank is missing. On Af293, any-1-bp overlap in place of "wholly inside" would change 30 of 1,066 genes (28 edge-straddlers credited to antiSMASH though its own region file does not list them, 2 gaining a second type), so the stricter rule stands.
- **CASSIS.** Counted: the `CASSIS` record of `cassis.pl` (the anchor's one prediction, T369) and the subregions antiSMASH kept in its regions (`in_antismash_region` true; recorded as a `promoter` detector of `antiSMASH_8` with the id `<region>:cassis:<anchor>`). Not counted: the other `cassis.pl` clusters of an anchor and the subregions antiSMASH's containment filter dropped (boundary evidence only, as T259 and T369 keep them).
- **Where each BGC Mining tool goes.** antiSMASH `rule_hmm`; FunBGCeX `curated_homology`; f-BGM `learned`; CASSIS (`cassis.pl` and antiSMASH's own `--cassis`) `promoter`; icsbgc `anchor` (its delimited loci come from CASSIS, but the record is icsbgc's prediction of an anchor gene, so every gene of it is `anchor`; this matches "a BGC with only an `anchor` never rises above the lowest tier" and part (b) can refine it from `boundary_method`). Not detectors: CoreFinder, BiG-SCAPE, the MIBiG search (annotators, T447) and starfish (calls no BGC); SMIPS is no BGC Mining tool since decision 41 (its parser is not in the engine's list). **A tool whose role is unclear** (none today) is recorded with a `null` type, counted nowhere, and named in `metadata.gene_support.detector_types`: never guessed. **Reported, not decided:** whether icsbgc's CASSIS-delimited flank genes should count as `promoter` rather than `anchor` (4 icsbgc predictions on Af293, 29 gene-memberships).
- **Exports.** The TSV, GFF3 and GenBank carry nothing new: the card's fields do not require it in a per-BGC TSV, and adding a GFF3 attribute would change existing bytes. The vector is in the JSON alone; part (b)/(d) decide which of `in_core`, `support_types` and the tier reach the exports.
- **Web.** No view and no `ReportMetadata` key yet (`bgc.ts` declares the types; the first view that reads `metadata.gene_support` adds the key to `ReportMetadata`, which T452 is also editing). A "Detector support" column in the Genes tab (`GeneFeatureTable`) belongs with part (b)'s `in_core` column and needs the decision-52 states and a headless-Chrome pass at four widths and two themes: card T467.

**Verification.**

- A/B on the real Af293 run (`results/GCF_000002655.1`: antiSMASH 8.0.4 `full`, f-BGM, FunBGCeX, icsbgc, starfish; the tool directories copied to the scratch directory; `funsuite consolidate --skip-bigscape --skip-mibig-blast --skip-corefinder --assembly data/genomes/GCF_000002655.1`, `PYTHONHASHSEED=0`, with `origin/main` `8d51e93a` and with this branch): 53 BGCs and 1,066 genes on both sides; the JSON with the new keys removed is equal (parsed equality, `indent=2` text equality and the order of the `metadata` keys; `created_at` aside); `fungi_bgc_consolidated.tsv`, `.gff3`, `.gbk` and `GCF_000002655.1_consolidated.gbk` are byte-identical (`cmp`). The vector adds 0.44 MB to the compact JSON (1.02 to 1.46 MB: 416 bytes per gene, 1.84 to 2.87 MB at `indent=2`).
- A second real sample, **Rickiella edulis** (`results/Rickiella_edulis`: antiSMASH, FunBGCeX, icsbgc, no CASSIS and no f-BGM; the same command): 39 BGCs and 487 genes on both sides, the JSON equal once the new keys are removed, the TSV, GFF3 and both GenBank files byte-identical; genes by boundary types 29 / 360 / 98 / 0.
- Old reports load: the Af293 (53 BGCs, 1,066 genes) and Rickiella (39 BGCs, 488 genes) `consolidated/fungi_bgc_consolidated.json` written by earlier code validate with the branch's models, every gene's `detector_support` is `None` and `metadata` has no `gene_support`.
- `tests/test_gene_detector_support.py` (26 tests, tier `heuristic`): 9 of 9 source mutants killed (count a dropped CASSIS subregion, any-overlap membership, no tier fold, count an annotator, listed-only, guess a type for an unknown tool, count the non-kept `cassis.pl` clusters, order by arrival, count a `null` type). `dataIngestion.test.mjs`: 7 of 7 mutants killed (a field dropped from `bgc.ts`, from the dictionary, `in_core` added to the model, the version, the fold, the validator unwired).
- Gates: `ruff check src workflow tests` 0 findings; `python -m pytest -m "not integration" -q` (with `PYTHONPATH=$WT/src`) 5728 passed, 86 deselected, 3 warnings (the one older test that pins a whole `metadata` dict, `test_report_json_round_trips_the_candidate_captains`, was updated); `npm --prefix web test` 1738 tests, 1720 passed, 18 skipped (they need a local `results/<sample>/consolidated/fungi_bgc_consolidated.json`), 0 failed; `npm --prefix web run build` passes. `dataIngestion.test.mjs` run with `FUNSUITE_CONSOLIDATED_JSON` set to the new Af293 consolidation: 71 of 72 pass and the one failure (the Chemical Structure / Chemical Classification enrichment check, which needs an enriched report) fails the same way on the base's consolidation. No workflow file changed, so `snakemake -n` and snakefmt were not run; no UI changed, so nothing was rendered.

**Af293: genes by number of distinct detector types** (input for part (b)'s calibration; in-sample, so not a calibration: Af293 is in MIBiG, FunBGCs and f-BGM's training data). Types counted for a boundary (`support_types`) and for a tier (`tier_types`), `0/1/2/3+`:

| BGC | genes | tier | boundary types 0/1/2/3+ | tier types 0/1/2/3+ | tools |
|---|---|---|---|---|---|
| BGC_001_NC_007194.1 | 20 | Medium | 0/6/11/3 | 0/14/3/3 | FunBGCeX, antiSMASH_8, f-BGM |
| BGC_002_NC_007194.1 | 38 | Medium | 0/18/13/7 | 0/30/8/0 | FunBGCeX, antiSMASH_8 |
| BGC_003_NC_007194.1 | 14 | Medium | 1/0/8/5 | 1/7/6/0 | FunBGCeX, antiSMASH_8 |
| BGC_004_NC_007194.1 | 12 | Low | 0/1/11/0 | 0/12/0/0 | antiSMASH_8 |
| BGC_005_NC_007194.1 | 24 | Medium | 0/14/7/3 | 0/14/10/0 | FunBGCeX, antiSMASH_8 |
| BGC_006_NC_007194.1 | 3 | Low | 0/3/0/0 | 0/3/0/0 | FunBGCeX |
| BGC_007_NC_007194.1 | 16 | Medium | 0/2/0/14 | 0/2/5/9 | FunBGCeX, antiSMASH_8, f-BGM |
| BGC_008_NC_007195.1 | 27 | Medium | 1/11/9/6 | 1/18/7/1 | FunBGCeX, antiSMASH_8, f-BGM |
| BGC_009_NC_007195.1 | 14 | Medium | 2/7/3/2 | 2/10/2/0 | FunBGCeX, antiSMASH_8 |
| BGC_010_NC_007195.1 | 27 | Medium | 0/6/9/12 | 0/14/9/4 | FunBGCeX, antiSMASH_8, f-BGM |
| BGC_011_NC_007195.1 | 26 | Medium | 0/0/14/12 | 0/14/5/7 | FunBGCeX, antiSMASH_8, f-BGM |
| BGC_012_NC_007196.1 | 23 | Medium | 0/14/5/4 | 0/16/7/0 | FunBGCeX, antiSMASH_8 |
| BGC_013_NC_007196.1 | 31 | Medium | 0/5/16/10 | 0/6/25/0 | FunBGCeX, antiSMASH_8 |
| BGC_014_NC_007196.1 | 34 | Medium | 1/3/17/13 | 1/3/27/3 | FunBGCeX, antiSMASH_8, f-BGM |
| BGC_015_NC_007196.1 | 31 | Medium | 0/8/15/8 | 0/23/4/4 | FunBGCeX, antiSMASH_8, f-BGM |
| BGC_016_NC_007196.1 | 32 | Medium | 1/13/9/9 | 1/22/2/7 | FunBGCeX, antiSMASH_8, icsbgc |
| BGC_017_NC_007196.1 | 30 | Medium | 2/17/1/10 | 2/18/7/3 | FunBGCeX, antiSMASH_8, f-BGM |
| BGC_018_NC_007196.1 | 22 | Medium | 1/4/9/8 | 1/13/8/0 | FunBGCeX, antiSMASH_8 |
| BGC_019_NC_007197.1 | 24 | Medium | 1/1/10/12 | 1/11/12/0 | FunBGCeX, antiSMASH_8 |
| BGC_020_NC_007197.1 | 24 | Medium | 2/9/1/12 | 2/9/3/10 | FunBGCeX, antiSMASH_8, icsbgc |
| BGC_021_NC_007197.1 | 10 | Low | 1/2/7/0 | 1/9/0/0 | antiSMASH_8 |
| BGC_022_NC_007197.1 | 1 | Low | 0/1/0/0 | 0/1/0/0 | FunBGCeX |
| BGC_023_NC_007197.1 | 2 | Low | 0/2/0/0 | 0/2/0/0 | FunBGCeX |
| BGC_024_NC_007197.1 | 3 | Low | 0/3/0/0 | 0/3/0/0 | FunBGCeX |
| BGC_025_NC_007197.1 | 15 | Medium | 1/10/2/2 | 1/12/2/0 | FunBGCeX, antiSMASH_8 |
| BGC_026_NC_007197.1 | 30 | Medium | 0/4/15/11 | 0/16/6/8 | FunBGCeX, antiSMASH_8, f-BGM |
| BGC_027_NC_007197.1 | 15 | Medium | 0/0/5/10 | 0/5/2/8 | FunBGCeX, antiSMASH_8, f-BGM |
| BGC_028_NC_007198.1 | 9 | Medium | 0/0/1/8 | 0/1/6/2 | FunBGCeX, antiSMASH_8, f-BGM |
| BGC_029_NC_007198.1 | 10 | Low | 0/10/0/0 | 0/10/0/0 | FunBGCeX |
| BGC_030_NC_007198.1 | 17 | Medium | 0/1/0/16 | 0/1/16/0 | FunBGCeX, antiSMASH_8 |
| BGC_031_NC_007198.1 | 12 | Medium | 1/3/6/2 | 1/9/2/0 | FunBGCeX, antiSMASH_8 |
| BGC_032_NC_007198.1 | 20 | Medium | 1/9/2/8 | 1/9/2/8 | FunBGCeX, antiSMASH_8, icsbgc |
| BGC_033_NC_007198.1 | 16 | Medium | 0/10/5/1 | 0/15/1/0 | FunBGCeX, antiSMASH_8 |
| BGC_034_NC_007198.1 | 29 | Medium | 2/11/11/5 | 2/22/5/0 | FunBGCeX, antiSMASH_8 |
| BGC_035_NC_007198.1 | 21 | Medium | 1/14/2/4 | 1/15/5/0 | FunBGCeX, antiSMASH_8 |
| BGC_036_NC_007198.1 | 17 | Medium | 2/6/7/2 | 2/7/8/0 | FunBGCeX, antiSMASH_8 |
| BGC_037_NC_007198.1 | 26 | Medium | 0/0/23/3 | 0/23/3/0 | FunBGCeX, antiSMASH_8 |
| BGC_038_NC_007199.1 | 28 | Medium | 1/2/23/2 | 1/25/2/0 | FunBGCeX, antiSMASH_8 |
| BGC_039_NC_007199.1 | 2 | Low | 0/2/0/0 | 0/2/0/0 | FunBGCeX |
| BGC_040_NC_007199.1 | 22 | Medium | 1/12/5/4 | 1/12/9/0 | FunBGCeX, antiSMASH_8 |
| BGC_041_NC_007199.1 | 5 | Low | 0/5/0/0 | 0/5/0/0 | FunBGCeX |
| BGC_042_NC_007199.1 | 3 | Low | 0/3/0/0 | 0/3/0/0 | FunBGCeX |
| BGC_043_NC_007199.1 | 27 | Medium | 1/11/12/3 | 1/23/3/0 | FunBGCeX, antiSMASH_8 |
| BGC_044_NC_007199.1 | 37 | Medium | 0/2/15/20 | 0/17/5/15 | FunBGCeX, antiSMASH_8, f-BGM |
| BGC_045_NC_007199.1 | 27 | Medium | 1/9/12/5 | 1/21/5/0 | FunBGCeX, antiSMASH_8 |
| BGC_046_NC_007199.1 | 27 | Medium | 0/10/9/8 | 0/12/9/6 | FunBGCeX, antiSMASH_8, f-BGM |
| BGC_047_NC_007200.1 | 31 | Medium | 1/2/10/18 | 1/12/14/4 | FunBGCeX, antiSMASH_8, f-BGM |
| BGC_048_NC_007200.1 | 13 | Low | 1/9/3/0 | 1/12/0/0 | antiSMASH_8 |
| BGC_049_NC_007200.1 | 1 | Low | 0/1/0/0 | 0/1/0/0 | FunBGCeX |
| BGC_050_NC_007201.1 | 58 | Medium | 0/3/11/44 | 0/14/26/18 | FunBGCeX, antiSMASH_8, f-BGM |
| BGC_051_NC_007201.1 | 24 | Medium | 1/16/3/4 | 1/19/4/0 | FunBGCeX, antiSMASH_8 |
| BGC_052_NC_007201.1 | 31 | Medium | 0/9/6/16 | 0/14/13/4 | FunBGCeX, antiSMASH_8, f-BGM |
| BGC_053_NC_007201.1 | 5 | Low | 0/5/0/0 | 0/5/0/0 | FunBGCeX |

Totals over the 1,066 genes: boundary types **28 / 329 / 363 / 346**, tier types **28 / 616 / 298 / 124**. Reading for part (b):

- The 28 genes with no type each overlap the edge of an antiSMASH region (and so of the envelope) without being in the region's GenBank file: the envelope takes a gene that overlaps it by 1 bp (unchanged here). No rule that needs one detector keeps them in a core.
- **Counting `promoter` as a type for the 2-type core is a decision that matters.** 709 genes have 2 or more boundary types, 422 have 2 or more tier types: **287 genes (a third of the first count) are antiSMASH plus antiSMASH's own CASSIS and nothing else.** In the antiSMASH-only BGCs the boundary count makes nearly every gene a 2-type gene (BGC_004: 0/1/11/0, against 0/12/0/0 by tier). The plan counts CASSIS for boundaries and folds it for the tier; part (b) should state which of the two the core's "2 or more types" means, or require a non-CASSIS second type. Calibrate on the held-out genomes either way.
- Combinations: antiSMASH alone 290 genes; antiSMASH + CASSIS 287; antiSMASH + FunBGCeX + CASSIS 218; all four of antiSMASH, FunBGCeX, f-BGM, CASSIS 86; antiSMASH + FunBGCeX 76; FunBGCeX alone 39; none 28; the rest (icsbgc and f-BGM mixes) 42. Memberships: FunBGCeX 301 by span alone and 156 listed and in span; antiSMASH regions 999, all listed and in span; antiSMASH CASSIS subregions 491 by span alone and 124 listed and in span; f-BGM 99; icsbgc 29.

**The BGC that holds fumagillin, pseurotin and fumitremorgin** (`BGC_050_NC_007201.1`, 1-164,248, 58 genes; antiSMASH `region001` 1-164,248 with its CASSIS subregions; FunBGCeX `BGC52` 2,961-49,410, `BGC53` 79,285-144,322 and `BGC54` 147,860-149,248; f-BGM `BGC_15` to `BGC_18`). Types as letters: R `rule_hmm`, C `curated_homology`, L `learned`, P `promoter`; the curated clusters are the audit's `af293_ground_truth.csv`:

| genes (count) | coordinates | boundary types | tier types | curated cluster | core genes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| AFUA_8G00100..8G00160 (7) | 2,961-17,346 | RCP | RC | none | |
| AFUA_8G00170 (1) | 20,854-27,489 | RCP | RC | fumitremorgin | 8G00170 |
| AFUA_8G00190..8G00240 (6) | 29,033-41,454 | RCLP | RCL | fumitremorgin | 8G00210 |
| AFUA_8G00250..8G00260 (2) | 42,182-45,877 | RCP | RC | fumitremorgin | 8G00250 |
| AFUA_8G00270..8G00280 (2) | 46,667-49,410 | RCP | RC | none | |
| AFUA_8G00290..8G00360 (8) | 49,560-79,003 | RP | R | none | |
| AFUA_8G00370..8G00390 (3) | 79,285-89,296 | RCLP | RCL | fumagillin | 8G00370 |
| AFUA_8G00400..8G00420 (3) | 89,383-95,101 | RCP | RC | fumagillin | |
| AFUA_8G00430..8G00440 (2) | 95,277-98,969 | RCLP | RCL | fumagillin | |
| AFUA_8G00460..8G00470 (2) | 100,917-103,368 | RCP | RC | fumagillin | |
| AFUA_8G00480..8G00520 (5) | 103,765-114,481 | RCLP | RCL | fumagillin | 8G00520 |
| AFUA_8G00530..8G00540 (2) | 115,218-129,323 | RCLP | RCL | pseurotin | 8G00540 |
| AFUA_8G00550..8G00580 (4) | 129,558-135,663 | RCP | RC | pseurotin | |
| AFUA_8G00590..8G00620 (5) | 137,689-149,248 | RCP | RC | none | 8G00620 |
| AFUA_8G00630..8G00650 (3) | 150,256-157,260 | RP | R | none | |
| AFUA_8G00660..8G00680 (3) | 157,702-163,220 | R | R | none | |

- No gene of this BGC has 0 types. By **tier types** the stretch `8G00290..8G00360` (8 genes, antiSMASH only) separates the fumitremorgin genes from the fumagillin and pseurotin genes by a gap of more than 2 unsupported genes: the run-gap rule splits there. By **boundary types** the same 8 genes have R and P, so the gap closes and the three clusters stay one run.
- Fumagillin and pseurotin (`8G00370..8G00580`, 21 genes) are one contiguous stretch with 2 or more types, inside one FunBGCeX cluster (`BGC53`) and one antiSMASH region; only the split rule's hybrid clause (one antiSMASH hybrid rule or one curated donor entry holds both anchors) can tell whether they are one BGC or two (part c).
- The genes outside the three curated clusters are not trimmed by FunBGCeX either: `8G00100..8G00160` and `8G00270..8G00280` lie in its cluster `BGC52` (2,961-49,410, which holds `8G00100..8G00280`), and `8G00590..8G00620` in `BGC53` (79,285-144,322) and `BGC54`; only the antiSMASH-only stretches (`8G00290..8G00360`, `8G00630..8G00680`) are single-type by tier. A core rule of "2 or more tier types" therefore still holds 11 genes of no curated cluster in the runs that contain the three clusters, until part (b)'s per-run rule and part (c)'s split act.

**Not done / found.**

- A "Detector support" column in the web gene table: card T467 (`todo`), with part (b)'s `in_core`.
- `ReportMetadata` in `web/src/types/bgc.ts` does not name `gene_support` yet (see above); `GeneSupportMetadata` is declared and tested.
- The antiSMASH protocluster each gene sits in (part (c)'s candidate split points) is not recorded: the JSON areas carry `protoclusters` with `core_start` / `core_end`, read by no parser. Part (c) adds it.
- The vector is not in the BGC Annotate exports, the TSV or the GFF3 (see "Exports").
- Overlap with T452 (parallel edits of `consolidation/models.py` metadata and the web): the one-line `ReportMetadata` type of `bgc.ts` and its pinned regex in `dataIngestion.test.mjs` were left alone on purpose; the model additions sit beside `GeneFeature`, and the report-metadata validator gained two lines.
- Tests that pin a whole `report.metadata` or whole genes now see two more keys: `tests/test_consolidation.py::TestStarfishCaptainReport::test_report_json_round_trips_the_candidate_captains` was the only one in the suite and was updated; the Af293 regression test of T449b / T459, when it compares gene or metadata dicts, must ignore `detector_support` and `metadata.gene_support` (they are the only keys that differ from the base).
