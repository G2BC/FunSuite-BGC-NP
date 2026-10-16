# Trimmed real excerpts for the per-core routing evidence (T227)

What Step 2's `routing_evidence.py` reads, cut from real Step 1 output of three samples of the author's
host. Nothing here is hand-written: every file below is a byte-for-byte excerpt of what the tool wrote,
with the parts the reader never looks at removed (listed per file). `tests/test_routing_evidence.py` binds
the reader to them, among them the module counts of the approved appendix of
`docs/step_02_structure_routing_impact.md` (demo BGC_007 3 and 3, BGC_008 4 and 4, `GCF_000585535.1`
BGC_052 **1 and 2**).

## Provenance

| item | value |
| --- | --- |
| samples | the demo *Aspergillus fumigatus* Af293 chromosome 6 (`NC_007199.1`, `~/funsuite-demo/results-full`), `GCF_000585535.1` and `Rickiella_edulis` (the main checkout's `results/`) |
| antiSMASH | 8.0.4, region GenBank files `<record>.regionNNN.gbk` and the record JSON; run dates 2026-09-30 (demo), 2026-10-01 (`GCF_000585535.1`), the `Rickiella_edulis` run of 2026-10-01 |
| FunBGCeX | 1.0.1, `results/<genome>_results/CSVs/<genome>_analysis.csv` (`-m all`, the `funbgcex_mining` rule), 2026-09-30 and 2026-10-01 |
| f-BGM | its `putative_core_enzyme` map, as the Step 1 consolidation kept it on the BGC's `ToolEvidence` |
| excerpted | 2026-10-08, by a one-off script that is not committed (it reads the originals read-only) |

## Files

Under each `<sample>/`:

| file | what | left out |
| --- | --- | --- |
| `antismash/<record>.regionNNN.gbk` | the region's header (`LOCUS` to the `antiSMASH-Data` structured comment with `Orig. start`), the `source` and `region` features (`contig_edge`), the `CDS` of the cores (with `gene_kind` and `gene_functions`), **every** `aSDomain` of the NRPS/PKS domain module and every `aSModule`, verbatim | every other CDS / gene / mRNA / PFAM_domain / TIGRFam `aSDomain` / `CDS_motif` / cluster feature, the `/translation` qualifiers, the sequence (`ORIGIN` is empty) |
| `antismash/NC_007199.1.json` (demo only) | the `antismash.modules.active_site_finder` module of the record, verbatim (`pairings`: the PKS, thioesterase and carrier checks), and (T229) the `antismash.modules.nrps_pks` module's `schema_version`, `record_id` and `region_predictions`, verbatim (regions 2 to 6) | the rest of the 10.8 MB JSON (the `domain_predictions` and `consensus` of the `nrps_pks` module included) |
| `funbgcex/results/<genome>_results/CSVs/<genome>_analysis.csv` | the header columns the reader uses (`locus_tag`, `scaffold`, `start`, `end`, `length`, `BP`, `core`, `domain_organization`, `Pfam`, `known_homologue`, `known_homologue_identity`), the core rows of the excerpted BGCs and the three proteins before the first one | the other 1 237 (demo) proteins and 21 columns. **Tracked with `git add -f`**: `.gitignore` ignores `*.csv` and every directory named `results/`, which this path contains |
| `consolidated_excerpt.json` | the real `ConsolidatedBGC` records of the excerpted BGCs, with the `antiSMASH_8`, `FunBGCeX` and `f-BGM` `ToolEvidence` (their `all_genes`, `core_genes`, `products`, `putative_core_enzyme` metadata, unchanged) and the genes of the cores | the other tools' evidence, the other genes, `mibig_top_hit`, the mobilome, `metadata` |
| `NC_007199.1/step2_prediction_before_T227.json` | the real `BGC_008` record of the demo's `structures/step2_predictions.json` as the build before T227 wrote it (2026-09-30): an older report, with no `cores`, no `predictor_calls` (and no `structure_completeness`) | the rest of the report |

The excerpted BGCs, with what each exercises:

| BGC | file(s) | exercises |
| --- | --- | --- |
| demo BGC_001 | `NC_007199.1.region001.gbk` | a terpene region: no `aSModule`, `contig_edge` false; FunBGCeX `TC (Pyr4)`; the BGC with its antiSMASH directory removed |
| demo BGC_007 | `NC_007199.1.region004.gbk` | two NRPS proteins (`C-A-T-E`, `A-T-C-A-T-C-T`) and a chimeric terpene synthase; 3 A-T modules by antiSMASH and by FunBGCeX; an incomplete module (`Condensation` + `ACP`); f-BGM `NRPS` |
| demo BGC_008 | `NC_007199.1.region005.gbk` | `A-T-CT` and `A-T-C-A-T-E-C-A-T-CT`: 4 and 4 |
| demo BGC_009 | `NC_007199.1.region006.gbk`, the JSON | an HR-PKS on the minus strand: `Iterative-KS`, an `iterative` module, the DH triad check `found: False` |
| `GCF_000585535.1` BGC_028 | `NW_006912928.1.region001.gbk` | `A1O5_05364`: antiSMASH rule `isocyanide-nrp` and FunBGCeX `ICS,NRPS-like`, one protein with two classes |
| `GCF_000585535.1` BGC_052 | `NW_006912960.1.region001.gbk` | `A1O5_12947` `A-T-C-A-T-CT`: 1 module by antiSMASH, 2 by FunBGCeX, the one disagreement of the 116 BGCs |
| `Rickiella_edulis` BGC_008 | `RICKED_scaf_5.region001.gbk` | a `PPPS` protein FunBGCeX keeps in its analysis file and no FunBGCeX cluster holds: antiSMASH's `terpene-precursor` only |
| `Rickiella_edulis` BGC_027 | `RICKED_scaf_74.region002.gbk` | an NRPS with antiSMASH rules `NRP-metallophore` and `NRPS`, and the siderophore enzyme with `NRP-metallophore` only |

## Added by T228 (the structure route)

| file | what | provenance |
| --- | --- | --- |
| `routing_cases.json` | 21 real BGCs of the four samples of the author's host (demo `NC_007199.1` and `NC_007198.1`, `Rickiella_edulis`, `GCF_000585535.1`): per BGC the T227 `cores` as `funsuite structure` wrote them, the consolidated `mibig_top_hit` and `funbgcs_similar_bgc`, the CoreFinder classes (`class_votes`), the A domains reduced to `domain_id`, `locus_tag`, `domain_type`, `predicted_substrate`, `tool` and `predictor_calls`, the `consensus_class` and the old gate's `tractability_tier`, and `approved`: the locus route and `mixed_locus` that section 10 of `docs/step_02_structure_routing_impact.md` gives the BGC | cut on 2026-10-08 by a one-off script (not committed) from the base build's `step2_predictions.json` (cores without route fields) and the consolidated reports, all read-only copies |
| `antismash_8.0.4_rules.txt` | the 103 rule names of antiSMASH 8.0.4 with their level (`strict` 90, `relaxed` 7, `loose` 6) | read from `detection/hmm_detection/cluster_rules/{strict,relaxed,loose}.txt` of the `funsuite-antismash` environment (never by importing antiSMASH) |
| `funbgcex_1.0.1_labels.txt` | the 32 FunBGCeX labels in upstream rank order | the keys of the `preference` dict of `funbgcex/BGfinder.py` |
| `fbgm_families.txt` | the 7 f-BGM core-enzyme families and `Other` | the default of `--pred_score_threshold_core_enzyme` in `f-bgm.py` (clone at 1d5430b) |

The three snapshots are what `tests/test_routing_mapping.py` classifies (decision D8); its integration tests compare them with the installed tools.

## Added by T229 (the analog hit and `hint_smiles`)

| file | what | provenance |
| --- | --- | --- |
| `antismash/NC_007199.1.json` | gained the `nrps_pks` module's real `region_predictions` of the demo: region 2 `NC([*])C(=O)O`, 3 `NC([*])C(=O)O`, 4 `(Phe - Ser) + (D-Trp)` (a whole SMILES, two candidate clusters 4 and 5), 5 `(Ala) + (X - D-Trp - Ala)` and 6 `(pk)` `C([*])C(-O)` (the HR-PKS) | cut on 2026-10-08 from the demo's `antismash/NC_007199.1.json` (read-only copy), `json.dumps(indent=1)` as before |
| `Rickiella_edulis/antismash/Rickiella_edulis.json` | the `nrps_pks` `region_predictions` of the record `RICKED_scaf_74`: region 1 (a PKS, `C(C)CC(=O)O`) and region 2 (BGC_027, the siderophore NRPS, four wildcard residues), which tell a BGC's own region from another region of the same record | cut the same way from the `Rickiella_edulis` run of 2026-10-01 |
| `GCF_000585535.1/antismash/GCF_000585535.1.json` | the `nrps_pks` `region_predictions` of `NW_006912928.1` (BGC_028) and `NW_006912960.1` (BGC_052): one unknown residue each | cut the same way from the `GCF_000585535.1` run of 2026-10-01 |
| `routing_cases.json` (T228) | also the source of the real `mibig_top_hit` and `funbgcs_similar_bgc` the analog-hit tests read: a MIBiG hit (demo BGC_007, 008, 009), a FunBGCs entry only (`GCF_000585535.1` BGC_019), both (BGC_052), a FunBGCs entry kept in `mibig_top_hit` by a report written before T134 (`Rickiella_edulis` BGC_027, 003, demo BGC_003), neither (demo BGC_002) | see above |

The excerpts add no `active_site_finder` module for the `Rickiella_edulis` and `GCF_000585535.1` records, so the T227 expectations for their cores (no integrity checks) are unchanged. `tests/test_routing_analog_hint.py` binds the readers to them.
