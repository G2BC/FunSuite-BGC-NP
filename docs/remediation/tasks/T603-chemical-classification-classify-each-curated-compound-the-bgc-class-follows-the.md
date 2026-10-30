# T603 · Chemical Classification: classify each curated compound; the BGC class follows the curated set; `mibig_chemical_class` from the reliable donor

**Status:** todo (pack id T592, renumbered at import; decision 56 Q5 precedence; D-C5 of T608)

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
