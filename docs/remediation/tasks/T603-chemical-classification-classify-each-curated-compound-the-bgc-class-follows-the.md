# T603 · Chemical Classification: classify each curated compound; the BGC class follows the curated set; `mibig_chemical_class` from the reliable donor

**Status:** done (branch t603-classify-curated-compounds, base t602-curated-structures-of-record; unit tier, web tests and build green; verified live on a copy of results/NC_007199.1 (T602's tree, join made again) with NP-Classifier run for real and ClassyFire stubbed (no network): acceptance 1 to 3; not verified: a live ClassyFire answer for the curated compounds, a Snakemake/web run, Chrome rendering of the new note)

**Feature:** Chemical Classification · curated pack 2026-10-30, lane Chemistry

Python · effort M · depends on: T602

## Why this card exists

Classification today reads the predicted SMILES only, and `mibig_chemical_class` is copied verbatim from the KnownClusterBlast top hit's `cluster_type` ("NRPS:" for gliotoxin). For BGC_007a, NPClassifier classed the predicted Phe–Trp–Ser peptide as "Cyclic peptides; Dipeptides; Simple diketopiperazine alkaloids". Decision 56 set the precedence known structure class > backbone rule class > KnownClusterBlast class, but nothing implements it.

## Task

1. One classification record per curated compound (NPClassifier, ClassyFire with T462's stereo-free rule, rule-based class), with `structure_origin`. MIBiG's curated compound `classes` are recorded beside them as `curated_class`, never overwritten.
2. BGC-level class for `basis: curated`: the set of the compounds' classes, with `class_disagreement` when they differ. Under D-C5 = A there is no single headline compound.
3. `mibig_chemical_class` comes from the S1/S2 donor's MIBiG `biosynthesis.classes` (class:subclass). It is empty when the only donor is S3/S4 or FunBGCs-only, with the reason. KnownClusterBlast's `cluster_type` stays as `kcb_cluster_type`.
4. Predicted-structure classes for superseded predictions are computed locally for the benchmark (`superseded_by_curated`). They are not the BGC's class.

## Acceptance

NC_007199.1: BGC_007a's class comes from gliotoxin (an epipolythiodioxopiperazine NRP), and the predicted peptide's class appears only in the benchmark block. BGC_008 has three compound records. `mibig_chemical_class` for BGC_009 is MIBiG's class of BGC0000129.

Verify: unit tier; Step 4 re-run from cached Step 3.


## Outcome

Built (branch `t603-classify-curated-compounds`, base `t602-curated-structures-of-record`):

- `curated_classification.py` (pure: `compound_record`, `class_set_of`, `predicted_benchmark`); `chemical_classification.py` classifies each curated compound of the join (NP-Classifier local, ClassyFire with T462's rule, the backbone rule class) with `structure_origin` and MIBiG's `curated_classes` beside the answers; the BGC's class is the set (`class_set`, `class_disagreement` per vocabulary: NP-Classifier pathway and class, ClassyFire class, MIBiG class); a superseded prediction's NP-Classifier answer is only in `predicted_benchmark` (the BGC's `npclassifier_*` / `classyfire_*` are null, `metadata.withheld` says why); a fragment is listed and never scored (T113). A curated compound is sent to ClassyFire (a known, published compound); the predicted scaffold is not (D-C1). Said in the docs.
- `curated_join.py`: the join's rule version is 2 (a version-1 join is stale and made again); `StructureOfRecordEntry.mibig_class` (`MibigClassOfRecord`) holds MIBiG's `class:subclass` of the S1/S2 donor, empty with the reason for S3/S4, FunBGCs-only or a class-less entry; `CuratedStructure.curated_classes`. `mibig_chemical_class` of a joined run is that class; KnownClusterBlast's `cluster_type` is `kcb_cluster_type`; a run with no join keeps the T106 meaning, said by `metadata.mibig_chemical_class_source`.
- Step status (T452): two tallies, "NP-Classifier / ClassyFire (curated compounds)", counted in compounds (a note says so), so a failed tool on a curated compound degrades the step. TSV gains `kcb_cluster_type`, `curated_class_set`, `class_disagreement` (after `classyfire_matched_on`).
- Contract: `models.py` -> `bgc.ts` -> `data_dictionary.md` (§1.A2-A4, §7.Z3) -> `dataIngestion.test.mjs`; older reports load (all new fields default null). Web: `utils/curatedClassification.ts` (the one reader), `CuratedCompoundClasses.tsx` on the Chemical Classification tab, the MIBiG class tile's label follows its source; tests with mutants. The panel is T606.
- Docs: `docs/chemical_classification.md` §2.4f, `docs/pipeline_five_steps.md` §5.2, README, CLAUDE.md.

Live (copy of T602's NC_007199.1 tree, `$SCRATCH/T603/live.py`): BGC_007a's class comes from gliotoxin (NP-Classifier "Amino acids and Peptides / Dipeptides"; `mibig_chemical_class` NRPS from BGC0003307, KnownClusterBlast's `NRPS:` as `kcb_cluster_type`) and the predicted peptide's "Cyclic peptides; Dipeptides; Simple diketopiperazine alkaloids" is only in `predicted_benchmark`; BGC_008 has three compound records (fumiquinazolines A, C, D: Quinazoline alkaloids, `NRPS:Type I`, BGC0000355); BGC_009 `mibig_chemical_class` is `PKS:Unknown` from BGC0000129 (pyripyropene A: Triketide meroterpenoids); BGC_003 (FunBGCs-only donor) has none, with the reason; Chemical Structure's report is unchanged; no predicted scaffold was handed to the ClassyFire stub. The stubbed ClassyFire answered nothing, so the step was `degraded` and said so.

Not done: ClassyFire on the curated compounds live (stubbed, to spare the service); `curated_classes` are empty on this tree (MIBiG records no compound classes for these four); Step 5's profiling of the curated compounds (T604); the panel (T606).
