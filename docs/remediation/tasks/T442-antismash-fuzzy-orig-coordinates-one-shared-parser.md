# T442 · antiSMASH region GenBanks: one shared parser for the fuzzy `Orig. start` / `Orig. end`

**Status:** done (branch `t442-antismash-fuzzy-orig-coordinates`, this commit; pytest 5681 passed, ruff 0; 43 Af293 region files: 16 changed, 0 raised; Chemical Structure re-run + `structure_routes.tsv` diff left for the merge round; acceptance re-run on Af293 done 2026-10-28 (t442-acceptance-af293-structure-routes, this commit))

**Feature:** BGC Mining

## Why (audit C01)

antiSMASH writes the region's Biopython location into the `Orig. start` / `Orig. end` of a region GenBank, with fuzzy markers (`Orig. start :: <2273972` in `NC_007199.1.region004`). `chemical_structure._antismash_orig_bounds` did `int(...)` on the raw text, so the value raised, was swallowed and the file was read as having no origin: its domains, CDS and region span were file-relative (origin 0). 16 of the 43 region files of the Af293 run were read that way, which feeds the region selection by overlap, the A-domain coordinates and the routing evidence (`routing_evidence.read_region_evidence`). Only the consolidation parser stripped the markers.

## Outcome

- New `src/funsuite_bgc_np/antismash_region_comment.py`: `read_region_bounds(record, source)` returns `RegionBounds(start, end, start_fuzzy, end_fuzzy)` (`.span` is the 1-based inclusive span) or `None` when the record has neither key; `parse_orig_coordinate` accepts digits after one optional `<` / `>`.
- A comment that is there and cannot be read (another text, an empty value, only one of the two keys) raises `AntismashRegionCommentError` (a `ValueError`) naming the file; nothing falls back to origin 0.
- Used by `chemical_structure` (`antismash_region_origin`, `antismash_region_span`; the old private `_antismash_orig_bounds` is gone), `routing_evidence.read_region_evidence`, and `consolidation/parsers/antismash.py` `_region_span` (its own strip is gone). BiG-SCAPE's staging only tests that the key exists (`_REGION_EXTRACT_KEY`), it reads no number, so it is unchanged.
- Callers: the harvest and `read_region_evidence` already report a `ValueError` by file name; `antismash_region_lookup` returns `(None, reason naming the file)`; the consolidation drops the region with a note.
- The fuzzy flag is returned by the parser but NOT recorded in any report: no field exists for it, and adding one is a data-contract change (`models.py` + `web/src/types/bgc.ts` + `docs/data_dictionary.md`), left for a decision.
- Tests: `tests/test_antismash_region_comment.py` (synthetic region GenBank with the real comment shape; every reader; unparseable comments raise; lookup names the file). Docs: `docs/chemical_structure.md` §5 rule.
- Measured, read-only: the 43 region files of `results/GCF_000002655.1/antismash/`: 16 change from `None` to their real bounds (all 16 fuzzy), 0 raise.
- Not done in the fix commit, done afterwards: re-running Chemical Structure on the Af293 run and diffing `structure_routes.tsv` before/after (the acceptance step; see "Acceptance re-run (2026-10-28)" below).

## Acceptance re-run (2026-10-28)

Acceptance of plan §1 row 1 (Claude Science "missing issue 5"): `funsuite chemical-structure` on the Af293 run before and after T442, with every changed row explained. Verdict at the end: **accepted, no bug found, no new card.**

### Method

- **Input (read-only source, copied):** `results/GCF_000002655.1` of the main checkout, with what the step reads and nothing else, cloned (`cp -c`) into two private trees `A/` and `B/`: `consolidated/fungi_bgc_consolidated.json` (byte-equal to the source: it is BGC Mining's report, written on 2026-10-22, and T442 does not change what the consolidation writes), `antismash/` (the result JSON, the record-level `GCF_000002655.1.gbk` and the 43 `*.regionNNN.gbk`) and `funbgcex/` (the analysis table the routing evidence reads; f-BGM's evidence travels inside the consolidated report). Nothing was written into the main checkout.
- **A = before T442:** a detached worktree at `d8a452c0` (`667d0983^`). **B = after:** `9eb769c1` (main). Same input, same flags:
  `funsuite chemical-structure <tree>/GCF_000002655.1 --skip-bgc-map --cpus 4 --log-dir <tree>/logs` (engine `ensemble`, RAIChU on, no `--paras`; BGC-MAP is skipped because it needs 38-50 GB on a whole sample).
