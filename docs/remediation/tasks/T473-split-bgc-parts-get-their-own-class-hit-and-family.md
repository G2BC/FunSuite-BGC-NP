# T473 · A part of a split BGC gets its own consensus class, its own MIBiG hit and its own family

**Status:** todo (split off from T443 part (c), 2026-10-28; no decision needed except the first item's choice of what a class is made from)

**Feature:** BGC Mining (consolidation): what a part of a split consensus BGC says about itself

Python and web · effort M · depends on T443 part (c) (`consolidation/split.py`, `docs/bgc_mining.md` §4.2.3) · board decisions 56 and 57 · related: T437 (the taxon relation of curated hits), T443 part (d) (tiers)

## Why this card exists

T443 part (c) cuts a consensus BGC that holds several independent core anchors into parts, each a BGC with its own genes, envelope, core, anchors, tier and predictions. It built the parts from **the predictions that overlap each one**, so a part inherits the whole tool predictions of the antiSMASH region, which are the size of the whole, and values of a part that are still the whole's:

- **`consensus_class`.** The three parts of Af293's `BGC_050` (fumitremorgin, fumagillin, pseurotin) are all "Hybrid PKS-NRPS" because antiSMASH's region says `NRPS, indole, T1PKS, terpene` and FunBGCeX's `BGC53` says `PKS-NRPS, HR-PKS, TC (UbiA)`; fumagillin is a PKS-terpene meroterpenoid. Every consumer of the class (BGC-MAC's input class, the rule-based class, the Explorer, the dashboard's class counts) reads it.
- **`mibig_top_hit`** is the highest-scoring hit among the overlapping predictions: antiSMASH's KnownClusterBlast top hit of the region (one per region), so every part of a region shows the same hit although the ranking of the region holds one entry for each (fumagillin `BGC0001067.5`, pseurotin `BGC0001037.5`; `RawBGC.antismash_structure.donors` already carries them with the genes they paired).
- **`gcf_id`** (cohort runs only, T451) and **`reference_family`** (T451) were first copies of the whole's. **Done in the merge of T451 into part (c)** (`merger.part_reference_family`, `part_predictions`): a part's `reference_family` is made of the entries reached through the BiG-SCAPE records that lie wholly inside it, plus the entries of a record that spans the cut that antiSMASH's KnownClusterBlast paired with a gene of the part; an entry no pairing places is left out of every part and listed in `metadata.reference_family_unplaced`; a part's `gcf_id` is the family of its own records first, else the spanning record's, said in `metadata.gcf_id_from`. Pinned on synthetic BGCs only (no Af293 run with the MIBiG references was made: about 15 minutes); what is left is to check it on one real run and, for the spanning record's family, whether BiG-SCAPE can give a per-part answer (it cannot today: it places whole records).
- **The tier** counts the detectors of the overlapping predictions (a part that only an antiSMASH region and one FunBGCeX cluster overlap is Medium however small its own evidence), and part (d) rebuilds the tier on independent evidence.

## Task

1. A part's `consensus_class` is made from what the tools say about **the part's own anchors** (the classes of `BgcAnchor.classes`, the approved routing mapping's canonical classes, already recorded), through the same `synthesize_consensus_class` mapping, and records its basis (`metadata.class_basis`); a whole BGC keeps today's rule. Decide whether a class label of a prediction that overlaps several parts is narrowed to the part's protoclusters (antiSMASH `products` of the protoclusters whose core the part holds) or replaced by the anchors' classes; the second needs no new reading.
2. A part's `mibig_top_hit` is the highest-scoring KnownClusterBlast ranking entry that **paired a gene of the part** (`AntismashDonor.genes`), with its `synteny_genes` cut to the part's genes; the MIBiG search (`mibig_blast`) already runs on the merged BGCs and reads the part's own proteins. `funbgcs_similar_bgc` likewise, by the FunBGCeX cluster that holds the part's anchors.
3. A part's `gcf_id`: the family of the predictions that hold the part's core genes (BiG-SCAPE's edges name the first part a prediction overlaps today: `etl.link_bigscape_edges`), or, if that cannot be told per part, said as "the family of the region" in the record.
4. Docs: `docs/bgc_mining.md` §4.2.3 (the "what it does not do" sentence), `docs/data_dictionary.md` §2; tests on a synthetic split BGC and on the real Af293 run (`BGC_050a`/`b`/`c` get fumitremorgin-, fumagillin- and pseurotin-like classes and hits; the unsplit BGCs' bytes do not move).

## Acceptance criteria

- On Af293, the three parts of `BGC_050` do not share one class and one MIBiG hit; fumagillin's part names `BGC0001067.5`; every unsplit BGC's `consensus_class`, `mibig_top_hit` and `gcf_id` is byte-identical to the base.
- An older report loads unchanged; the new record says how the class was made.
- No new detector is counted as a tool of a BGC; the tier rule stays part (d)'s.
