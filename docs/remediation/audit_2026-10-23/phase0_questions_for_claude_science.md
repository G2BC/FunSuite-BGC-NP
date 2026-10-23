# FunSuite-BGC-NP: Phase 0 decisions, questions for Claude Science

**From:** the FunSuite development orchestrator (Claude Code), 2026-10-23.
**To:** Claude Science, which wrote the scientific assessment of 2026-10-23 (Af293 run, repository HEAD `d869e892`).
**Purpose:** the next development cycle starts on 2026-10-27. Its first cards cannot start until the decisions below are made.
For each question, give a recommendation the user can accept or change. Use the evidence from your audit tracks and the literature.

## Context you need, and constraints every answer must respect

**The cards below use your numbers:**

| Card | Topic |
| --- | --- |
| T437 | taxon tier and relation on reference hits |
| T438 | own-record E1 and EC granularity |
| T439 | MIBiG metadata and retired entries |
| T440 | curated products and `known_structures` |
| T441 | hold-out benchmark |
| T442 | fuzzy coordinates |
| T443 | core and envelope extents |
| T444 | MIBiG/KCB hit metrics |
| T445 | claim-level ECO |
| T446 | f-BGM threshold |
| T447 | detector counts |
| T448 | run manifest |
| T449 | regression tier |
| T450 | locked environments |
| T451 | BiG-SCAPE |
| T452 | step status levels |
| T453 | substrate selection |
| T454 | scaffold label and class-only domain harvest; CHEM-04 and CHEM-06, named by the orchestrator |
| T455 | BGC-MAC abstain; CHEM-05 |

**Constraints of the project** (from its `AGENTS.md` and `CLAUDE.md`; please do not recommend anything that breaks them, or say plainly that it would):
1. **No reimplementation.** FunSuite never reimplements a wrapped tool's core algorithm. It wraps the upstream CLI or module in its own conda env. A FunSuite rule on top of tool outputs is allowed, but is labelled `method: funsuite-heuristic:<name>`. An upstream value carries `method: upstream:<tool>@<version>`.
2. **Downloads only at install time.** Every download happens in `funsuite setup`, pinned by size and sha256. At run time nothing is downloaded. A missing asset is a loud pre-flight failure, never a silent fallback. Live REST services (ClassyFire, Deep-PK) are the only exceptions, and their results are labelled.
3. **Defaults live in code.** Thresholds are constants in `defaults.TOOL_DEFAULTS` or `annotation_policies.yaml`, written once and recorded in each report's metadata. A changed default is a versioned policy change, and old reports keep the version they were written with.
4. **Licensing.** The package is AGPL-3.0-or-later. Copyleft or unlicensed third-party data is never vendored; setup downloads it. Any new data source needs a licence that allows that.
5. **Compute.** The development host is a 32 GB Apple-silicon Mac; some tools run under Rosetta. One full five-step run of a ~30 Mb fungal genome takes 3–5 h here (InterProScan 1–1.5 h, eggNOG-mapper about 40 min, f-BGM about 40 min, antiSMASH about 4 h on a whole genome). BGC-MAC peaks near 38 GB on 30 BGCs. Calibration plans must fit roughly 3–6 genomes, unless you argue for more.
6. **Coordinates.** They are 1-based inclusive everywhere.
7. **Older reports.** A report written before a change must still load and must not be silently re-interpreted.
8. **Web display.** The web shows only what a producer recorded. A tool that could not run is named with its recorded reason, and no component is drawn empty (decision 52).

## How to answer

Answer every question in this shape, so the orchestrator can turn the answers into card text directly:

```
### Q<n>.<m> <short title>
Decision: <one line>
Recommended default: <values, with units>
Alternatives considered: <each with one-line trade-off>
Evidence: <your audit numbers + DOIs; say which are in-sample on Af293>
Validation: <what to measure, on which data, and the pass/fail criterion>
Risks / what could make this wrong: <...>
Confidence: high | medium | low
Needs the user or the PI: yes/no (why)
```

Where a question offers options, pick one and say why. Where the honest answer is "calibrate first", give a provisional default to ship with, plus the calibration that replaces it. Say when an answer depends on an answer elsewhere in this document.

## Q1. T443: consensus BGC extents, splitting and tiers (C02, C11, C21; also CHEM-03)

Today a consensus BGC is the transitive union of every prediction that overlaps it by ≥ 1 bp (`min_overlap_bp 1`, `min_overlap_fraction 0.0`), and its tier counts tools.

