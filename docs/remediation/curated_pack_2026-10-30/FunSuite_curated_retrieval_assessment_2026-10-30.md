# Curated retrieval from MIBiG and FunBGCs in FunSuite-BGC-NP: assessment and upgrade cards

Claude Science · 2026-10-30 · repository HEAD `1fc53d61` (2026-10-30 10:18 +0100) · development-stage guidance, not a validity verdict

## 1. Summary

FunSuite finds the right curated clusters for *A. fumigatus* Af293 but discards almost everything they say. Steps 3–5 then work on predicted scaffolds that the curated record contradicts.

1. **On the current code, curated chemistry never reaches Steps 3–5.** On the 29 Oct run of chromosome NC_007199.1, four loci have reliable curated matches: gliotoxin, fumiquinazolines, pyripyropene A and fumisoquin. Each is complete, near-identical (≥ 0.988 mean identity) and perfectly collinear (|τ| = 1.0). None gets a curated structure:
   - Gliotoxin and fumiquinazoline are assembled as wrong peptides (Morgan-2 Tanimoto to the curated compounds 0.105 and 0.240), which Step 4 then classifies and Step 5 sends to Deep-PK.
   - Pyripyropene A and fumisoquin get no structure at all.
   - Table: [nc007199_curated_vs_steps3to5.csv]({{artifact:d8387538-b032-4121-8518-b2a0f8f612fa}}).
2. **FunBGCs is the larger untapped source.** On the 21 characterised Af293 clusters, a rule built on decision 56's S1–S4 labels gives S1 (same cluster) for 16:
   - 6 supported by both databases, 3 by MIBiG 5 only and 7 by FunBGCs only.
   - With MIBiG alone the count would be 9.
   - These are retrieval numbers on the reference organism itself, not transfer accuracy (§6, C6).
   - Tables: [af293_21clusters_curated_coverage.csv]({{artifact:69036f86-fef3-448c-9220-d9ca5aa4cc5a}}), [af293_21clusters_expected_labels.csv]({{artifact:5e3fb9b9-135e-4013-bcd2-353491e8b502}}).
3. **FunSuite already downloads most of the missing information.** The pinned MIBiG 5.0rc1 JSON holds, for the 451 fungal entries:
   - 806 compound structures;
   - curated A-domain substrates in 91 entries;
   - curated bioactivities for 272 compounds;
   - evidence and references.
   
   `refhits_db` keeps only compound names. FunBGCs' data repository (MIT) holds 800 per-cluster GenBank files with coordinates, strands, NCBI protein ids and references, which FunSuite does not read.
4. **Four properties of the sources constrain the design:**
   - MIBiG `quality` is `questionable` for every fungal entry, so it is uninformative.
   - 61 % of fungal entries record no locus-evidence method, including well-proven clusters.
   - Name-based structure lookup agrees exactly with MIBiG's own structure in 91 of 127 resolvable cases.
   - MIBiG itself has structure errors (phomopsin A).
5. **Thirteen cards (T596–T608, provisional ids)** implement the user's requirement: reliable curated hits retrieve and store all curated information, FunBGCs gets a synteny ladder like MIBiG, and curated compound sets replace predictions in Steps 3–5. Decision card T608 asks eight questions (D-C1–D-C8), each with a recommendation.

## 2. What FunSuite does with curated clusters today (code at `1fc53d61`)

| Step | MIBiG | FunBGCs |
| --- | --- | --- |
| 1 Mining | KnownClusterBlast on MIBiG 5.0rc1 (T536). `mibig_top_hit` holds accession, compound string, `cluster_type`, similarity, one-to-one similarity, label eligibility (T479/T503) and `synteny_genes` with reference positions (T164). BiG-SCAPE references stay on MIBiG 4.0. | FunBGCeX 1.0.1 "Similar BGC" holds accession, metabolite name and score. Score = mean identity × (reference genes hit ÷ reference genes), hits at identity ≥ 45 % over > 50 % of the reference length (`SimilarBGCfinder.py`). One call per FunBGCeX cluster. |
| 2 Annotate | Per-gene `ref_hit` rows against MIBiG 5.0rc1 fungi (T491); BGC-level `mibig_entry_similarity` and the `MibigAnalogue` (T480), deliberately "similarity, never an identification" (E4). | Per-gene `ref_hit` rows against FunBGCs (names only, "no per-protein evidence"); `funbgcs_similar_bgc` ingested at E4 and "not judged" (`context_ingest`). |
| 3 Structure | `analog_hit` by name only; `structure` null by design ("setup downloads no MIBiG structure", `structure_routing.analog_hits`, no longer true). | Same, by name only. |
| 4 Classification | `mibig_chemical_class` = top hit's `cluster_type`, verbatim. | Never read (`chemical_classification.py:54`). |
| 5 Bioactivity | Not used. | Not used. |
| Web | Synteny ladder (`SyntenyTab`). | Separate entry card, no ladder (T134). |

