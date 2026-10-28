# T443 · BGC Mining: each consensus BGC gets a core extent and an envelope, split rules and evidence tiers

**Status:** parts (a) and (b) done (b: branch `t443b-core-extent-and-routing-switch`, this commit, stacked on PR #344 with `origin/main` merged; see Outcome, part (b): the core extent is recorded, Chemical Structure reads it with a switch, the 53 Af293 routes are the same under both scopes and the gliotoxin locus (CHEM-03) is NOT fixed by it; Chemical Classification's BGC-level tools are card T470; pytest, ruff, web tests and build as stated there; nothing rendered in a browser, no UI built); parts (c)-(d) todo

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

**Decision 57 of 2026-10-28 (PR #345):** "for the core's '2 or more detector types', antiSMASH's own CASSIS subregions are folded into antiSMASH (`rule_hmm`), as the tier does (on Af293 422 genes, not 709); CASSIS still refines the core through the clause 'the tightest prediction that holds a backbone gene'." Part (b) counts `tier_types` for the two-type clause accordingly. **The DMATS context role (Q9.5) is still the PI's**: part (b) leaves the DMATS role as it is (a DMATS core is classified by the routing mapping exactly as before; nothing here reads its context) and says so.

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

### Part (b): the core extent and the steps that read it (this commit)

**What was built.**

- `src/funsuite_bgc_np/consolidation/core_extent.py` (new): the one place of the rule (`CORE_RULE_VERSION = "1"`, `core_rule_version()` = `1:k2g2b1`: the rule and its constants), `compute_core_extent` (pure), `apply_core_to_genes`, `gene_scope_view` / `gene_scope_loci` (what a step reads), `core_extent_metadata`. `consolidation/merger.py` writes, for every BGC, `envelope` and `core` and `in_core` / `core_basis` on every gene's `detector_support`; `etl.py` writes `metadata.core_extent` and six `core_*` TSV columns (after the captain's five and before BGC Annotate's, only for a report with a core). `consolidation/detector_support.py`: `_membership` is public (`membership_ways`).
- `models.py`: `EnvelopeExtent`, `CoreRun`, `CoreBoundarySource`, `CoreExtent`, `CoreExtentMetadata`, `CoreBasis`, `CoreSource`, `GeneScope`, `CORE_EXPORT_FIELDS`; `GeneSupport.in_core` / `core_basis` (validated together); `ConsolidatedBGC.envelope` / `core`. Contract in the other places: `web/src/types/bgc.ts`, `docs/data_dictionary.md` (§1.C, §1.H, §2, §2.B to §2.F, §3, §3.A, §7.B, §7.D), `docs/bgc_mining.md` §4.2.2, `web/src/tests/dataIngestion.test.mjs` (a new `describe`, 6 tests).
- `defaults.py`: `TOOL_DEFAULTS["core_extent"] = {"min_detector_types": 2, "run_gap_genes": 2, "backbone_in_core": True}`, a `FIXED_SECTIONS` entry.
- Chemical Structure: `funsuite chemical-structure --gene-scope {core,envelope}` (`cli.py`), `ChemicalStructurePredictor(gene_scope=)` (`chemical_structure.py`: `_scope_loci`, `_scope_record`, `_scope_summary`; the nominations of `routing_evidence.harvest_core_evidence(loci=)`, the domains of `_specificity_domains`, the modules of `RaichuRunner.build_cluster_from_region(gene_loci=)`), Snakemake (`chemical_structure.gene_scope`: `CONFIG_SECTION_KEYS`, `common.smk` parse-time check, `structure_strategies.gene_scope_cli_options` in the three strategies, `run_structure_prediction.py --gene-scope`, `config/config.yaml`, `config/README.md`) and the web job (`pipeline_runner.py`: `--gene-scope core` in the command, `metadata.parameters.chemical_structure.gene_scope` and `bgc_mining.core_extent`).
- Tests: `tests/test_core_extent.py` (46, heuristic tier: the rule on synthetic BGCs, 17 source mutants), `tests/test_chemical_structure_gene_scope.py` (19), `tests/test_af293_regression.py` `TestCoreExtent` (8, integration) with `tests/af293_metrics.py` `predicted_cores` and the floors; the older tests that pin a whole `metadata`, the TSV columns, the web command and the config message were updated (`test_consolidation.py`, `test_pipeline_runner.py`, `test_config_step_keys.py`, `test_gene_detector_support.py`).

**The rule and where I had to choose** (the plan §7 Q1; decisions 56 and 57; the numbers are provisional constants the PI can edit):

- **Clause 1** counts `tier_types` (decision 57). **Clause 2** is applied **per backbone gene**: for each gene a detector calls a core gene (`core_genes` or a `gene_annotations` entry with `is_core` of a detector's prediction, never CoreFinder's), the first source that holds it wins, in the order FunBGCeX (the tightest prediction: fewest genes of the BGC, then the shorter span, then the earlier start), antiSMASH's kept CASSIS prediction anchored on the gene (of several, antiSMASH's own order: the highest abundance, then the lowest motif score), then the first row of `cassis.pl`'s table (an icsbgc locus `cassis.pl` delimited is that prediction). "The tightest prediction that holds a backbone gene" is read per backbone gene because a BGC can hold several (`BGC_050` has seven); the card's singular could also mean one prediction per BGC or per run, which would leave the other backbone genes' clusters out. **Verified in upstream's source (2026-10-28):** `ReproducipleScripts.md` of `gnick18/Fungal_ICSBGCs` at `a03dc79`, lines 1188-1189: `firstGene = str(predictionTSV.iloc[0,4]).split('+')[0]`, `lastGene = str(predictionTSV.iloc[0,5]).split('+')[-1]`, "Grabbing the first row as that is the best hit": the first row of `<anchor>_all_predictions.csv`, which is not the cluster with the most genes that T369 keeps as the anchor's `CASSIS` record (so it is never "the widest").
- **Clause 3 (`backbone_gene`) is mine, not the decision's text**: a backbone gene is in the core even when no second type and no prediction supports it. Without it a BGC of one detector with no CASSIS or FunBGCeX prediction around the backbone gene has an empty core: 0 of 53 on Af293, **5 of 39 on Rickiella** (no CASSIS, no f-BGM). It changes no Af293 gene. `backbone_in_core` (a third constant, on) switches it off; **for the PI: keep it, or the text as given?**
- **"Unsupported" and the run gap:** a gene meeting no clause is unsupported; two core genes with at most `run_gap_genes` (2) unsupported genes between them are one run and those genes join the core (`gap_bridge`); a larger gap starts a new run (BGC_050: 2 runs, `BGC_002`: 2). A BGC keeps its runs (splitting is part (c)). The gap rule rests on the card's sentence; bridging (the gap genes join the core) is my reading, so that `in_core` and the core's extent say the same genes.
- **Empty core:** `status` `empty` with the reason, no run and no extent; never the envelope. What a step reads is the step's rule: Chemical Structure reads an empty core as empty (no core protein, recorded), a report with no core at all (written before part b) is read whole and the record says so (`metadata.gene_scope.reason`).
- **The numbers live in `TOOL_DEFAULTS` as a `FIXED_SECTIONS` constant, not a config key:** the PI edits the table (decision 56: "may revise a number without a code change"), a run cannot vary them (so no two runs of one genome disagree about a core), the web job takes no threshold (decision 21), and the version `1:k2g2b1` moves with each number. The one config key is the **switch** (`chemical_structure.gene_scope`), a user's choice, not a calibration.
- **Contig edge:** `true` when the extent starts at base 1 or ends at the contig's last base (the length of the assembly's record), `false` when the length is known and it touches neither, `null` when it starts after base 1 and no length is known. Per envelope, core and run.
- **Starship captains** are flagged (`core.starship_captain_genes`: the genes of the BGC starfish called candidate captains) and never excluded; none of the 15 Af293 captains is excluded by anything here.
- **Exports:** the TSV (and BGC Annotate's annotated TSV, built on it) gets six columns after the captain's five (columns 23 to 28; BGC Annotate's follow, so the annotated TSV is still the consolidated one with its columns appended), only for a report with a core; checked on Af293 against part (a)'s tree: the first 22 columns of every row are identical, the GFF3 and both GenBank files are byte-identical, and the JSON equals part (a)'s once `core`, `envelope`, `in_core`, `core_basis` and `metadata.core_extent` are removed (+0.19 MB at `indent=2`). The GFF3 and GenBank are byte-identical (the vector and the core are not in them): a per-gene `in_core` attribute and the web column belong to T467.

**What each step reads.** BGC Annotate: the envelope, unchanged (it has no scope option). Chemical Structure: the core by default (above), with `--gene-scope envelope` back. Chemical Classification and Bioactivity & Properties: their SMILES-based work follows Chemical Structure; BGC-MAC and CHAMOIS read the envelope's region GenBank and the scope is not carried into their reports: **card T470** (it needs part (c)'s split, or a decision on a core with several runs, for the slice). I stopped there rather than half-wire Step 4.

**Verification.**

- Af293 (`results/GCF_000002655.1`, the tool directories of part (a), `funsuite consolidate --assembly data/genomes/GCF_000002655.1 --skip-mibig-blast --run-corefinder` with the BiG-SCAPE and CoreFinder runs of the real tree reused, 5 s for the merge; `PYTHONHASHSEED=0`; code from this worktree, asserted): 53 BGCs, 1,066 genes. **The envelope, the genes and every older field are those of part (a)** (checked: only `core`, `envelope` and the two new gene fields are new). The core holds **484** genes (median 8 a BGC against 22), 51 BGCs have one run and 2 have two (`BGC_050`: 2,961-49,410 with 18 genes = fumitremorgin and its neighbours, and 79,285-149,248 with 26 = fumagillin, pseurotin and the genes of `BGC53` and `BGC54`; `BGC_002`), no core touches a contig end (3 envelopes do), no core is empty. Bases of the 484: 418 meet clauses 1 and 2, 39 clause 2 alone (FunBGCeX), 21 through antiSMASH's CASSIS around the backbone gene of an antiSMASH-only BGC (`BGC_004`, `BGC_021`, `BGC_048`), 4 clause 1 alone, 2 `gap_bridge`, **0 clause 3 alone**; the tightest source of the 79 backbone genes: FunBGCeX 75, antiSMASH CASSIS 4, `cassis.pl` 0 (no standalone CASSIS run on this tree; its path is covered by synthetic tests).
- **Against the ground truth (in-sample: Af293 is in MIBiG, FunBGCs and f-BGM's training data; this is the regression fixture, the calibration is the held-out genomes, T441).** Median Jaccard of the 19 boundary-scored clusters with their best core **0.600** (envelope 0.259, the plan's criterion is 0.60 or more); the 21 backbone genes' clusters are all detected (**backbone recall loses nothing**); under-extension 4 of 158 genes (**2.5 %**, ceiling 10 %: trypacidin 1, sartorypyrone 3, antiSMASH-only genes outside every prediction around the backbone); no characterised cluster is split across cores; the supercluster is still one BGC (**one merge**, the part-(c) xfail), but its core has two runs and the fumitremorgin backbone is in a different run from fumagillin's and pseurotin's. Per cluster, envelope Jaccard to core Jaccard: gliotoxin 0.351 to 0.650, fumagillin 0.259 to 0.341, pseurotin 0.103 to 0.136, fumitremorgin 0.155 to 0.205, helvolic acid 0.600 to 0.900, trypacidin 0.467 to 0.867, DHN melanin 0.222 to 0.429, fumiquinazoline 0.185 to 1.000, hexadehydroastechrome 0.258 to 1.000, fumisoquin 0.318 to 0.778, fusarinine/TAFC 0.176 to 0.200, endocrocin 0.167 to 0.333, neosartoricin 0.194 to 0.316, fumigaclavine 0.423 to 0.917, pyripyropene 0.333 to 0.600, sphingofungin 0.267 to 0.800, xanthocillin 0.350 to 0.700, fumivaline 0.125 to 0.444, sartorypyrone 0.290 to 0.300 (ferricrocin and fumigermin, backbone-only, 0.042 to 0.100 and 0.050 to 0.167). Sensitivity: `min_detector_types` 3 and `run_gap_genes` 0, 1, 3 leave the median at 0.600 (484, 482, 484 and 481 genes); `min_detector_types` 1 gives 1,038 genes and the envelope's median 0.259: **the FunBGCeX clause carries Af293, and clause 1 adds 4 genes beyond it.** Rickiella edulis (39 BGCs, 487 genes, no CASSIS and no f-BGM): the core holds 123 genes (median 2 against 12), every BGC has a core, 5 genes are core by `backbone_gene` alone (without it 5 BGCs would be empty).
- **CHEM-03 is not fixed, and no route moves.** Chemical Structure on both trees, base (`origin/t443a-per-gene-detector-support` at `5ee45e60`), `--gene-scope envelope` and `--gene-scope core` (`--skip-bgc-map --cpus 4`, 6 s, the interpreter of `funsuite-raichu` with the worktree's code): `structure_routes.tsv` and `stachelhaus_nn_predictions.tsv` are **byte-identical** across the three, and `chemical_structure.json` differs from the base's by the new `metadata.gene_scope` records only (54 of them: 53 records and the report; created_at aside). Rickiella: `structure_routes.tsv` identical under both scopes. The reason is structural: every protein the routing nominates is a backbone gene, and the core holds every backbone gene (it is the union of the genes with two types, the tightest prediction around each backbone gene and the backbone genes). The gliotoxin region `BGC_044` (37 genes, 2,273,973-2,410,042): its core is `AFUA_6G09580` to `AFUA_6G09770` (20 genes, 3 backbone genes: `AFUA_6G09610`, gliP and the terpene synthase `AFUA_6G09770`) because the terpene synthase has **three detector types** (antiSMASH, f-BGM `BGC_12` and FunBGCeX `BGC46`, "NRPS, chimeric TS", whose cluster holds both gliP and the terpene synthase), so no extent rule of this kind removes it. antiSMASH's `region004` has two protoclusters, an NRPS (core 2,339,537-2,359,124) and a terpene synthase (core 2,392,564-2,395,042): part (c)'s rule "antiSMASH protoclusters are always candidate split points" is what separates it. **So the xfail `test_the_gliotoxin_locus_keeps_the_route_its_cores_allow` stays `xfail(strict=True)`, its reason now names part (c) and says why**; `tests/test_chemical_structure_gene_scope.py` shows on the demo's `BGC_007` that a core without the terpene synthase would route the locus `A_ASSEMBLE` (and the envelope `B_CLASS` with `mixed_locus`), so the mechanism works. The fumagillin / pseurotin / fumitremorgin xfail is untouched (part (c)'s).
- `FUNSUITE_AF293_RESULTS=<tree> pytest tests/test_af293_regression.py tests/test_af293_metrics.py tests/test_af293_ground_truth.py -m integration`: 24 passed, 1 skipped (the RefSeq GFF3 variable), 2 xfailed (both part (c)'s).
- Gates: `ruff check src workflow tests` 0 findings; `python -m pytest -m "not integration" -q` (`PYTHONPATH=$WT/src`) 6101 passed, 114 deselected, 3 warnings (the base's 5728 plus T449 a/b, T452, T458 and this part's 65 new tests; the only failures of a first full run were two older tests that pin a whole `metadata` / the web command, updated); `npm --prefix web test` 1782 tests, 1764 passed, 18 skipped (no consolidated JSON), 0 failed; `npm --prefix web run build` passes; `snakefmt==2.0.3 --check workflow Snakefile` clean; `snakemake -n --configfile .tests/integration/config/config.yaml` plans the same jobs, and `--config 'chemical_structure={gene_scope: extent}'` stops at parse time naming the key; the source mutants of `core_extent.py` (17: no tier fold, widest instead of tightest, any anchor's CASSIS, reversed source order, the kept `cassis.pl` cluster instead of the first row, no `A+B` reduction, run gap off by one, no bridging, `backbone_in_core` ignored, an annotator's call counted, a dropped CASSIS subregion used, lowest abundance, an empty core widened to the envelope, captains excluded, a start tie-break, any icsbgc delimitation, a version that ignores a constant): 17 of 17 killed after one test was added for the start tie-break (16 of 17 first).
- Old reports: the Af293 and Rickiella consolidated JSON written by part (a) load with the branch's models (`core` and `envelope` `None`, every gene's `in_core` and `core_basis` `None`); `gene_scope_view` reads them whole with the reason; `tests/test_core_extent.py` pins it.

**Not done / found.**

- No UI: the BGC page does not show the core extent, and the Genes tab has no `in_core` / support column (card T467, `todo`, now has the core to show). `ReportMetadata` in `bgc.ts` does not name `core_extent` yet (the first view that reads it adds it).
- **Chemical Classification and Bioactivity & Properties** do not read the core themselves, and BGC-MAC and CHAMOIS read the envelope's GenBank: **card T470**.
- Not scoped in Chemical Structure, said in `docs/chemical_structure.md` §4.13: BGC-MAP (it scores the SMILES against the region GenBank), the RiPP precursor hunter (it reads the region GenBank for precursor ORFs), the analog hit, the hint, and the standalone `funsuite maspr`.
- **The Q9.5 DMATS context role is the PI's: not touched.**
- The decision for the PI above (clause 3), the per-backbone-gene reading of clause 2, and that on Af293 the core is the FunBGCeX prediction around the backbone genes with clause 1 adding 4 genes: calibrate on the held-out genomes before calling either default.
- `origin/t443a-per-gene-detector-support` moved (T452 was merged into it) while this card ran: the branch merges `origin/main` (`78737f4e`, T449 b and T459) and the new `origin/t443a` (`5ee45e60`); the Chemical Structure A/B above was re-run on the merged code.