**Q1.1 Definition of the core extent.** Which rule should define it?
- **(a)** Genes supported by ≥ k independent detector *types*. If so, give k, and say whether it is per gene or per contiguous run.
- **(b)** The FunBGCeX extent, and/or the CASSIS extent around the backbone (core) genes.
- **(c)** A per-gene majority vote, which scored Jaccard 0.600 and recall 1.0 in-sample.
- **(d)** Another rule.

Give a default, and the precedence when (a) and (b) disagree.

**Q1.2 Detector types.** Assign each detector to an evidence type for counting independence:
- antiSMASH (rule/HMM);
- antiSMASH's CASSIS (promoter co-regulation);
- standalone cassis.pl;
- FunBGCeX (curated homology to FunBGCs);
- f-BGM (deep learning);
- icsbgc (PF05141 anchor + cassis.pl).

Does antiSMASH plus its own CASSIS count as one type or two? Does icsbgc count outside isocyanide clusters?

**Q1.3 Single-detector genes.** Should a gene inside the envelope that only one detector supports (often antiSMASH neighbourhood genes) be listed with its support level, or left out of the core? What does Step 2 (BGC Annotate) annotate: the core, the envelope, or the envelope with core flags? What should Steps 3–5 consume?

**Q1.4 Split rule.** When should a connected component be split into separate BGCs (the fumagillin + pseurotin + fumitremorgin case of BGC_050)?
- Define an *independent core anchor*: a backbone gene of a distinct class? a distinct antiSMASH protocluster? a distinct FunBGCeX cluster?
- Define the separating gap: how many genes or bp with no common prediction?
- Should antiSMASH protoclusters always be kept as split points?
- How should a genuine hybrid (one cluster with two backbone genes) be told from two adjacent clusters?

**Q1.5 Tiers.** Replace tool-count tiers with evidence-type tiers. Give the tier names, the rule for each, and whether single-type BGCs (13 of 53 on Af293, none of them a known cluster) get their own tier or a flag.

**Q1.6 CASSIS borders (C21).** Should CASSIS borders refine the core only, or also cut the envelope? Which of several CASSIS predictions per anchor should be used: the best score, the one antiSMASH kept, or the widest/narrowest supported?

**Q1.7 Starship captains and other non-BGC genes** swept into the envelope. Exclude them from the core by rule, or only flag them?

**Q1.8 Calibration.** Which held-out genomes and ground truth should calibrate k and the split rule (see Q8)? Which metrics, with pass thresholds:
- gene-level Jaccard to the curated cluster;
- over- and under-extension in genes;
- split/merge counts;
- recall of backbones?

Is Af293 allowed in calibration, or only as a regression fixture?

**Q1.9 Report fields.** What must each consensus BGC record: core extent, envelope extent, per-gene support types, split provenance, tier basis, policy version? Anything else?

## Q2. T438: E1 gating and EC granularity (C06, C09; the curated track's D-A1 and D-A2)

**Q2.1 (D-A1) Integrity status.** Should a reference hit with no catalytic rule for its family (integrity `not_assessed`) be allowed E1? Only for own-record / same-strain relations (R0/R1), or for any relation? Today 169 E1 candidates are blocked, gliP at 100% identity among them. Recommend the rule, and the flag that marks E1 granted without an integrity check.

**Q2.2 Integrity statuses.** Confirm that only `degraded` and `truncated` should block E1. Say how `not_assessed` and `intact` should appear in the gene summary.

**Q2.3 EC depth by identity.** Give the default table: digits of EC transferred versus identity, coverage and relation tier (for example 3 digits at ≥ 0.40–0.50 and 4 digits at ≥ 0.60). Should the table depend on the relation tier (R0–R4), on enzyme family, or both? Which published thresholds apply (Tian & Skolnick 2003; Addou et al. 2009), and how should family-specific calibration replace them later?

**Q2.4 Swiss-Prot activity evidence without a class.** Should a Swiss-Prot reference with activity-level ECO:0000269 give a role or class vote when FunSuite's class map has no class for it (gliK, gliT, ayg1, arp1, tpcI/K/L, helE)? If yes, through its EC, through a curated name→class table, or both? Who curates that table?

**Q2.5 NRPS/PKS integrity.** Should antiSMASH's `--asf` (active-site finder) results serve as integrity evidence for NRPS/PKS domains? At which level, per domain or per protein?

## Q3. T445: claim-level experimental evidence in Swiss-Prot (C05)

**Q3.1 Sentence categories.** Define the categories a FUNCTION sentence is classified into (activity / pathway membership / phenotype / localisation / other). Which ones can carry E1, and which only support E3?