## 3. Evidence on the current code: NC_007199.1 (run 2026-10-29T16:49Z)

The run started before T473 (split parts) merged at 18:18Z, but after T453 (substrate selection) and T536 (KCB on MIBiG 5).

| BGC | Curated match | Step 3 | Steps 4–5 |
| --- | --- | --- | --- |
| BGC_007a gliotoxin | MIBiG BGC0003307.1 12/12, label-eligible; FBGC00058 12/12 (0.988) | assembled cyclic Phe–Trp–Ser C23H24N4O4 (420.47 Da) vs gliotoxin C13H14N2O4S2; Tanimoto 0.105 | NPClassifier "Cyclic peptides; Dipeptides; …"; Deep-PK submitted |
| BGC_008 fumiquinazolines | BGC0000355.5 5/5; FBGC00343 5/5 (0.993) | assembled C20H25N5O4 vs C24H21N5O4 / C24H23N5O4; Tanimoto 0.240 | classified, Deep-PK submitted |
| BGC_009 pyripyropene A | BGC0000129.3 9/9; FBGC00001 9/9 (0.999) | none (B_CLASS) | nothing |
| BGC_003 fumisoquin | FBGC00189 7/7 (0.998); MIBiG KCB hit imizoquin 20 %, ineligible | none (A_PARTIAL) | nothing |
| BGC_007b (6-gene terpene part of the gliotoxin locus) | inherits FunBGCeX's gliotoxin call; entry-level grouping gives FBGC00426 sesterfisheric acid 2/2 (0.81) | none | nothing |
| BGC_005 | FunBGCeX FBGC00814 asperpentyn, score 5.1, passed to Step 3 unjudged | none | nothing |

Two further observations from this run:
- **FmqA.** T453 now *calls* FmqA's first A domain anthranilic acid (PARAS 0.915), but the structure *draws* Ala (Stachelhaus-NN, `first_drawable_call`), because RAIChU has no anthranilate unit (open card T469). MIBiG's curated module record for BGC0000355 gives anthranilic acid → Trp → Ala with SMILES and evidence.
- **Entry-level FunBGCs grouping.** Grouping Step 2's own FunBGCs `ref_hit` rows by entry (one-to-one matching, FunBGCs gene positions) reproduces FunBGCeX's strong calls and fixes the two weak ones. Prototype: [nc007199_funbgcs_entry_similarity_prototype.csv]({{artifact:62260242-b6ef-4cea-8790-34de4d28b9a8}}).

## 4. Genome-wide Af293: 21 characterised clusters

The ground truth is the 21-cluster table of 2026-10-23 (`tests/fixtures/af293/`, T459). Methods are in §10.

| Strong match (eligible, ≥ 0.80 reference coverage, ≥ 0.90 identity; FunBGCs ≥ 0.78) | Clusters |
| --- | --- |
| both databases | 7: gliotoxin, helvolic acid, trypacidin, fumiquinazolines, hexadehydroastechrome, endocrocin, pyripyropene A |
| MIBiG 5 only | 3: fumagillin, pseurotin, fumigaclavine C |
| FunBGCs only | 8: fumitremorgin, DHN-melanin, fumisoquin, TAFC, neosartoricin, sphingofungin, xanthocillin, sartorypyrone |
| neither | 3: ferricrocin (single NRPS), fumigermin (single PKS), fumivaline |

