# T510 · The MIBiG 5.0rc1 entry's biosynthetic class, so that T479's RiPP adaptation applies to the entry rows (split from T480)

**Status:** todo

**Feature:** BGC Annotate · `reference_homology` (`refhits_db.py`, `bgc_annotate/mibig_entry_similarity.py`) · annotation pack 2026-10-28, lane MIBiG · split from T480

Python · effort S-M · depends on: T480, T491 · related: T479 (the rule), T503

This file is self-contained. Board protocol as for every card (one task = one branch = one commit in its own worktree; no download at run
time; a missing asset is a loud pre-flight failure; every number lives in `TOOL_DEFAULTS`).

## Why this card exists

T479's label rule lets a KnownClusterBlast hit name a BGC only when a core gene of the BGC is among the paired genes, with one adaptation: for
a RiPP reference whose precursor no query matched the check is waived and the hit carries `ripp_core_rule_exempt`
(`consolidation.mibig_label.label_decision`, `is_ripp_reference(cluster_type)`). T480 applies the same rule to the BGC's similarity to the
fungal entries of MIBiG 5.0rc1 (`mibig_entry_similarity` rows), and **cannot apply that adaptation**: it needs the entry's biosynthetic class
(MIBiG's `biosynthesis.classes[].class`, `ribosomal` for a RiPP), and the class is in neither the reference table (`<refhits>/mibig.refs.tsv`,
whose metadata are the gene-level keys of `refhits_db.METADATA_KEYS`) nor the committed content manifest (`resources/refhits/mibig_5.0rc1_fungi.tsv`).
`_judge` passes `cluster_type=None`, so `is_ripp_reference` is false for every entry and a RiPP entry whose precursor no gene paired is
`core_gene_not_hit`.

Measured on *A. fumigatus* Af293 (T480's runs): asperipin 2a (BGC0001306, class `ribosomal`) pairs 3 of 4 reference genes of BGC_053
(`similarity_one_to_one` 75, `core_gene_hit` false, `label_failed` `["core_gene_not_hit"]`), while KnownClusterBlast's hit of the same
cluster (MIBiG 4.0, `cluster_type` RiPP, 2 of 4 genes) is `borderline` and stays the BGC's analogue. MIBiG 5.0rc1 has six fungal entries of
class `ribosomal`, out of 452: BGC0000627 (ustiloxin B), BGC0001306 (asperipin 2a), BGC0001398 (phomopsin A and B), BGC0002746
(dendrothelin A), BGC0002747 (lentinulin A) and BGC0003175 (omphalotin) (the JSON archive of `refhits_db.MIBIG_JSON_5`, read on 2026-10-29).

## Task

1. Carry the entry's classes into the pinned data: either a column of the content manifest (`MIBIG_CONTENT_COLUMNS`, `MibigEntry.row()`,
   `content_manifest_text`, `content_differences`, `build_mibig5_manifest.py`; setup then refuses a build whose classes differ) or a `classes`
   key of the reference table's `source_details` (a builder version bump, which re-indexes MIBiG and runs every protein against it again: the
   manifest column avoids that). The manifest column is the recommendation.
2. `mibig_entry_similarity._judge` passes the entry's class to `label_decision` (`cluster_type`), so a RiPP entry gets the adaptation and
   `ripp_core_rule_exempt`; the rows carry `entry_class` (the classes as MIBiG writes them) instead of `null`, the summary's `entry_class` note
   goes, and the dictionary §8.J1 row and the module text follow.
3. Tests: a synthetic RiPP entry whose precursor is not paired is eligible and flagged; a non-RiPP entry is not exempt; the committed manifest
   carries the six `ribosomal` entries (an integration test reads the pinned JSON archive).
4. Re-measure Af293: BGC_053's asperipin 2a entry becomes eligible (`borderline` or `true`); say whether the analogue changes.

## Verify

```bash
python -m pytest tests/test_mibig_entry_similarity.py tests/test_refhits_db.py -q
```

## Acceptance

- A RiPP entry of MIBiG 5.0rc1 is judged with the RiPP adaptation, and a report records which entry class it was judged under.

## Board review (2026-11-04)

Easier route than the card's: the entry classes are in `curated_bgc`'s `mibig_entries.jsonl` (T596, `MibigEntry.classes`), and `reference_homology` already requires `curated_bgc`. Six fungal RiPP entries are affected. Check whether `curated_match` needs the same RiPP adaptation.