- **Which code ran:** `funsuite-raichu`'s interpreter through a wrapper that puts the worktree's `src` first on `sys.path`, imports `funsuite_bgc_np`, asserts its `__file__` is under that worktree and that `antismash_region_comment.py` exists exactly for B (and the old `_antismash_orig_bounds` exactly for A), and then calls `funsuite_bgc_np.cli.main(argv)`. The printed line `RUN_CS: code under .../wt-t442-base/src/... (before T442)` / `(after T442)` is in each run's output. No subprocess leaves that interpreter (BGC-MAP, PARAS and MASPR are not asked).
- **Cost:** 6.6 s and 862 MB (A), 7.3 s and 847 MB (B), exit 0.
- **A is the run the audit looked at:** A's `structure_routes.tsv` and `stachelhaus_nn_predictions.tsv` are byte-identical to the ones in `results/GCF_000002655.1/chemical_structure/` (written 2026-10-22), A records the same 16 `antismash-gbk` warnings as that report, and the only differences between A's `chemical_structure.json` and that report are the PARAS and BGC-MAP fields (opt-in or skipped here) and the additive keys of T430 (`bgc_map_error`, `ripp_hunter_error`).
- **Diff:** `structure_routes.tsv` and `stachelhaus_nn_predictions.tsv` by bytes; `chemical_structure.json` by a structural walk of every field of every prediction (53) with the run directory and `created_at` normalised; `hints/` and `raichu/` by bytes; the 16 fuzzy files from the `Orig.` lines as written; the region each BGC takes from `antismash_region_lookup` run under each worktree's code.

### Result

| What | A (before) | B (after) |
| --- | --- | --- |
| `structure_routes.tsv` (53 locus rows + 79 core rows) | | **byte-identical to A** |
| Locus routes | 4 Assembled, 7 Partial, 11 Homology analog, 21 Class only, 8 Needs review, 2 Skipped | the same, BGC by BGC |
| `stachelhaus_nn_predictions.tsv`, `hints/` (31 files), RAIChU pathway SVGs (4) | | byte-identical |
| RAIChU product SVGs (4) | | differ by bytes only in matplotlib's `dc:date` and clip-path ids (identical once those two are removed: the file is not byte-reproducible run to run) |
| SMILES, monomer sequences, cyclic SMILES, `raichu_details`, `a_domains`, `structure_alternatives` of the 4 Assembled BGCs | | equal |
| `chemical_structure.json`: predictions with any differing field | | **10 of 53** (8 coordinates, 2 message texts); the other 43 equal |
| `metadata.chemical_structure_warnings` | 18 (16 `antismash-gbk` + 2 `ripp-hunter`) | 2 (`ripp-hunter`) |
| Region file chosen for each BGC | 43 BGCs with a file, 10 with none | the same 43 files and the same 10 `None` |

**Routes, reasons, module counts and SMILES: nothing changed.** Every route, `route_reasons`, `mixed_locus`, `module_counts` (antiSMASH / FunBGCeX / agree) and `contig_edge` of the 79 cores is the same. What changed is the **coordinates of antiSMASH-sourced evidence read from the region GenBanks**, and the warnings that said they were wrong:

