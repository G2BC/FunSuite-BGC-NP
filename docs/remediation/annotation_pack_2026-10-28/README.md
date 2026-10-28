# Annotation pack 2026-10-28 — BGC Annotate improvements from the *R. edulis* comparison

> **Imported 2026-10-28 (board decision 58).** The pack's provisional ids T468, T469, T470, T472 and T473 were taken on the board, so they were renumbered: **T468 → T489** (ENZYME), **T469 → T490** (Swiss-Prot per-EC evidence), **T470 → T491** (MIBiG 5.0rc1), **T472 → T492** (KofamScan), **T473 → T493** (KO specificity and P4). T471 and T474–T488 keep their numbers. The board's own T468–T470, T472 and T473 are other cards. The task files are in `docs/remediation/tasks/`.

Written by Claude Science on 2026-10-28 against `main` `6121227e`, from:
- the comparison report `FunSuite_Step2_vs_Redulis_Methods_comparison.md` (v3);
- the 74-row table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv` (v2);
- the user's decisions of the same day.

**21 cards, T489–T488. Numbers are provisional:** the orchestrator renumbers if any is taken. The next free id after the pack is T494.

**Placement (U8):** the pack goes **in front of every other open card**. Insert it in `development_plan_2026-10-27.md` as a new section "0b. Annotation pack 2026-10-28" before §1, and copy `tasks/*.md` into `docs/remediation/tasks/`.

## Decisions (the user, 2026-10-28; board decision 58)

| | Decision |
| --- | --- |
| U1 | The improvement package WP1–WP9 of the comparison report is accepted. |
| U2 | EC consensus is essential in BGC annotation. More EC sources are useful, and an EC predictor (HIT-EC) joins the consensus, as in the *R. edulis* annotation (D5 resolved: `ec` = consensus only). |
| U3 | Product naming is high priority, after EC. Enzyme names come from a specialised enzyme database (ExPASy ENZYME); other products come from a ranked scientific method. **An input product other than 'hypothetical protein' / 'uncharacterized protein' keeps its original product and gene name.** |
| U4 | MIBiG moves to MIBiG 5 (5.0rc1 today, a flagged pre-release), with a **fungal** reference protein set (taxid 4751). KnownClusterBlast stays on antiSMASH's bundled 4.0 (decision 56). |
| U5 | Swiss-Prot stays **Swiss-Prot Fungi**. A same-day "Ascomycota only" instruction was withdrawn: the scope is Fungi for both Swiss-Prot and MIBiG 5. |
| U6 | DeepLoc 2.1 stays on **Fast**. A same-day "use Accurate" instruction was withdrawn: the ProtT5-XL encoder is 11.3 GB and needed a ≥ 24 GB VM in the *R. edulis* kit. |
| U7 | Not done: D2 (orthology-only genes capped at E4), D3 (MHR-only TF calls capped at E4), D6 (*R. edulis* as a validation genome). |
| U8 | This pack goes in front of all other open cards. |

## Order

| # | Card | Title | Lane | Effort | Depends on |
| --- | --- | --- | --- | --- | --- |
| 1 | [T477](../tasks/T477-merops-non-peptidase-homologues-are-not-peptidases.md) | MEROPS non-peptidase homologues (X.9nn) are not peptidases; S10 becomes an E2 source | Bugs | M | none |
| 2 | [T478](../tasks/T478-eggnog-cog-s-is-no-cog-assigned.md) | eggNOG 7's COG 'S' means "no COG assigned", not "Function unknown", and informs no level | Bugs | S | none |
| 3 | [T489](../tasks/T489-enzyme-nomenclature-pinned-with-ec-normaliser.md) | ExPASy ENZYME pinned by `funsuite setup`, with an EC normaliser and the IUBMB accepted names | EC | S–M | none |
| 4 | [T490](../tasks/T490-swissprot-fungi-per-ec-evidence-and-ko-xrefs.md) | Swiss-Prot Fungi reference build: per-EC evidence codes and KEGG cross-references | EC | M | none |
| 5 | [T471](../tasks/T471-hit-ec-ec-predictor-annotator.md) | HIT-EC v2.0.0 as a default EC-predictor annotator (supersedes T286's ML slot) | EC | L | T265 (runner) |
| 6 | [T492](../tasks/T492-kofamscan-annotator.md) | KofamScan annotator: KEGG orthologs under KO-specific adaptive thresholds | EC | M | T265 |
| 7 | [T493](../tasks/T493-ko-specificity-flags-and-corroborated-p4.md) | KEGG KO specificity flags (R1–R4), KO support (S1/S2) and a corroborated P4 | EC | M | T490 (KO cross-references), T492 (KofamScan) |
| 8 | [T474](../tasks/T474-ec-consensus-policy-p17.md) | EC consensus across independent method families (policy P17) | EC | L | T489, T490, T471; uses T492/T493 when present |
| 9 | [T475](../tasks/T475-gene-product-field-input-preserved.md) | Gene product in Step 2: an informative input product is kept, FunSuite names only the rest, in every export | Naming | M | none (T476 fills the predicted names) |
| 10 | [T476](../tasks/T476-predicted-product-names-policy-p18.md) | Predicted product names (policy P18): ENZYME names for enzymes, then a ranked evidence ladder | Naming | L (split at rung N4 if it grows) | T489, T474, T475; uses T493, T490 |
| 11 | [T491](../tasks/T491-mibig-5-0rc1-fungal-reference-set.md) | MIBiG 5.0rc1 (pre-release) fungal reference set for `reference_homology` | MIBiG | L | T458 (taxdump, done) |
| 12 | [T479](../tasks/T479-kcb-analogue-label-eligibility-and-one-to-one-similarity.md) | KnownClusterBlast analogue labels: eligibility, one-to-one similarity and the choice of analogue (from T444) | MIBiG | M | none |
| 13 | [T480](../tasks/T480-bgc-level-mibig-5-fungal-similarity-from-reference-homology.md) | BGC-level similarity to MIBiG 5.0rc1 fungal entries from the rows `reference_homology` already writes | MIBiG | M | T491, T479 |
| 14 | [T481](../tasks/T481-localisation-partial-sequence-flag-and-classical-secretion.md) | Localisation: a partial-sequence flag for DeepLoc Fast, a classical secretion class, an ER-retention rule and a calibrated GPI proxy | Localisation | M | none |
| 15 | [T482](../tasks/T482-deeptmhmm2-memory-preflight-emulation-record-and-signalp-mode.md) | DeepTMHMM2 memory pre-flight, emulation record and full-length check; SignalP mode as a constant | Localisation | S–M | none |
| 16 | [T483](../tasks/T483-go-hygiene-and-over-propagation-tags.md) | GO hygiene (pinned go-basic, alt_id, obsolete, do-not-annotate) and over-propagation tags | Orthology | M | none |
| 17 | [T485](../tasks/T485-transporter-calls-subject-coverage-tm-check-and-class-9.md) | Transporter calls: a subject-coverage floor, a capped call when no TM source ran, and TC class 9 as putative | Families | M | none |
| 18 | [T484](../tasks/T484-tf-and-fused-gene-model-review-flags.md) | Transcription-factor and fused-gene-model review flags (no level change) | Families | M | none |
| 19 | [T486](../tasks/T486-pf00135-carboxylesterase-catalytic-triad-rule.md) | A cited catalytic-triad rule for PF00135 carboxylesterases (and their α/β-hydrolase class) | Families | M | T477 |
| 20 | [T487](../tasks/T487-reference-homology-diamond-pin-and-eggnog-seed-identity.md) | Provenance: an exact DIAMOND pin for reference homology, eggNOG seed identity beside every KO statistic, the DIAMOND 2.1.24 exception | Provenance | S | coordinate with T450 (locked envs: an env-file change renames Snakemake envs) |
| 21 | [T488](../tasks/T488-low-severity-annotation-bundle.md) | Low-severity bundle from the comparison (tests, labels, small rules) | Provenance | M (split if it exceeds about ten files) | T477 (B12 part) |

**The EC deliverable is T474, and the naming deliverable is T476.** T475 can start at once: until T476 lands, uninformative inputs show "hypothetical protein".

## Lanes and shared files

These lanes can run in parallel:
- **Bugs:** T477, T478. Small, and they make the Af293 numbers that follow honest.
- **EC:** T489 → T490 → T471 → T492 → T493 → T474.
- **Naming:** T475 (any time) → T476 (after T474).
- **MIBiG:** T491 → T480. T479 is independent.
- **Localisation:** T481, T482.
- **Rest:** T483, T485, T484, T486 (after T477), T487 (with T450), T488.

The hot spots, which must be stacked or will meet textual conflicts:
- **`reconcile.py` and `annotation_policies.yaml`:** T489, T493, T474, T475, T476, T477, T478, T480, T484, T485. Stack them in the order T477 → T478 → T489 → T493 → T474 → T475 → T476 → T485 → T484 → T480. Each bumps the policy version.
- **`setup_tools.py`:** T489, T490, T491, T471, T492, T483.
- **`refhits_db.py`:** T490 → T491 → T487.
- **`consolidation/models.py`:** T474, T475, T480, T481.
- **New env files:** T471 (`hitec.yaml`) and T492 (`kofamscan.yaml`) are new, so they rename nothing. T487 edits `mibig_blast.yaml`; batch it with T450.

## Relation to the existing board

| Existing card | What changes |
| --- | --- |
| T286 (later: DeepECtransformer, CLEAN) | **Superseded in part by T471.** HIT-EC is the first member of P17's ML family; CLEAN and DeepECtransformer stay later, as further ML members. |
| T444 (MIBiG/KCB) | **Split.** The KCB metrics and eligibility go to T479 (decision 56's rule plus the 0.50 one-to-one floor); MIBiG 5 in `refhits` goes to T491. T444 keeps `self_match`/`conspecific_match`, the per-hit `data_version`, the translation fallback and the per-BGC search status. |
| T438 (E1 gating, EC depth) | The EC depth table (decision 56) is shared with T474's REF vote. Whichever card lands first creates `ec_depth_by_relation`. |
| T445 (claim-level ECO) | Reads T490's per-EC evidence codes. |
| T437 (taxon relation) | Refines T474's REF depth and T476's name transfer. Until it lands, the relation is `not_assessed` and the most conservative row applies. |
| T439 (retired MIBiG entries) | Still needed for retired entries; gliotoxin is active (BGC0003307) in 5.0rc1. T491 follows T439 for the 125 retired fungal entries. |
| T441 / T282 (calibration) | Calibrate: P17 per family and the consensus; the HIT-EC threshold; P18 name agreement; the GPI proxy (T481); the TCDB coverage floor (T485); the MIBiG label floors (T479/T480). |
| T449 (Af293 regression) | Its fixture changes: `ec`, the new `product` columns, the gliotoxin analogue, the MEROPS classes. Update it once, after T474–T480. |
| T450 (locked envs) | Batch T487's env-file edit with it. |
| T457 (eggNOG beta label) | Unchanged; T487 adds the DIAMOND 2.1.24 exception. |
| T284 (later: NR-PKS groups) | T476's N2 names HR versus NR from domains only; T284 refines later. |

## Not done, by decision or by the comparison's "do not transfer" list

The user's decisions: D2, D3, D6, DeepLoc Accurate, the Ascomycota-only scope.

From the comparison report §6:
- the Swiss-Prot 60/60/60 tier as E1;
- full Swiss-Prot as the E1 search space;
- excluding PANTHER GO;
- the three-source CAZy gate and the relaxed CBM threshold;
- the ConTP agreement gate;
- Nelson CYP naming against UniProt;
- TMbed in place of DeepTMHMM2;
- NetGPI;
- `--cb-subclusters`;
- EffectorP;
- sensitive thresholds inside the KCB port;
- DIAMOND 2.2.8 inside the eggNOG env.

## Effort

At the plan's scale (S 30–60 min, M 1–2 h, L 3–6 h):
- **Cards:** 4 L, 13 M, 2 S–M, 2 S, about 41 agent-hours.
- **Merge rounds:** about 6, about 4.5 h.
- **Total:** about **45 agent-hours**, roughly 1.5–2 weeks of calendar time with 3 parallel agents.
- **Compute:** Af293 Step 2 re-runs (reconcile on cached rows takes minutes), HIT-EC (minutes), KofamScan (to be measured), the GPI-proxy calibration run of DeepLoc Fast, and the MIBiG 5 setup build (29 NCBI records).

## Measurements the cards rest on (Claude Science, 2026-10-28)

- **Swiss-Prot Fungi 2026_03** (FunSuite build): 38,451 entries; 12,724 experimental; 17,090 with an EC. 35,345 are Ascomycota, counted with the pinned taxdump 2026-10-01.
- **MIBiG 5.0rc1** (`mibig_json_5.0rc1.tar.bz2`, 701,537 bytes, md5 `6fac5c0887854baca0f459b3e922a3bf`, the only MIBiG 5 file on `dl.secondarymetabolites.org`):
  - 3,173 entries, 2,598 active, 452 active fungal;
  - 423 of those have loci identical to 4.0 (3,999 proteins from `mibig_prot_seqs_4.0.fasta`, md5 `1dd73356e63d6ba3507f9199cfd22e1c`);
  - 29 need NCBI translations (279 proteins in the *R. edulis* build).
- **HIT-EC v2.0.0:** `model.ckpt` 445,155,959 bytes, sha256 `f9e84975d7e06dbd2fd96e218ddad37fdab51c4ff2ee6d10b65b58b8fcbc9da8`; *R. edulis* run 0.249 s per 1,023-aa window on 3 threads; code licence MIT.
- **ExPASy ENZYME:** CC BY 4.0 (`enzyme.get`).
- **ProtT5-XL-UniRef50** (commit `973be27c`): `pytorch_model.bin` 11,275,562,724 bytes. This is the reason for U6.
- **Af293 Step 2 output** (23 Oct 2026):
  - 332 of 1,066 genes carry `ec`;
  - 795 informative and 271 uninformative input products (quick regex);
  - 14 of 27 MIBiG top hits pass the label rule;
  - 5 of 29 MEROPS best hits are non-peptidase homologues.

## Methods text (draft for the FunSuite paper; fill in the measured numbers when the cards land)

**EC numbers.** Enzyme Commission numbers were assigned to BGC proteins by consensus across independent method families:
- orthology: eggNOG-mapper 3.0.0-beta6 with eggNOG 7.0.0, and KofamScan 1.3.0 (Aramaki et al. 2020) under KO-specific adaptive thresholds, counted together as one vote;
- characterised-reference homology to UniProtKB/Swiss-Prot Fungi (UniProt Consortium 2025), with the transferred EC depth limited by taxonomic relation and sequence identity;
- the hierarchical transformer predictor HIT-EC v2.0.0 (Dumontet et al. 2026);
- for carbohydrate-active enzymes, the EC annotations of CUPP groups and dbCAN-sub subfamilies (Barrett & Lange 2019; Zheng et al. 2023).

Every EC was normalised to the ExPASy ENZYME release of <date> (Bairoch 2000): transferred numbers were followed to a single active target, and deleted or ambiguous numbers were dropped. An EC node was accepted when at least two families supported it or a descendant of it. Complete ECs were reported, plus sub-subclass ECs with no accepted complete EC below them. ECs inconsistent with every protein class reached by the gene, or carried by a domain whose catalytic residues were degraded, were rejected.

The rule follows evidence that EC transfer is unreliable at moderate identity (Rost 2002; Tian & Skolnick 2003) and that homology and machine-learning predictors assign ECs to proteins whose active sites have been destroyed (Sartori et al. 2026, preprint). Independent benchmarks of EC predictors (Davoudi et al. 2026) motivated requiring agreement rather than trusting a single predictor.

**Product names.** A product name supplied in the input annotation was kept unchanged unless it was uninformative ('hypothetical protein', 'uncharacterized protein' and equivalents); FunSuite assigned no gene symbols. Other proteins were named by the first applicable rule of a ranked ladder:
1. the IUBMB accepted name of the consensus EC from ExPASy ENZYME. For scaffold-forming synthases this was used only when a close characterised reference supported the complete EC, because their serial EC names denote one product;
2. a domain-architecture name for core biosynthetic enzymes;
3. the name of a characterised Swiss-Prot reference, with pathway-specific names transferred only from the organism's own record;
4. a curated-family name (TCDB, CAZy, MEROPS, transcription-factor DNA-binding domain, cytochrome P450, or a reviewed enzyme-class name);
5. a KEGG orthology definition supported by two sources (Kanehisa et al. 2025);
6. an InterPro family or domain name (Blum et al. 2025);
7. 'hypothetical protein'.

Names were formatted according to the International Protein Nomenclature Guidelines.

**Reference sets.** Characterised references were UniProtKB/Swiss-Prot Fungi (release <2026_03>), MIBiG 5.0rc1 fungal entries (a pre-release; Zdouc et al. 2025 for MIBiG 4.0), MITE and FunBGCs. Because MIBiG 5.0rc1 provides no protein FASTA, its fungal protein set was built at installation. Entries with loci unchanged from MIBiG 4.0 took the 4.0 proteins; the others took CDS translations of their NCBI records, checked against a committed content manifest.

**BGC similarity to characterised clusters.** Similarity to a MIBiG entry was the fraction of reference genes in a one-to-one, maximum-cardinality bipartite matching between BGC and reference genes (Hopcroft & Karp 1973). A "<compound>-like" analogue required a reference of at least three genes, at least 50% one-to-one similarity and a matched core gene.

**Secretion.** A protein was called classically secreted when it carried a SignalP 6.0 Sec/SPI signal peptide (Teufel et al. 2022) and none of the following: a transmembrane helix after the cleavage site, a GPI-anchor proxy calibrated against experimentally annotated fungal GPI proteins, or a C-terminal [HKR]DEL ER-retention signal (Munro & Pelham 1987; Pelham et al. 1988). Subcellular localisation used DeepLoc 2.1 (Ødum et al. 2024) with its Fast model; predictions from less than half of a protein's sequence were flagged.

## References (verified)

DOIs come from the *R. edulis* project's Crossref-checked reference table, except the two marked otherwise.

- Aramaki et al. (2020). KofamKOALA: KEGG Ortholog assignment based on profile HMM and adaptive score threshold. *Bioinformatics* 36:2251-2252. https://doi.org/10.1093/bioinformatics/btz859
- Bairoch (2000). The ENZYME database in 2000. *Nucleic Acids Research* 28:304-305. https://doi.org/10.1093/nar/28.1.304
- Barrett & Lange (2019). Peptide-based functional annotation of carbohydrate-active enzymes by conserved unique peptide patterns (CUPP). *Biotechnology for Biofuels* 12:102. https://doi.org/10.1186/s13068-019-1436-5
- Barrett et al. (2020). Conserved unique peptide patterns (CUPP) online platform: peptide-based functional annotation of carbohydrate active enzymes. *Nucleic Acids Research* 48:W110-W115. https://doi.org/10.1093/nar/gkaa375
- Blum et al. (2025). InterPro: the protein sequence classification resource in 2025. *Nucleic Acids Research* 53:D444-D456. https://doi.org/10.1093/nar/gkae1082
- Blum et al. (2026). InterProScan 6: a modern large-scale protein function annotation pipeline. *Bioinformatics Advances* 6:vbag141. https://doi.org/10.1093/bioadv/vbag141
- Davoudi et al. (2026). EC-Bench: a benchmark for enzyme commission number prediction. *Bioinformatics Advances* 6:vbag004. https://doi.org/10.1093/bioadv/vbag004
- Drula et al. (2022). The carbohydrate-active enzyme database: functions and literature. *Nucleic Acids Research* 50:D571-D577. https://doi.org/10.1093/nar/gkab1045
- Dumontet et al. (2026). Trustworthy prediction of enzyme commission numbers using a hierarchical interpretable transformer. *Nature Communications* 17:1146. https://doi.org/10.1038/s41467-026-68727-3
- Elnaggar et al. (2022). ProtTrans: Toward Understanding the Language of Life Through Self-Supervised Learning. *IEEE Transactions on Pattern Analysis and Machine Intelligence* 44:7112-7127. https://doi.org/10.1109/TPAMI.2021.3095381
- Gene Ontology Consortium (2023). The Gene Ontology knowledgebase in 2023. *Genetics* 224:iyad031. https://doi.org/10.1093/genetics/iyad031
- Hopcroft & Karp (1973). An $n^{5/2} $ Algorithm for Maximum Matchings in Bipartite Graphs. *SIAM Journal on Computing* 2:225-231. https://doi.org/10.1137/0202019
- Kanehisa & Sato (2020). KEGG Mapper for inferring cellular functions from protein sequences. *Protein Science* 29:28-35. https://doi.org/10.1002/pro.3711
- Kanehisa et al. (2025). KEGG: biological systems database as a model of the real world. *Nucleic Acids Research* 53:D672-D677. https://doi.org/10.1093/nar/gkae909
- Munro & Pelham (1987). A C-terminal signal prevents secretion of luminal ER proteins. *Cell* 48:899-907. https://doi.org/10.1016/0092-8674(87)90086-9
- Ødum et al. (2024). DeepLoc 2.1: multi-label membrane protein type prediction using protein language models. *Nucleic Acids Research* 52:W215-W220. https://doi.org/10.1093/nar/gkae237
- Pelham et al. (1988). Sorting of soluble ER proteins in yeast. *The EMBO Journal* 7:1757-1762. https://doi.org/10.1002/j.1460-2075.1988.tb03005.x
- Rawlings et al. (2018). The MEROPS database of proteolytic enzymes, their substrates and inhibitors in 2017 and a comparison with peptidases in the PANTHER database. *Nucleic Acids Research* 46:D624-D632. https://doi.org/10.1093/nar/gkx1134
- Sartori et al. (2026). A novel benchmark dataset for enzyme function prediction reveals the limitations of state-of-the-art models. *Preprint* (Crossref posted content). https://doi.org/10.64898/2026.08.21.746242
- Teufel et al. (2022). SignalP 6.0 predicts all five types of signal peptides using protein language models. *Nature Biotechnology* 40:1023-1025. https://doi.org/10.1038/s41587-021-01156-3
- UniProt Consortium (2025). UniProt: the Universal Protein Knowledgebase in 2025. *Nucleic Acids Research* 53:D609-D617. https://doi.org/10.1093/nar/gkae1010
- Yu et al. (2023). Enzyme function prediction using contrastive learning. *Science* 379:1358-1363. https://doi.org/10.1126/science.adf2465
- Zdouc et al. (2025). MIBiG 4.0: advancing biosynthetic gene cluster curation through global collaboration. *Nucleic Acids Research* 53:D678-D690. https://doi.org/10.1093/nar/gkae1115
- Zheng et al. (2023). dbCAN3: automated carbohydrate-active enzyme and substrate annotation. *Nucleic Acids Research* 51:W115-W121. https://doi.org/10.1093/nar/gkad328
- Rost B (2002). Enzyme function less conserved than anticipated. *Journal of Molecular Biology* 318:595-608. https://doi.org/10.1016/S0022-2836(02)00016-5 (Crossref-verified 2026-10-28)
- Tian W & Skolnick J (2003). How well is enzyme function conserved as a function of pairwise sequence identity? *Journal of Molecular Biology* 333:863-882. https://doi.org/10.1016/j.jmb.2003.08.057 (Crossref-verified 2026-10-28)
- International Protein Nomenclature Guidelines (EMBL-EBI, NCBI, PIR, SIB; recommended by INSDC 2018). https://github.com/ncbi/International-Protein-Nomenclature-Guidelines (no DOI; cite by URL and access date).
