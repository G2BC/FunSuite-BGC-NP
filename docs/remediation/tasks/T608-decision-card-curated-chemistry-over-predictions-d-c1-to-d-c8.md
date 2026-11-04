# T608 · Decision card: curated chemistry over predictions (D-C1 to D-C8)

**Status:** done (board review of 2026-11-04, decision 77: D-C1 to D-C8 built by T596-T606, T609, T617 and T618; D-C2's automatic revert waits on T619)

**Feature:** BGC Annotate → Chemical Structure → Classification → Bioactivity · curated pack 2026-10-30

Each point lists the options and Claude Science's recommendation with its basis. Numbers are from the assessment of 2026-10-30 (HEAD `1fc53d61`).

- **D-C1. What "curated replaces predicted downstream" means.**
  - **A (recommended):** for S1 (and S2 under D-C2 = A), Steps 3–5 take the curated compound set as the structures of record. The predicted scaffold is still assembled and stored, classified locally for the benchmark, never sent to an external service, and never shown as the BGC's chemistry.
  - **B:** skip prediction for S1 loci (saves minutes; loses the only measurement of the structure engine on known clusters, Tanimoto 0.105 and 0.240 on NC_007199.1).
  - **C:** both profiled side by side (decision 56's "beside"). This keeps today's ambiguity about which chemistry a BGC has.
- **D-C2. Does S2 (same genus, ≥ 0.80, no missing backbone, ≤ 1 missing tailoring gene) replace predictions?**
  - **A (recommended):** yes, as `curated_analogue` (the reference compound, not claimed identical) with missing and extra genes listed. It reverts automatically to B if T607 measures S2 precision below 0.80 under leave-own-species-out.
  - **B:** no, `analog_of` only (decision 56).
- **D-C3. Retired MIBiG entries** (376; 271 with structures; reasons mostly technical).
  - **A (recommended):** use them as a compound and structure dictionary and as corroboration (`structure_source: mibig_retired`, reason shown); never the only basis of a label.
  - **B:** ignore retired entries. This loses, for example, the Af293 sartorypyrone set (8 structures) and the second gliotoxin congener.
- **D-C4. PubChem name resolution for FunBGCs-only compounds** (at setup).
  - **A (recommended):** resolve unique-skeleton names only, with `structure_source: pubchem_name` shown. Measured agreement with MIBiG's own structures: 91/127 exact, 110/127 same skeleton. Families and polymers get no structure; a PI synonym table covers important misses.
  - **B:** names only for FunBGCs-only loci. On Af293, 7 of the 16 S1 loci come from FunBGCs alone.
- **D-C5. Several compounds per cluster** (148 of 451 fungal MIBiG entries; MIBiG records no product role).
  - **A (recommended):** every compound is a record and there is no headline compound; BGC-level class is the set, with `class_disagreement`.
  - **B:** the first-listed compound is the headline.
- **D-C6. Curated bioactivity.**
  - **A (recommended):** MIBiG bioactivities shown as curated observations; predicted scores still computed on curated structures and labelled predictions; contradictions flagged.
  - **B:** suppress predicted activity scores where curated observations exist.
- **D-C7. Locus evidence.**
  - **A (recommended):** recorded and shown, never lowers the label (276 of 451 fungal entries record none, including well-proven clusters).
  - **B:** `none_recorded` or `correlative` caps the label at S2.
- **D-C8. New pinned download.**
  - **A (recommended):** setup pins `ydmatsd/funbgcex-data` at commit `8f01b431` (800 GenBanks and `fungal_BGCs.xlsx`, MIT), sha256-checked.
  - **B:** no new download; FunBGCs synteny is order-only from `proteins.csv`, and no references are available.
- **Flag (standing rule):** MIBiG 5.0rc1 is a pre-release; it is still the newest file on dl.secondarymetabolites.org as of 2026-10-30. FunBGCeX 1.0.1 is the newest PyPI release; GitHub `main` has four later commits (2026-10-14 to 2026-10-29), which change file handling and `hmm.csv` but not the similarity formula.

## Decided

The user's answers of 2026-10-30, all option A, each as recommended: **D-C1** A (the curated compound set is the chemistry of record for S1; the predicted scaffold is still assembled, stored and classified locally as a benchmark, never sent to an external service, never shown as the BGC's chemistry); **D-C2** A (S2 replaces as `curated_analogue`, reverting to `analog_of` if T607 measures S2 precision below 0.80); **D-C3** A (retired MIBiG entries as dictionary and corroboration only); **D-C4** A (PubChem name resolution at setup for unique skeletons only, `structure_source: pubchem_name`); **D-C5** A (every compound a record, no headline compound, `class_disagreement`); **D-C6** A (curated bioactivities shown as observations beside predicted scores on the curated structures, contradictions flagged); **D-C7** A (locus evidence recorded and shown, never lowers the label); **D-C8** A (setup pins `ydmatsd/funbgcex-data` at `8f01b431`, sha256-checked).