The proposed label rule (T600) turns this into S1 for 16, S3 for 2 and S4 for 3. Two reasons for a lower label are informative:
- **Sphingofungin (S3):** two tailoring SDRs are missing in the per-gene best-hit table, which is a known weakness of best-hit tables for paralogue-prone genes; the implementation's one-to-one matching must re-measure it.
- **Neosartoricin (S3):** the FunBGCs donor "Neosartorya fischeri NRRL 181" is *Aspergillus fischeri*, so a name-based taxon check is wrong and NCBI taxids are required.

Fumagillin and pseurotin get S1 from MIBiG's separate entries, while FunBGCs stores them as one 21-gene supercluster (FBGC00287), which a whole-entry rule would label S4 on both split parts.

## 5. Properties of the sources

**MIBiG 5.0rc1** (pre-release, still the newest file on dl.secondarymetabolites.org on 2026-10-30; sha256 `a8082602…16fc`):
- 3,173 entries: 2,598 active, 376 retired, 199 pending.
- The 451 fungal accessions in FunSuite's `mibig.refs.tsv`:
  - `quality` is questionable for 451/451 (4.0: 425/425 fungal);
  - completeness is unknown 382, complete 62, partial 7;
  - 900 compounds, 806 with SMILES; 148 entries with more than one compound (up to 21);
  - locus evidence: direct (knock-out, heterologous expression, enzyme assay) 159, correlative 15, homology 1, none recorded 276;
  - modules in 102 entries (91 with A-domain substrates); gene functions in 65 entries.
- Profile: [mibig5_fungal_entry_profile.csv]({{artifact:7b4efffe-7777-4c55-b793-492089d14d69}}).
- **Gliotoxin example.** The active BGC0003307 records only "gene expression correlated with compound production" (Gardiner & Howlett 2005), although *gliP* disruption abolishes production (Cramer et al. 2006; Kupfahl et al. 2006) and the retired BGC0000361 carried two compounds and enzymatic-assay evidence.
- **Retired entries.** 271 of 376 hold structures; the reasons are mostly technical (validation failed 113, missing gene annotations 47, missing compound name 27, multiple contigs 19, single-gene reference 15; "low quality" 11).

**FunBGCs** (Tang & Matsuda 2024):
- Three releases coexist: FunBGCeX 1.0.1's bundle (871 FBGC), FunSuite's `refhits` pin `654b43f` (872), and the data repository `ydmatsd/funbgcex-data` at `8f01b431`.
- The data repository holds 800 GenBank files with 5,630 CDS. Every CDS has a translation and strand, 96.2 % carry an NCBI `protein_id`, 752 files carry a taxon id, and CDS counts equal `gene number` for 800/800.
- `fungal_BGCs.xlsx` has 844 rows with PMID and DOI.
- FBGC00801–FBGC00872 have no GenBank; `proteins.csv` order matches GenBank order in 794/800 checkable entries.
- Inventory: [funbgcs_genbank_inventory.csv]({{artifact:ec5a7041-6925-485e-8350-bee670a6265e}}).

**Crosswalk** (DIAMOND, ≥ 95 % identity, ≥ 90 % coverage both ways):
- Of 871 FBGC entries: 196 same locus as a fungal MIBiG 5 entry, 172 overlapping, 14 partial, 489 with no counterpart.
- 349 of 451 fungal MIBiG entries have a same-locus or overlapping FunBGCs counterpart (359 including partial overlaps).
- Among 197 same-locus pairs found by exact sequence, the names agree in 150, agree as substrings in 16 and differ in 31 (mostly FunBGCs family names).
- Table: [funbgcs_mibig5_crosswalk.csv]({{artifact:2d2e24b1-be0b-42f3-8b6a-bf94369cb405}}).

**Name → structure** (PubChem PUG-REST, 2026-10-30):
- 509 of 766 FunBGCs metabolite names resolve, each to one skeleton; 257 do not.
- Against MIBiG's own SMILES (136 pairs): 91 exact InChIKey, 19 same skeleton with different stereochemistry, 17 different structure, 9 not found.
- The 17 include MIBiG errors (phomopsin A stored as C18H24O5), different forms (compactin) and generic names (enniatin).
- Table: [funbgcs_name_resolution_validation.csv]({{artifact:0da2e932-45b6-4dc3-9b73-0c6fe3519599}}).