- `cores[].domain_architecture[]` `start`/`end`: **47** antiSMASH domains in 9 cores of 8 BGCs; `cores[].modules[]` `start`/`end`: **13** modules. All 60 values moved by exactly the stripped `Orig. start` of their region file (e.g. 2,273,972 for `NC_007199.1.region004`), from file-relative to scaffold coordinates.
- Check against the consolidated gene extents (an independent source: the input's gene coordinates): **B places 212 of 212 antiSMASH domains and 59 of 59 modules inside their gene; A placed 165 of 212 and 46 of 59** (the 47 and 13 that moved). The 227 FunBGCeX-sourced domain entries carry no coordinates in either run. The core `start`/`end` (the gene's own extent) is equal to the consolidated gene in both runs for all 79 cores.
- Warnings: the 16 "has no readable 'Orig. start' / 'Orig. end' comment, so its domain coordinates are relative to the file" entries and their 2 per-BGC copies (BGC_015, BGC_043) are gone. The 2 `ripp-hunter` entries stay (BGC_039, BGC_053); only the span list inside their text changes: `NC_007199.1.region001.gbk without Orig. start/end` became `NC_007199.1.region001.gbk 75194-133698`, and the same for the other fuzzy files (`metadata.ripp_hunter_error` of the two records carries the same text).
- Region selection did not change. In A the region a BGC's antiSMASH evidence names was taken without a span check when its span was unreadable (`named_regions.append((0, path))`), so the 16 fuzzy files were chosen exactly as they are now. In B every one of the 43 chosen files is checked and its span overlaps its BGC; the 10 BGCs with no region overlap none of the spans of their scaffold's region files either (BGC_039 and BGC_053 among them: their "RiPP precursor search not run" is genuine, as the audit said).

### The 16 fuzzy region files

`Orig.` as written in the file; span = `Orig. start + 1` .. `Orig. end`. A read every one of them as "no `Orig.`" (origin 0); B reads the number without its marker. Each file serves exactly one BGC.

| Region file | `Orig. start` / `Orig. end` | Span B | BGC (route) | Cores in the file | Output changed |
| --- | --- | --- | --- | --- | --- |
| NC_007194.1.region001 | 322043 / `>`395585 | 322044-395585 | BGC_001 (Homology analog) | AFUA_1G01010 PKS_HR | yes: 6 domains, 1 module (+322043) |
| NC_007194.1.region003 | 3477223 / `>`3512251 | 3477224-3512251 | BGC_003 (Skipped) | AFUA_1G13160 TERPENE_PRECURSOR | no |
| NC_007194.1.region006 | `<`4838325 / 4918979 | 4838326-4918979 | BGC_007 (Homology analog) | AFUA_1G17740 PKS_HR | yes: 5 domains, 1 module (+4838325) |
| NC_007195.1.region004 | 4746272 / `>`4842447 | 4746273-4842447 | BGC_011 (Needs review) | AFUA_2G17990, AFUA_2G18040 PT_TAILORING | no |
| NC_007196.1.region004 | `<`3380869 / 3466923 | 3380870-3466923 | BGC_015 (Assembled) | AFUA_3G12920 NRPS_MODULAR, AFUA_3G12930 PT_TAILORING | yes: 7 domains, 3 modules (+3380869); SMILES unchanged |
| NC_007197.1.region003 | `<`902582 / 934899 | 902583-934899 | BGC_021 (Class only) | AFUA_4G03250 TERPENE_SYNTHASE | no |
| NC_007197.1.region005 | 3806930 / `>`3873770 | 3806931-3873770 | BGC_026 (Homology analog) | AFUA_4G14560 PKS_NR | yes: 5 domains, 1 module (+3806930) |
| NC_007197.1.region006 | `<`3874283 / 3909273 | 3874284-3909273 | BGC_027 (Class only) | AFUA_4G14770 TERPENE_SYNTHASE | no |
| NC_007198.1.region001 | 0 / `>`25947 | 1-25947 | BGC_028 (Class only) | AFUA_5G00110 TERPENE_SYNTHASE | no (`Orig. start` is 0: origin 0 was right by chance) |
| NC_007198.1.region002 | `<`389542 / 424582 | 389543-424582 | BGC_030 (Class only) | AFUA_5G01590 TERPENE_SYNTHASE | no |
| NC_007198.1.region009 | `<`3845840 / `>`3944487 | 3845841-3944487 | BGC_037 (Class only) | AFUA_5G15060 TERPENE_SYNTHASE | no |
| NC_007199.1.region001 | `<`75193 / 133698 | 75194-133698 | BGC_038 (Class only) | AFUA_6G00460 TERPENE_SYNTHASE | no |
| NC_007199.1.region003 | `<`1971540 / 2056507 | 1971541-2056507 | BGC_043 (Partial) | AFUA_6G08560 NRPS_LIKE | yes: 3 domains, 1 module (+1971540) |
| NC_007199.1.region004 | `<`2273972 / 2410042 | 2273973-2410042 | BGC_044 (Class only) | AFUA_6G09610, AFUA_6G09660 NRPS_MODULAR; AFUA_6G09770 TERPENE_SYNTHASE | yes: 10 domains, 4 modules (+2273972) |
| NC_007200.1.region001 | 6016 / `>`109190 | 6017-109190 | BGC_047 (Class only) | AFUA_7G00160 PKS_NR; AFUA_7G00170 PT_TAILORING; AFUA_7G00260, AFUA_7G00300 TERPENE_SYNTHASE | yes: 5 domains, 1 module (+6016) |
| NC_007201.1.region003 | `<`572581 / 667026 | 572582-667026 | BGC_052 (Class only) | AFUA_8G02350 PKS_NR; AFUA_8G02390, AFUA_8G02400 TERPENE_SYNTHASE; AFUA_8G02410 PT_TAILORING | yes: 6 domains, 1 module (+572581) |

