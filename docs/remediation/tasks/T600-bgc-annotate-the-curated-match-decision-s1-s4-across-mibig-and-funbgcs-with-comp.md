# T600 · BGC Annotate: the curated-match decision (S1–S4) across MIBiG and FunBGCs, with completeness by gene role, superclusters, retired entries and one consolidated record

**Status:** in progress (branch `t600-curated-match-decision`; done so far: the pure decision module `bgc_annotate/curated_match.py` with its constants, gene-role data, models and 133 unit tests with boundary mutants; remaining: the annotator and runner hand-over, reconciliation, export, wiring in CLI/Snakemake/web job, the web reader and a minimal display, docs, the live check on a copy of NC_007199.1; pack id T589, renumbered at import; implements decision 56 Q5's labels with corrections from the 2026-10-30 measurements; decisions D-C2, D-C3, D-C7 of T608)

**Feature:** BGC Annotate · new annotator `curated_match` · curated pack 2026-10-30, lane Curated

Python · effort L · depends on: T596, T597, T598, T599, T437

## Why this card exists

Decision 56 fixed labels S1–S4 (`known_structures` for S1, `analog_of` for S2) but no card implements them. The 2026-10-30 measurements change four details:
- **No MIBiG quality gate.** Every fungal entry is `questionable` (451/451), so a quality gate would block all fungal transfers.
- **Locus evidence is provenance, not a veto.** 276 of 451 fungal entries record no locus-evidence method, among them pyripyropene A, helvolic acid, fumigaclavine C and trypacidin. Af293's active gliotoxin entry BGC0003307 records only "gene expression correlated with compound production", although *gliP* deletion abolishes gliotoxin production (Cramer et al. 2006; Kupfahl et al. 2006) and the retired BGC0000361 carried enzymatic-assay evidence.
- **Completeness must be judged by gene role, not by a fraction.** On Af293 the near-complete matches miss only tailoring genes (neosartoricin: acetyltransferase NscF; sphingofungin: SDRs SphI and SphF). A missing backbone gene and a missing transporter do not mean the same.
- **Superclusters.** FBGC00287 is one 21-gene fumagillin/pseurotin entry. After T443c each Af293 part misses the other pathway's backbone, so a whole-entry rule labels both parts S4. MIBiG keeps BGC0001067 and BGC0001037 apart.

## Task

1. **Inputs per (BGC part, entry)**: the `mibig_entry_similarity` / `mibig_hit` rows (T480, T536) and the `funbgcs_entry_similarity` rows (T598), with T599's collinearity, T437's taxon relation (NCBI taxids only; names fail: FunBGCs' "Neosartorya fischeri NRRL 181" is *Aspergillus fischeri*), and the entry status from T596.
2. **Gene roles of the reference** (`funsuite-heuristic:reference-gene-role`, versioned): MIBiG `genes.annotations.functions` where present, else a keyword rule on the curated protein name (backbone/scaffold, tailoring, transport, regulation, unknown; unknown counts as tailoring). Each missing reference gene is listed with its role and the role's basis.
3. **Labels** (constants in `TOOL_DEFAULTS["curated_match"]`, `rule_version`, provisional until T607):
   - **S1** `same_cluster`: taxon same strain or same species; one-to-one reference coverage ≥ 0.90; mean identity ≥ 0.95; no missing backbone or tailoring gene; |τ| ≥ 0.80 when ≥ 3 positioned pairs; reference ≥ 3 genes (T479).
   - **S2** `orthologous_cluster`: taxon up to same genus; coverage ≥ 0.80; backbone identity ≥ 0.80; no missing backbone gene; at most one missing tailoring gene.
   - **S3** `related_partial`: backbone matched at identity ≥ 0.50 or coverage ≥ 0.50 → name, class and `analog_of` only.
   - **S4** `weak`: listed, nothing propagated.
   Locus evidence and `quality` are recorded, never change the label (D-C7). Retired entries never decide the label (D-C3).
4. **Supercluster rule**: when the crosswalk shows that an FBGC entry overlaps two or more MIBiG entries, the finer MIBiG entries decide; with no MIBiG counterpart, an entry whose name joins several compounds ("a/b") is judged on the contiguous matched sub-span, and the label is at most S3 with `supercluster_reference`.
5. **One consolidated record per locus**: matches to a MIBiG entry and its crosswalked FunBGCs entry form one `curated_match` with both `source_records`. They are not two independent votes: the databases share literature, and f-BGM was trained on FunBGCs. The label is the better of the two sources, and both labels are kept. Compound sets are merged by InChIKey (T597). A name difference between the sources is `compound_name_disagreement`, observed in 31 of 197 same-locus pairs, mostly FunBGCs family names.
6. Every BGC part gets `curated_match_lookup: {state: searched | not_searched, reason}` (decision 52), and `known_cluster` (T503) follows the label: S1–S2 `curated_match`, S3 `weak_similarity`, none `no_reference_match`.

## Acceptance (Af293, ground-truth loci; to be re-measured on the consolidated parts)

1. The prototype of 2026-10-30 gives S1 for 16 of 21 characterised clusters: 6 from both databases, 3 from MIBiG only (fumagillin, pseurotin, fumigaclavine) and 7 from FunBGCs only (fumitremorgin, DHN-melanin, fumisoquin, TAFC, endocrocin, xanthocillin, sartorypyrone). The rest are S3 (neosartoricin, sphingofungin) and S4 (ferricrocin, fumigermin, fumivaline). The implementation reports its own table against `tests/fixtures/af293/` (T459), with every difference from these numbers explained.
2. Neosartoricin's FunBGCs donor is classed same genus through its taxid, not beyond genus.
3. Fumagillin and pseurotin each get S1 from their own MIBiG entry, not S4 from FBGC00287.
4. NC_007199.1: BGC_007a S1 (one record, both sources); BGC_007b not gliotoxin; BGC_003 S1 from FunBGCs (fumisoquin) while its MIBiG analogue stays ineligible.

Verify: unit tier with mutants for each label boundary; Af293 Step 2 re-run from cached Step 1.