## 6. Scientific caveats and how the cards handle them

- **C1. A curated record describes the reference cluster, not the query.** Curated facts overrule predictions only when the match supports locus identity: complete, collinear, near-identical, same species. Within one species, cluster alleles can be non-functional or absent (Lind et al. 2017, 66 *A. fumigatus* strains). → S1 requires same species, ≥ 0.90 reference coverage, ≥ 0.95 identity and no missing backbone or tailoring gene. A label below S1 never claims identity (T600).
- **C2. MIBiG's quality and evidence fields cannot gate fungal transfer.** Quality is uninformative; missing evidence is a curation gap. → Both are recorded and shown, never used as a veto (D-C7).
- **C3. Names are not structures, and curated structures can be wrong.** → Structure-source hierarchy, unique-skeleton rule, cross-source conflict table, PI synonym table (T597, D-C4).
- **C4. FunBGCeX's score conflates identity and completeness, keeps one best homologue per gene, and is one call per FunBGCeX cluster** (inherited by split parts on the pre-T473 run; by T473's documented rule still inherited after it, not yet re-measured). → Entry-level one-to-one matching on Step 2's hits (T598).
- **C5. Clusters make compound sets, and MIBiG records no product role. Superclusters exist** (FBGC00287). → All compounds are records with no headline compound (D-C5); supercluster rule in T600.
- **C6. Circularity and non-independence.**
  - Af293 is the source organism of most of its references, so its S1 count measures retrieval, not transfer.
  - MIBiG and FunBGCs share literature, so a locus in both is one piece of evidence, not two.
  - f-BGM was trained on FunBGCs and BGC-MAP on MIBiG 4.0.
  - → One consolidated record per locus (T600); hold-out evaluation (T607).
- **C7. Release skew** (FunBGCs 871/872/800; MIBiG 4.0 in BiG-SCAPE versus 5.0rc1 elsewhere; a pre-release). → Every release is recorded per source (T596).
- **C8. Replacing predictions removes the only test of the structure engine on known clusters.** → Predictions are kept, local-only, as a benchmark (D-C1, T602, T607).
- **C9. Taxon by name fails on synonyms** (Neosartorya/Aspergillus). → NCBI taxids through T437/T458 only.

## 7. Other data sources

| Source | What it adds here | Licence | Recommendation |
| --- | --- | --- | --- |
| MIBiG retired entries (same tarball) | structures and compound sets for loci whose active entry is missing or thinner (Af293 gliotoxin, sartorypyrone; A1163 sphingofungin) | CC BY 4.0 | use as dictionary and corroboration (D-C3, T597) |
| funbgcex-data GenBanks + xlsx | reference coordinates, protein ids, taxids, PMID/DOI | MIT | pin at setup (D-C8, T596) |
| PubChem | structures for FunBGCs-only names; CIDs from MIBiG `databaseIds` (333 fungal compounds) | public data, depositor terms | setup-time only (T597) |
| NPAtlas | ids already in MIBiG (450 fungal compounds) | CC BY-NC from 2024_09 | link-out only (decision 56) |
| LOTUS, COCONUT 2.0 | compound–organism occurrence | CC0 | corroboration only, never BGC evidence (decision 56) |
| MITE | curated tailoring reactions | CC0 (already in `refhits`) | later: annotate tailoring steps of curated pathways |
| Rhea / ChEBI | reactions and ontology classes of characterised enzymes and compounds | CC BY 4.0 | later: pathway intermediates for S1 loci |
| ChEMBL | measured activities for known compounds (25 fungal MIBiG compounds carry ids) | CC BY-SA 3.0 | not by default (share-alike needs a project decision) |

Licences for MIBiG, FunBGCs, NPAtlas, LOTUS, COCONUT and MITE were verified on 2026-10-23 (prior session); the others are as published by each resource and were not re-verified today.

## 8. Design in one paragraph

Setup builds three things:
- curated tables (T596, T597): MIBiG entries including retired, FunBGCs clusters with positions, compounds with structures and QC, and a protein-level crosswalk;
- an entry-level FunBGCs similarity beside T480's MIBiG similarity (T598), reusing Step 2's DIAMOND rows;
- one synteny-pair schema with collinearity metrics for both sources (T599).