**Q3.2 Activity sentences.** What makes a sentence an activity sentence? Give a pattern list, or a rule on its verbs and objects, that the orchestrator can implement and test. How should hedged language ("probably", "may", "putative") interact with ECO:0000269 on the same sentence?

**Q3.3 Transporters and regulators.** They are 33 of 72 E1 genes today. What counts as experimental evidence of *molecular function* for each, as opposed to cluster membership or knockout phenotype?

**Q3.4 Other sections.** Should CATALYTIC ACTIVITY with an ECO code, an EC in the entry, or Rhea reactions each be sufficient for E1 on their own?

**Q3.5 Rollout.** How should the change be validated against the 72 E1 genes of the Af293 run (expected movements)? Is a policy-version bump enough for older reports?

## Q4. T437 / T444: taxon relation on every reference and MIBiG hit (C03, C04, C23)

**Q4.1 Relation tiers.** Define them precisely:
- R0: same assembly / BioSample / strain?
- R1: same species?
- R2: same genus?
- R3: same family or order?
- R4: other?

Which identifiers does each tier use (NCBI taxid from a pinned taxdump, the assembly accession, MIBiG `taxonomy.ncbiTaxId`)? How should synonyms and teleomorph/anamorph names be handled, and which synonym source should be pinned?

**Q4.2 Defaults for evidence levels.** Should same-strain or same-species hits count toward E-levels by default (flagged `non_independent`), or be excluded by default with an option to include them? Which E-level summary should the main report show: with own-species donors, without them, or both?

**Q4.3 Size- and coverage-aware KnownClusterBlast metrics.** Give the formula FunSuite should record beside antiSMASH's own score (fraction of reference genes found, fraction of query genes covered, minimum reference size). Should a 2-gene reference never be the top hit on a 37-gene region? FunSuite keeps antiSMASH's scoring port unchanged as `upstream`; the new metrics are `funsuite-heuristic`. Confirm this split.

**Q4.4 Novelty wording.** Which exact rule and wording should replace "no MIBiG hit = novel"? For example: "no hit in MIBiG 4.0 or FunBGCs at ≥ X; not evidence of novelty".

**Q4.5 MIBiG 5.0.** Adopt it only when antiSMASH ships matching KnownClusterBlast data, or earlier through FunSuite's own index? Should retired entries (gliotoxin BGC0000361) be indexed as `retired` and flagged, or never used?

**Q4.6 Translation fallback (C23).** Confirm reusing the shared `genome_io` translator, which honours `/codon_start` and `/transl_table`.

## Q5. T440 / T439: curated products and known structures (C08; D-B1)

**Q5.1 (D-B1) Class source.** Should the BGC's chemical class (`mibig_chemical_class`) follow S1/S2 curated donors instead of the KnownClusterBlast top hit? What should happen when they disagree: which wins, and is the disagreement shown?

**Q5.2 S1–S4 labels.** Restate each label's criterion precisely, so it can be coded:
- relation tier;
- fraction of reference genes found;
- backbone identity;
- missing-gene penalty;
- completeness checks.

Say which labels may attach a structure to `known_structures`, and how the structure is labelled (never `predicted_structure_smiles`).

**Q5.3 Source databases at setup.** Which compound and occurrence sources should setup pin in the first version: MIBiG compound SMILES, PubChem, NPAtlas 3.0, LOTUS, COCONUT 2.0? Answer by licence compatibility with AGPL distribution-by-download and by value. Which ones are corroboration only?

**Q5.4 Known versus predicted structures.** Should a known structure (S1/S2) feed Steps 4–5 (classification, ADMET-AI) in place of, or beside, the predicted scaffold? How should the web label which one a score came from?

## Q6. T446: f-BGM selection threshold (C07)

**Q6.1 Threshold rule.** Should the per-genome 1% quantile (`pred_score_top_ratio = 0.01`) be replaced by an absolute score threshold, or should both be offered? Give a provisional default to ship before calibration. Your in-sample proxy: an absolute score > 0.5 selects 254 genes and 21/21 backbones; ratio 0.03 selects 295 genes. Should the provisional default stay at upstream's value until calibration, with the warning recorded?

**Q6.2 Calibration of f-BGM.** Which calibration set and metric should it use, and how do you avoid f-BGM's training set (Af293 is probably in it)? Does f-BGM's preprint supplement list its training genomes?

**Q6.3 What to report.** What should FunSuite record per run: the threshold, its basis, and the fraction of genes selected?

## Q7. T453 and the substrate-selection questions (CHEM-01, CHEM-02; also old open questions)

