# MIBiG label eligibility fixtures (T479)

Real data from *Aspergillus fumigatus* Af293 (NCBI GCF_000002655.1, antiSMASH 8.0.4 with the KnownClusterBlast database 4.0),
read by `tests/test_mibig_label.py`. Rebuilt with `build_fixture.py` (its docstring says how); nothing is edited by hand.

| File | Content |
| --- | --- |
| `af293_kcb_rankings.json` | the 123 ranked KnownClusterBlast entries of antiSMASH's JSON (all regions of the genome), in the JSON's own shape: the reference cluster with its `tags` and the score parts with their `pairings`. A test reads each with the parser's `_kcb_top_hit` and checks that no entry counts a gene twice (T479 comparison row C14: 0 of 123) |
| `af293_top_hits.json` | the 27 BGCs of the consolidation made **without** the T443 part (c) split (53 BGCs; the split makes 61) that have a MIBiG top hit: the BGC's gene tags, the core genes of the prediction that made the hit and the hit as the producer wrote it. A test applies the rule to them (the card's "14 of 27") |

Provenance: the consolidation of `results/GCF_000002655.1` (the web job of 2026-10-23) re-run on 2026-10-28 with the T479 code
(`funsuite consolidate --only antismash,fbgm,funbgcex,icsbgc,starfish --skip-bigscape --skip-corefinder`), the split switched off
for the measurement only.

T503 additions: `af293_top_hits.json` also holds each BGC's `core_extent_genes` (the genes of its core extent, T443 part b; the denominator of the
query-coverage floor since board decision 61), written by `build_fixture.py` from a tree consolidated with the T503 code. `build_web_records.py`
builds `web/src/tests/knownCluster.records.json` (the records the web reader of the verdict is tested on) from a consolidation with the split on.

T524 addition: `build_analogue_records.py` builds `web/src/tests/mibigAnalogue.records.json` (the records the web readers of BGC Annotate's `mibig_analogue` are tested on) from the datasets the server served for two Af293 trees of 61 BGCs, KnownClusterBlast on MIBiG 4.0 and on MIBiG 5.0rc1, each with a BGC Annotate run on the cached rows.