From these:
- **T600** labels each (BGC part, locus) S1–S4 using taxid relation, one-to-one coverage, identity, collinearity and missing genes by role. It handles superclusters, merges the two databases into one record and keeps retired entries out of the decision.
- **T601** stores every curated fact of an S1–S3 match.
- **T602–T604** make the curated compound set the chemistry of record in Steps 3–5, keep predictions for the benchmark, and add curated substrates and curated bioactivities.
- **T605** lifts curated gene names through syntenic orthology.
- **T606** shows it all in the web.
- **T607** measures transfer under leave-own-species/genus-out.

Constraints respected throughout:
- downloads only at setup, pinned by sha256;
- thresholds as versioned constants;
- `method: funsuite-heuristic:<name>` on every FunSuite rule;
- no change to the meaning of existing fields;
- older reports load unchanged.

## 9. Cards

| Card | Title | Effort | Depends on |
| --- | --- | --- | --- |
| T596 | Setup: curated tables (MIBiG entries incl. retired, FunBGCs clusters with positions, crosswalk) | L | T491, T458 |
| T597 | Setup: compound structure table, PubChem resolution, cross-source QC | M | T596 |
| T598 | Annotate: FunBGCs entry-level similarity (one-to-one, per part) | M | T596, T480, T473 |
| T599 | Synteny pairs and collinearity for both sources; FunBGCs ladder | S + web M | T596, T598 |
| T600 | Annotate: curated-match decision S1–S4, consolidated record | L | T596–T599, T437 |
| T601 | Annotate: store every curated fact (compounds, modules, functions, evidence, references) | M | T600 |
| T602 | Structure: curated compounds as structures of record; predictions kept; curated substrates | L | T601, T453, T455 |
| T603 | Classification: per-compound classes; class precedence; `mibig_chemical_class` from donor | M | T602 |
| T604 | Bioactivity: profile curated compounds; curated bioactivities | M | T602 |
| T605 | Gene level: `syntenic_ortholog` names and functions | M | T600, T437, T476 |
| T606 | Web: curated-chemistry panel and curated/predicted switch | M–L | T599, T601–T604 |
| T607 | Validation: hold-out evaluation and predicted-vs-curated benchmark | L + compute | T600–T604 |
| T608 | Decision card D-C1–D-C8 | — | — |

Suggested lane order: T608 (decisions) → T596 → T597 ∥ T598 → T599 ∥ T600 → T601 → T602 → T603 ∥ T604 ∥ T605 → T606 → T607. The pack supersedes the audit's unwritten T439/T440 and the curated part of T441.

## 10. Methods

**Code and run inputs.**
- The FunSuite-BGC-NP repository was read at commit `1fc53d61` (read-only).
- The NC_007199.1 results archive (`NC_007199.1_results_and_logs.zip`, run started 2026-10-29T16:49:08Z, MIBiG search `upstream:antiSMASH@8.0.4` on KCB data 5.0rc1) was extracted. Records were read from `consolidated/fungi_bgc_consolidated.json`, `chemical_structure/fungi_bgc_consolidated_with_structures.json`, `chemical_classification/chemical_classification.json`, `bioactivity_properties/bioactivity_properties.json` and `bgc_annotate/evidence/reference_homology.tsv`.
- Whole-genome FunBGCeX output came from the 2026-10-22 Af293 run (`GCF_000002655.1`, FunBGCeX 1.0.1, per-gene table `GCF_000002655.1_analysis_modified.csv`). FunBGCeX is unchanged since, so its per-gene homologue calls are current.