**Eight files changed output; eight changed nothing.** The eight that changed nothing hold only cores with no antiSMASH domain or module to place: a terpene precursor, terpene synthases and tailoring prenyltransferases have an empty `domain_architecture` and no `modules` (0 of each in A and B), so the origin of the file has nothing to shift; `NC_007198.1.region001` has `Orig. start` 0, so its origin was right even when the whole comment was dropped. The consolidated BGCs they serve are named, routed and described by locus tags and classes, which never depended on the file's coordinates. In this run only PKS, NRPS, NRPS-like, ICS and fused PKS-NRPS cores carry antiSMASH domains or modules (the 38 terpene precursor, terpene synthase, tailoring prenyltransferase, DMATS and RiPP cores carry none), and all eight changed files hold at least one such core.

Why no route moved: routing reads each core's protein, class labels, module counts and `region_file`, not its coordinates, and the coordinates read from the region files are evidence recorded beside the route. The four Assembled BGCs gave the same four SMILES: the one in a fuzzy file (BGC_015) holds no KR / DH / ER / TE / TD `aSDomain`, so RAIChU's collinear ordering of module domains with A domains (`harvest_module_domains`, which also uses the origin) had nothing to mis-order. A PKS on the Assembled route inside a fuzzy region would have been the exposed case; Af293 has none (its four Assembled BGCs are NRPS, and every PKS core sits in a Homology analog, Class only or Needs review BGC).

### The 8 characterised clusters of the audit

The ground truth (`af293_ground_truth.csv`, 21 clusters) places 8 in a fuzzy region, as the audit said. Six changed output, two did not:

| Cluster | BGC (route) | Fuzzy file | Output |
| --- | --- | --- | --- |
| gliotoxin | BGC_044 (Class only) | NC_007199.1.region004 | coordinates fixed (below) |
| trypacidin | BGC_026 (Homology analog) | NC_007197.1.region005 | coordinates fixed |
| hexadehydroastechrome | BGC_015 (Assembled) | NC_007196.1.region004 | coordinates fixed; SMILES unchanged |
| neosartoricin / fumicycline | BGC_047 (Class only) | NC_007200.1.region001 | coordinates fixed |
| fumigermin | BGC_001 (Homology analog) | NC_007194.1.region001 | coordinates fixed |
| sartorypyrone | BGC_052 (Class only) | NC_007201.1.region003 | coordinates fixed |
| helvolic acid | BGC_027 (Class only) | NC_007197.1.region006 | none: terpene synthase core, no domains |
| fumigaclavine | BGC_011 (Needs review) | NC_007195.1.region004 | none: tailoring prenyltransferase cores, no domains |

### Gliotoxin (NC_007199.1, AFUA_6G09630-AFUA_6G09745), explicitly

It is BGC_044, served by `NC_007199.1.region004.gbk` (`Orig. start :: <2273972`, `Orig. end :: 2410042`; span B 2273973-2410042 overlaps the BGC by 136,070 bp). Route `B_CLASS`, `mixed_locus` true (the NRPS cores share the locus with the terpene synthase AFUA_6G09770), `route_reasons`, `status`, per-core routes and `module_counts` equal in A and B. What changed, all by +2273972:

| Core | Gene extent (consolidated) | Domains moved | Modules moved | Example (A -> B) |
| --- | --- | --- | --- | --- |
| AFUA_6G09660 (gliP), NRPS_MODULAR, `-` | 2352620-2359124 | 7 (2 AMP-binding, 2 PP-binding, 2 condensation, 1 ACP) | 3 | first AMP-binding 83882-85116 -> 2357854-2359088; module C+ACP 78657-80138 -> 2352629-2354110 |
| AFUA_6G09610, NRPS_MODULAR, `-` | 2339538-2343356 | 3 (AMP-binding, PCP, epimerization) | 1 | AMP-binding 67515-68682 -> 2341487-2342654 |
| AFUA_6G09770, TERPENE_SYNTHASE | 2392565-2395042 | 0 | 0 | |

Before, none of gliP's 7 coordinate-bearing domains fell inside the gene; after, all do. **CHEM-04 is answered:** `a_domains` of BGC_044 is 0 in A and in B, so the missing A-domain records are the route's doing (a `B_CLASS` locus runs no engine and records none), not C01's; the fix only puts the domains that the cores do carry on the right bases.

### Supplementary: the same input without the record-level GenBank

In this tree the harvester's `a_domains` were already right in A because it reads `GCF_000002655.1.gbk` (the whole record, origin 0) after the region files and a domain id keyed in `gbk_domains` is overwritten by it (the audit's C01 note), so the bug reached only the routing evidence. To see what the harvester alone would have done, A and B were run again on trees without that file (`A2`, `B2`, otherwise the same): routes still byte-identical to A's and B's; **A2 differs from A in BGC_015 (2 A domains: 49412-50635 and 52637-53840 instead of 3430281-3431504 and 3433506-3434709) and BGC_043 (1 A domain: 51934-52841 instead of 2023474-2024381), file-relative where the gene `AFUA_3G12920` lies at 3430194-3436923; B2 equals B in every prediction (0 of 53 differ).** So the fixed code does not depend on the record-level file for these coordinates. antiSMASH always writes that file, so this is a robustness check, not the run's behaviour.

### Verdict

T442 meets its acceptance. On Af293 (53 BGCs, 43 region files, 16 fuzzy) the fix changes no route, reason, module count, A-domain record or SMILES; it moves 47 domain and 13 module coordinates of 9 PKS/NRPS cores in 8 BGCs from file-relative to scaffold coordinates (each by exactly the stripped `Orig. start`, each now inside its gene), removes the 16 warnings that described the problem, and corrects two RiPP-skip messages. Eight fuzzy files change nothing because their cores hold no domains; the audit's counts (16 of 43 files, 8 of 21 characterised clusters, gliotoxin included) are confirmed, and its worry that BGCs without antiSMASH evidence would lose region-level evidence did not occur here (BGC_039 and BGC_053 overlap no region with correct coordinates either). No defect was found, so there is no card T465.

Not covered: BGC-MAP (skipped), PARAS and MASPR (not asked), the consolidation parser and BiG-SCAPE staging (BGC Mining was not re-run; the consolidation already stripped the markers and BiG-SCAPE's staging reads no number), and a PKS-on-the-Assembled-route case in a fuzzy region, which Af293 does not have (the synthetic test in `tests/test_antismash_region_comment.py` is the only cover of that path). The fuzzy flag is still recorded nowhere (the card's open point).

Reproduce (scratch trees; set `FUNSUITE_STACHELHAUS_NN_DIR` to the checkout's `third_party/stachelhaus_nn` when the worktree has no `third_party`):

```bash
# wrapper run_cs.py: sys.path.insert(0, "<worktree>/src"); import funsuite_bgc_np; assert its __file__ is under <worktree>;
#                    assert antismash_region_comment.py exists only for the "after" tree; sys.exit(funsuite_bgc_np.cli.main(argv))
~/miniforge3/envs/funsuite-raichu/bin/python run_cs.py <worktree> before chemical-structure <A>/GCF_000002655.1 --skip-bgc-map --cpus 4 --log-dir <A>/logs
~/miniforge3/envs/funsuite-raichu/bin/python run_cs.py <worktree> after  chemical-structure <B>/GCF_000002655.1 --skip-bgc-map --cpus 4 --log-dir <B>/logs
cmp <A>/GCF_000002655.1/chemical_structure/structure_routes.tsv <B>/GCF_000002655.1/chemical_structure/structure_routes.tsv
```
