# T536 · KnownClusterBlast data built from MIBiG 5.0rc1 with antiSMASH's own builder

**Status:** done (branch `t536-kcb-from-mibig-5`, this commit; verified: antiSMASH's own builder run for real on MIBiG 4.0's inputs and on 5.0rc1's, `funsuite setup`'s code path (`bootstrap_kcb_mibig5`) run for real into a scratch antiSMASH database root with the committed content manifest accepted, real antiSMASH 8.0.4 run on Af293 chromosome 6 against 4.0 and 5.0, the Af293 consolidation under both databases, the unit tier; not verified: `funsuite setup` itself in the main checkout (it was never run there), a live Snakemake job, the web (unchanged), a full-genome antiSMASH run, the licence of the 5.0rc1 archive)

**Feature:** BGC Mining · antiSMASH KnownClusterBlast, FunSuite's MIBiG search (`mibig_blast`) and the MIBiG label rule (T479) · annotation pack 2026-10-28, lane MIBiG

Python · Snakemake env · docs · effort L · depends on: T491 (5.0rc1 pins, `ncbi_nuccore.py`), T479 (label rule) · related: T480, T439 · split-off card: T537

This file is self-contained. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main
checkout, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing binary, package,
or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`.

## Decided (the user, 2026-10-29)

The user's request: "Look at all references to MIBiG (including inside antiSMASH) and ensure that is using that latest version pre release 5."
Their choice among the options: **build KnownClusterBlast from 5.0rc1** with antiSMASH's own builder. The latest-release rule (decision 58 U4)
applies: 5.0rc1 is used and every version string says `5.0rc1 (pre-release)`.

## Why this card exists

After T491 the MIBiG reference proteins of `reference_homology` are 5.0rc1, but antiSMASH's KnownClusterBlast (and so FunSuite's own MIBiG search,
which reads the same `knownclusterblast/<version>/` directory, and the T479 label rule built on it) still read antiSMASH's bundled `kcb_4.0`:
the gliotoxin entry BGC0000361 is retired there and the Af293 gliotoxin BGC was "matched" to a two-gene reference. antiSMASH has shipped nothing
on MIBiG 5 (latest release 8.0.4; `releases/knownclusterblast/` has kcb_3.1 and kcb_4.0). antiSMASH and `mibig_blast.kcb_data_version` both
read only NUMERIC directory names under `knownclusterblast/` and take the newest, so a `5.0` directory moves the three consumers together.

## Outcome

### What was built

- `src/funsuite_bgc_np/kcb_mibig5.py` (new) and the setup tool `kcb_mibig5` (`SetupStep("kcb_mibig5", requires=("antismash",), helpers=("kcb", "antismash"))`; `mibig_blast` is ordered after it: `after`, not `requires`, so `--tools mibig_blast` alone does not build it and is reported not ready until it is):
  downloads, by size and sha256, antiSMASH's `knownclusterblast/generate_knownclusterblast.py` (`antismash/generate-databases`, commit `e1331dd`, the last
  commit of the repository, 9,208 bytes, AGPL-3.0-or-later; never vendored), the 5.0rc1 and 4.0 JSON (T491's pins) and MIBiG 4.0's GenBank archive (Zenodo record
  14835872, 83,652,126 bytes); prepares one directory per active entry (`<entry>.<version>/annotations.json` + `<entry>.gbk`, the layout antiSMASH's `kcb_4.0` ids
  imply: `BGC0000001.5`); runs the builder with the interpreter of the new helper env `funsuite-kcb`; checks the result against the committed content manifest;
  builds `proteins.dmnd` with the DIAMOND of `funsuite-antismash` (2.2.6, so antiSMASH finds it newer than `proteins.fasta` and compatible and never rebuilds it); and
  installs `<antiSMASH databases>/knownclusterblast/5.0/{clusters.txt, proteins.fasta, proteins.dmnd, funsuite_kcb_manifest.json}` through a scratch directory and an atomic
  rename. antiSMASH's own `4.0/` stays. `proteins.fasta` is the builder's `legacy_proteins.fasta` (the seven-field header antiSMASH 8.0.4 parses, `clusterblast/core.py`
  `parse_subject`; its released `kcb_4.0` is the same format); the builder's two-field `proteins.fasta` is recorded in the manifest only.
- Env: `workflow/envs/kcb.yaml` + `kcb.post-deploy.sh` (python 3.11.16, biopython 1.81, helperlibs 0.2.1, setuptools 71.0.4 and `python-mibig` at commit `df047fe`, installed from its
  sha256-pinned archive with `--no-deps --no-build-isolation`; setuptools below 72 because python-mibig's `setup.py` imports `setuptools.command.test`); a new `TOOL_ENVS` entry (`kcb`,
  `FUNSUITE_KCB_ENV`); no existing env file was edited (the comment-only rename hazard of CLAUDE.md). Created for real in a scratch prefix and checked (`pip check`, import of `MibigEntry`).
- `ncbi_nuccore.locus_genbank` (new; `locus_proteins` unchanged for `refhits`): the GenBank file of an entry whose locus 4.0 has no file for; `resources/kcb/mibig_5.0rc1_kcb.tsv`
  (the content manifest, 2,593 rows) and the maintainer script `resources/kcb/build_kcb_manifest.py` (`--check`).
- The version label: `kcb_mibig5.release_label` / `data_version_label` read `funsuite_kcb_manifest.json`; `mibig_blast.kcb_data_version` (so its run record and `data_version` on every hit),
  `consolidation/parsers/antismash.py` (`_kcb_release`: the consolidated hits and the split rule's donors) and `bgc_annotate/antismash_harvest.py` (the `MIBiG` database) use them.
  Verified on the real antiSMASH JSON: region 4 of Af293 chromosome 6 parses to `BGC0003307.1`, `data_version` `5.0rc1 (pre-release)` (antiSMASH itself records `5.0`).
- **The pre-flight requires 5.0** (no silent fallback to 4.0): `check_tool_health("antismash")` refuses when the newest KnownClusterBlast directory of the antiSMASH database root is not
  the verified `5.0` build (manifest, pins, content-manifest sha256 and the sha256 of the three files), and `check_tool_health("mibig_blast")` does the same when no directory was named
  (an explicit `--mibig-dir` / `FUNSUITE_MIBIG_DIR` is the user's own data and is used alone). Both name `funsuite setup --tools kcb_mibig5`. Decision of the card: a user who wants
  4.0 data names it explicitly; an install that never ran the step fails upfront instead of mining against 4.0.
- `TOOL_DEFAULTS["kcb_mibig5"]["max_entry_genes"]` = 250 (a `FIXED_SECTIONS` constant, no option).
- Stale statements fixed: `config/README.md` (reference_homology uses 5.0rc1), `bigscape.py` (BiG-SCAPE stays on 4.0 because no antiSMASH-processed 5.0 exists), `refhits_db.py`, `refhits.py`,
  `mibig_entry_similarity.py`, `models.py`, `docs/bgc_annotate.md`, `docs/data_dictionary.md`. BiG-SCAPE, ClusterCompare (`cc_mibig_4.0`) and CompaRiPPson (`mibig_4.0`) stay on 4.0, said in
  README, CLAUDE.md and `docs/bgc_mining.md` §5.2. Docs: `docs/bgc_mining.md` §5.2 (new, with the proof tables), README (setup bullet, env table, pre-flight table, variables),
  CLAUDE.md, NOTICE and `docs/third_party_licenses.md` (AGPL builder and library; MIBiG/NCBI data).

### The builder is proven on MIBiG 4.0's own inputs

The same pipeline (4.0 JSON + 4.0 GenBank, the 2,437 active entries) against antiSMASH's released `kcb_4.0` (2,432 clusters, 39,992 proteins, `proteins.fasta` sha256 `65b9a9bc...`):
2,431 entries in common, **2,427 `clusters.txt` lines byte-identical** and the other 4 (BGC0000154.4, BGC0001313.3, BGC0001314.3, BGC0002390.2) hold the same genes in another order
(alternative isoforms with equal coordinates); the FASTA records of the common entries are 39,987 against 39,987, every header and sequence equal, same 4 entries in another order.
One entry only in the release (BGC0002116.3, 5 proteins: absent from the published 4.0 JSON, active at version 3 in 5.0rc1) and six only in the rebuild (BGC0000064.4, BGC0000099.3,
BGC0001049.4, BGC0001252.4, BGC0001324.3, BGC0001527.3; 22 proteins): the data antiSMASH built from was a different MIBiG snapshot than the published files. The builder is deterministic
(two runs, byte-identical). BGC0002116.3, built by the NCBI route from 5.0rc1, equals antiSMASH's released lines for it **byte for byte** (clusters line and the 5 FASTA records).

### The NCBI route (data preparation, chosen with evidence)

The 4.0 GenBank files are antiSMASH-annotated regions; 5.0rc1 has none, so 176 entries (160 new, 15 with changed loci, BGC0002224 with no 4.0 file) get the NCBI record of their locus.
Against the 4.0 route on a seeded sample of 60 active entries with unchanged loci (30 whole-record, 30 with coordinates; seed 536): 54 identical entries, 767 of 779 proteins identical
(777 from NCBI); the six others differ by the first residue of a partial CDS, NCBI's product text edited since MIBiG's snapshot, one pseudo gene with no identifier and one partial CDS with
no `/translation`. Three isoform-rich entries tried (BGC0000154, BGC0001313, BGC0001314) are the least faithful (same tag set for one, 4 and 2 isoforms different for the others).
What the rules are, and why: `docs/bgc_mining.md` §5.2 (a CDS cut by the window's edge is left out; a partial or pseudo CDS keeps the record's `/translation`; an alternative-start
`M`; a repeated locus tag becomes `<tag>_rename<N>`). **antiSMASH 8.0.4's own loader stops with `assert unique_id not in proteins` on a repeated locus tag in a cluster** (found by the first real
antiSMASH run on the 5.0 data: BGC0003222, Fusarium isoforms), so `check_unique_locus_tags` refuses such a build.

### Numbers

- Build: 2,598 active entries; **2,593 built (2,422 from MIBiG 4.0's GenBank, 171 from NCBI), 2,593 clusters, 42,928 proteins**; 172 NCBI requests; 37 CDS cut by the window and 8 with an internal
  stop codon left out; DIAMOND 2.2.6. The real `bootstrap_kcb_mibig5` run into a scratch root: 16 to 33 s with the downloads and records cached; the committed content manifest accepted;
  `check_kcb_mibig5_health` ready. **BGC0003307 (gliotoxin) is in the build**: `BGC0003307.1`, 12 proteins (`AY838877.1:1-27768`); BGC0000361 (retired) is not.
- Left out (listed in the manifest's `entries_left_out`): BGC0003182, BGC0003196, BGC0003324, BGC0003386 (`genes.to_add`: MIBiG added genes the NCBI record does not annotate) and BGC0003249
  (`AP025668`, no coordinates, a 7,536-protein *Streptomyces* chromosome: as a "cluster" it took BGC_037 and BGC_040 of Af293 as top hit with similarity 0 % in the first consolidation, so entries
  above 250 proteins are left out; the next largest NCBI-route entry has 84, the largest of antiSMASH's 4.0 has 115). Card T537 covers them.
- **antiSMASH 8.0.4 itself on Af293 chromosome 6** (`NC_007199.1`, `--minimal --cb-knownclusters`, a scratch root with only 4.0 and one with 5.0): the gliotoxin region (region 4) ranks
  **BGC0003307.1 Gliotoxin 100 % (12 of 12 genes) first**; under 4.0 the first was sesterfisherol BGC0002162.3 (2 of 2). The other five regions' rankings are identical.
- **Af293 consolidation** (`funsuite consolidate --skip-bigscape --mibig-dir <4.0|5.0>` on APFS clones of `results/GCF_000002655.1`; antiSMASH's `knowncluster` removed from the clone's JSON so that
  FunSuite's search, whose scoring equals antiSMASH's, ranks all 123 candidates under each database; 64 BGCs): **59 of 64 keep the same top hit, similarity and label; five change**:
  BGC_044a gliotoxin asterrelenin 33 % (not eligible) to **Gliotoxin BGC0003307.1 100 %, 12 genes, eligible, `curated_match`**; BGC_044b sesterfisherol "100 %" of 2 genes to no hit; BGC_002b nidulanin A
  75 % to Fungisporin BGC0003248.1 76 % (one-to-one 71 %), eligible; BGC_002a none to Fungisporin (weak); BGC_047b none to fumionoceroid C BGC0003354.1 80 %, eligible. `label_eligible` true 14 to 16,
  `curated_match` 15 to 17, no hit 32 to 31. A control (the unmodified tree under 4.0) gives the same top hits on 57 of 59 common BGCs (the other two differ only through the split rule, which
  also reads antiSMASH's KnownClusterBlast pairings).

### Verify

```bash
python -m pytest tests/test_kcb_mibig5.py -q                      # 27 tests, no builder, no network
ruff check src workflow tests && uvx snakefmt==2.0.3 --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
# maintainer: what today's sources give against the committed manifest
FUNSUITE_KCB_ENV=<funsuite-kcb prefix> FUNSUITE_ANTISMASH_ENV=<funsuite-antismash prefix> python src/funsuite_bgc_np/resources/kcb/build_kcb_manifest.py --check --cache <scratch>/kcb_cache
# user
funsuite setup --tools kcb_mibig5 && funsuite setup --check-only --tools kcb_mibig5,antismash,mibig_blast
```

### Decisions made and open points

- The pre-flight requires 5.0 for the `antismash` and `mibig_blast` tools (above). A user with an old install must run `funsuite setup --tools kcb_mibig5` once (and re-run BGC Mining per sample to
  get 5.0rc1 hits and labels; a tree made before keeps its `4.0` hits and says so).
- T480's analogue now has two 5.0rc1 sources for fungal entries (KnownClusterBlast and `reference_homology`'s `mibig_entry_similarity`); the tie-break "KnownClusterBlast (final) before the pre-release"
  no longer distinguishes them. Not changed here: a decision for the user (keep both, or let KnownClusterBlast be the one source), noticed, not decided.
- The licence of the 5.0rc1 archive is still unstated (recorded as to be confirmed, decision 13).
- NCBI's E-utilities registration (`tool` / `email`) is as T491 left it: nothing registered.
- `CLAUDE.md` was edited with the other documentation (AGENTS.md's documentation rule); the card did not change any agent or permission setting.