**Reference data.**
- MIBiG 5.0rc1 JSON (`mibig_json_5.0rc1.tar.bz2`, sha256 `a808260291d8c7f2b097a2facbd085615cea6db17996eac656306c80bc2316fc`, identical to FunSuite's pin) and MIBiG 4.0 JSON.
- FunSuite's `refhits` build (`mibig.refs.tsv`/`mibig.faa`: 4,273 proteins of 451 fungal MIBiG 5.0rc1 entries; `funbgcs.refs.tsv`/`funbgcs.faa`: 6,425 proteins, release `2026-10-02+654b43f`).
- FunBGCeX 1.0.1's bundled `proteins.csv` (6,420 rows).
- From `ydmatsd/funbgcex-data` at commit `8f01b4319cb9096a7abbc18bab5a03fe62dc0846` (2025-04-25): `fungal_BGCs.xlsx` and the 800 files `fungal_BGCs/FBGC/FBGC00001.gb`–`FBGC00800.gb`, parsed with Biopython 1.88.
- Fungal MIBiG entries were the accessions present in `mibig.refs.tsv`.
- Locus-evidence tiers: direct = any of knock-out studies, heterologous expression, enzymatic assays, in vitro expression; correlative = gene expression correlated with compound production, or correlation of genomic and metabolomic data; homology = homology-based prediction.

**Sequence searches.** DIAMOND 2.2.8 (Buchfink et al. 2021; bioconda build, the version FunSuite pins).
- **Crosswalk:** FunBGCs proteins (6,105 FBGC proteins of `proteins.csv`) against `mibig.faa` with `blastp --id 95 --query-cover 90 --subject-cover 90 --max-target-seqs 5`. Per FBGC entry the MIBiG entry with the largest number of one-to-one shared proteins (the smaller of distinct query and distinct subject proteins) was kept. Relation: same locus if shared ≥ 0.80 of both entries' gene counts; overlapping if ≥ 0.50 of either.
- **Af293 loci:** proteins of each ground-truth locus plus five flanking genes on each side (357 proteins, translations from the FunBGCeX per-gene table) against `mibig.faa` with `--query-cover 50 --subject-cover 50 --evalue 1e-5 --max-target-seqs 25`, at default sensitivity (FunSuite's own search uses `--ultra-sensitive`).
- **Matching:** for each (locus, entry), pairs with identity ≥ 0.30 were resolved by maximum-weight one-to-one assignment on identity (SciPy 1.17.1 `linear_sum_assignment`; Crouse 2016). Entries were eligible with ≥ 3 reference genes and ≥ 2 matched genes (T479) and ranked by eligibility, then reference coverage × mean identity, then reference size.
- **FunBGCs side of the 21-cluster table:** per locus, FunBGCeX's per-gene best homologue was counted by FBGC id. The most frequent entry was kept; matched genes are distinct reference proteins, identity is FunBGCeX's.
- **NC_007199.1 FunBGCs prototype:** Step 2's own FunBGCs `ref_hit` rows were grouped by entry through `funbgcs.refs.tsv` and matched one-to-one as above.
- **Collinearity:** |Kendall τ| (Kendall 1938) between query gene order and reference CDS order (FunBGCs GenBank order matched by sequence hash), for ≥ 3 positioned pairs.

**Prototype label rule** (provisional, used only to size the cards):
- S1: same strain or species, coverage ≥ 0.90, mean identity ≥ 0.95, no missing backbone or tailoring gene.
- S2: same genus, coverage ≥ 0.80, identity ≥ 0.80, no missing backbone gene, ≤ 1 missing tailoring gene.
- S3: coverage or identity ≥ 0.50 with no missing backbone gene.
- S4: otherwise, and for references of fewer than three genes.
- Missing-gene roles came from a keyword rule on curated protein names. Taxon relations came from organism names, which misclassifies synonyms (§4); the implementation must use taxids.

**Chemistry.**
- RDKit 2026.09.1: molecular formula, average molecular weight, standard InChIKey, Morgan fingerprints (radius 2, 2,048 bits) and Tanimoto similarity.
- PubChem PUG-REST (Kim et al. 2025) was queried on 2026-10-30 with `compound/name/<name>/property/InChIKey,SMILES,MolecularFormula/JSON` for 766 distinct FunBGCs metabolite names, at ≤ 5 requests s⁻¹. Agreement with MIBiG structures was scored on the full InChIKey and on its first block (skeleton).

**Software.** Python 3.11.17, pandas 2.3.3, NumPy 2.4.6, SciPy 1.17.1, Biopython 1.88, RDKit 2026.09.1, DIAMOND 2.2.8.

**Limitations.**
- The NC_007199.1 run covers 1 of 8 chromosomes, and the whole-genome FunBGCeX table is from the 22 Oct run.
- The 21-cluster analysis uses literature boundaries, not FunSuite's consolidated parts.
- The FunBGCs side uses best-hit-per-gene data.
- No hold-out was applied, so every S1 number is a retrieval number on the reference organism.

## 11. References

- Balibar CJ, Walsh CT (2006) GliP, a multimodular nonribosomal peptide synthetase in *Aspergillus fumigatus*, makes the diketopiperazine scaffold of gliotoxin. *Biochemistry*. doi:10.1021/bi061845b
- Buchfink B, Reuter K, Drost H-G (2021) Sensitive protein alignments at tree-of-life scale using DIAMOND. *Nat Methods*. doi:10.1038/s41592-021-01101-x
- Chandrasekhar V et al. (2025) COCONUT 2.0. *Nucleic Acids Res*. doi:10.1093/nar/gkae1063
- Cock PJA et al. (2009) Biopython. *Bioinformatics*. doi:10.1093/bioinformatics/btp163
- Cramer RA et al. (2006) Disruption of a nonribosomal peptide synthetase in *Aspergillus fumigatus* eliminates gliotoxin production. *Eukaryot Cell*. doi:10.1128/ec.00049-06
- Crouse DF (2016) On implementing 2D rectangular assignment algorithms. *IEEE Trans Aerosp Electron Syst*. doi:10.1109/TAES.2016.140952
- Gardiner DM, Howlett BJ (2005) Bioinformatic and expression analysis of the putative gliotoxin biosynthetic gene cluster of *Aspergillus fumigatus*. *FEMS Microbiol Lett*. doi:10.1016/j.femsle.2005.05.046
- Gilchrist CLM, Chooi Y-H (2021) clinker & clustermap.js. *Bioinformatics*. doi:10.1093/bioinformatics/btab007
- Itoh T et al. (2010) Reconstitution of a fungal meroterpenoid biosynthesis reveals the involvement of a novel family of terpene cyclases. *Nat Chem*. doi:10.1038/nchem.764
- Kendall MG (1938) A new measure of rank correlation. *Biometrika*. doi:10.1093/biomet/30.1-2.81
- Kim S et al. (2025) PubChem 2025 update. *Nucleic Acids Res*. doi:10.1093/nar/gkae1059
- Kupfahl C et al. (2006) Deletion of the *gliP* gene of *Aspergillus fumigatus* results in loss of gliotoxin production but has no effect on virulence of the fungus in a low-dose mouse infection model. *Mol Microbiol*. doi:10.1111/j.1365-2958.2006.05373.x
- Lind AL et al. (2017) Drivers of genetic diversity in secondary metabolic gene clusters within a fungal species. *PLoS Biol*. doi:10.1371/journal.pbio.2003583
- Poynton EF et al. (2025) The Natural Products Atlas 3.0. *Nucleic Acids Res*. doi:10.1093/nar/gkae1093
- Rutz A et al. (2022) The LOTUS initiative for open knowledge management in natural products research. *eLife*. doi:10.7554/eLife.70780
- Rutz A et al. (2025) MITE: the Minimum Information about a Tailoring Enzyme database. *Nucleic Acids Res*. doi:10.1093/nar/gkaf969
- Tang J, Matsuda Y (2024) Discovery of fungal onoceroid triterpenoids through domainless enzyme-targeted global genome mining (FunBGCeX/FunBGCs). *Nat Commun* 15:4312. doi:10.1038/s41467-024-48771-7
- Virtanen P et al. (2020) SciPy 1.0. *Nat Methods*. doi:10.1038/s41592-019-0686-2
- Zdouc MM et al. (2025) MIBiG 4.0: advancing biosynthetic gene cluster curation through global collaboration. *Nucleic Acids Res*. doi:10.1093/nar/gkae1115
- RDKit: Open-source cheminformatics, release 2026.09.1 (https://www.rdkit.org).
- MIBiG 5.0rc1, release candidate (https://dl.secondarymetabolites.org/mibig/mibig_json_5.0rc1.tar.bz2), retrieved by FunSuite setup; pre-release.

All DOIs were resolved through CrossRef on 2026-10-23 (prior bibliography) or 2026-10-30 (this session).