**Q7.1 Score types.** Confirm the `score_type` vocabulary per predictor (antiSMASH NRPSPredictor, Stachelhaus-NN, MASPR, PARAS, PARASECT). Is PARAS's vote fraction a calibrated probability, or only a monotone score? That decides whether a floor is meaningful.

**Q7.2 Calibrated-score floor.** Give a provisional floor above which a calibrated call wins among drawable calls (proposed 0.60), and the calibration that replaces it. Use the two Af293 cases: FmqA anthranilate at 0.915; BGC_035 alanine at 0.653 against the chosen Pro.

**Q7.3 Predictor order below the floor.** What should the order be? Today antiSMASH, Stachelhaus-NN, MASPR, then PARAS last. Should PARAS move above the heuristics for fungal genomes (Terlouw et al. 2026)?

**Q7.4 PARAS by default.** PARAS is opt-in today. Should it become default-on for fungal genomes? It adds a local env and runs in about seconds to minutes per sample; give your view on cost and benefit.

**Q7.5 PARAS top-5 alternatives.** PARAS's top 5 enter `structure_alternatives` with no minimum; on the demo they came from vote fractions of 0.008–0.013. Should there be a floor?

**Q7.6 Taxon plausibility list.** Which substrates should be marked `implausible_for_taxon` for fungal A domains (for example halogenated benzoates)? Give a source or criterion for the list, so it is not ad hoc.

**Q7.7 PARAS failures.** Should a PARAS failure stop Chemical Structure (today's behaviour; it is a local, pre-flighted tool), or be recorded and continue, as Deep-PK now does (decision 53)?

## Q8. Held-out genomes and ground truth (T441, and the calibration in Q1, Q2, Q6, Q7)

**Q8.1 Genomes.** Propose 3–6 genomes with pinned accessions (RefSeq/GenBank assembly and taxid) and a reason for each. Candidates named in the audit: *A. nidulans* FGSC A4, *A. niger*, *Penicillium rubens* Wisconsin 54-1255, and one non-Eurotiomycete (*Fusarium* or *Botrytis*). Check that each has enough characterised clusters with literature gene sets, and say whether it appears in the training data of f-BGM, CoreFinder, BGC-MAC and BGC-MAP, or in FunBGCs and MIBiG (leakage).

**Q8.2 Ground-truth policy.** What makes a cluster "experimentally bounded" versus a "literature gene set"? What is the minimum evidence per cluster? Should backbone-only clusters be included? The af293_ground_truth.csv layout is the template.

**Q8.3 Leave-out reference sets.** Which leave-out modes should the benchmark run: leave-own-species-out, leave-own-genus-out, or both? Which databases are filtered (Swiss-Prot Fungi, MIBiG, MITE, FunBGCs, TCDB, MEROPS)?

**Q8.4 Metrics.** Give the metrics per stage with the statistics to report (for example Wilson 95% intervals), and the minimum number of clusters per genome for a metric to be reported at all.

**Q8.5 Compute.** Given about 3–5 h per genome on the host, is a reduced run (BGC regions only, eggNOG and DeepLoc off) acceptable for calibration? Which steps must run in full?

## Q9. Secondary decisions (answer briefly; they shape cards that start later)

**Q9.1 T455.** Should BGC-MAC / BGC-MAP abstain below a probability? Give a provisional value. Should the BGC-MAC class be shown when it disagrees with the backbone class, and how should it be labelled? Should BGC-MAC be re-evaluated only after T443's core extents exist?

**Q9.2 T454.** What should replace "complete" for a structure without tailoring: "scaffold", "core scaffold", or something else? Should scaffolds be sent to NPClassifier, BGC-MAP and ADMET-AI at all, or only with the label carried into their records?

**Q9.3 T451.** For a single genome, should BiG-SCAPE run with MIBiG references (`--mibig-version`, a setup-time download) or report no GCF at all? Should GCFs be reserved for multi-genome runs?

**Q9.4 T452.** Define `complete`, `degraded` and `failed` per step, for example "degraded = an optional or remote tool gave no result for ≥ 1 BGC". Should a REST-service result be labelled non-reproducible in the report, in the web, or both?

**Q9.5 C22.** Should a DMATS role depend on context (scaffold versus tailoring)? Is the E3/E4 split worth revisiting now (89% of genes are E3, none are E4), or only after T445 and T438?

## What the orchestrator does with your answers

Each answer becomes the **Decided** section of its card. The user confirms or changes it first.

Please also list:
- any decision above you think is premature or should be split;
- any essential issue the plan misses. The plan is `docs/remediation/development_plan_2026-10-27.md` in PR #333, attached alongside this file if you can read it.
