# T617 · Chemical Structure: re-assemble an S2 or S3 record's structure with the curated A-domain substrates (alternatives)

**Status:** todo (split from T602, task 4: its second half)

**Feature:** Chemical Structure · `curated_substrate_calls` · RAIChU alternatives · curated pack 2026-10-30, lane Chemistry

Python · effort M · depends on: T602

## Why this card exists

T602 task 4 asked that MIBiG's A-domain substrates enter `predictor_calls` as `curated:mibig` calls ranked first and feed the alternatives of S2 and S3 records. T602 recorded the curated substrate calls (`TierAStructurePrediction.curated_substrate_calls`, `curated_architecture`, data dictionary §7.Z2) beside the predictor calls, where the curated module architecture equals the predicted A domains in number and gene order, because (1) the prediction is the benchmark and Chemical Structure's report is never rewritten by the join, and (2) the join runs in the root environment, which has no RAIChU, so it cannot assemble anything. Measured on NC_007199.1 after T453: FmqA's first A domain is *called* anthranilic acid (PARAS vote fraction 0.915) but *drawn* as Ala (Stachelhaus-NN, `first_drawable_call`), because RAIChU has no anthranilate unit (`raichu_substrate: null`; open card T469 part 1); MIBiG BGC0000355 module 1 supplies the substrate with its SMILES.

## Task

1. Decide where a re-assembly with the curated substrates runs (a second pass of `funsuite chemical-structure` in `funsuite-raichu` that reads the join, which breaks "Chemical Structure never reads BGC Annotate" unless it reads only `structure_of_record.json`; or a step of the join in the RAIChU environment): the user decides.
2. For an S2 or S3 record with a matching architecture, assemble the structure with the curated substrates as the first option (`score_type: curated`, `rank` 1) and record it as a ranked alternative of the record (never the headline, never scored or sent to a service), with the substrate RAIChU cannot draw (anthranilate) named in the record.
3. The architecture rule (`curated_join.curated_substrate_calls`) is conservative (equal number and gene order); T607 may relax it after measuring.

## Acceptance

NC_007199.1 BGC_008: the alternative assembled with MIBiG BGC0000355's substrates, or the record says which substrate RAIChU cannot draw. Chemical Structure's headline fields are byte-identical.
