# T287 · LATER: structural neighbours with Foldseek (ProstT5) and ESMFold, and P450 structural recall

**Status:** done for splits (a) and (b) (branch `t287b-structure-search-annotator`, 2026-11-12, the user's gate G4 decisions; the commit is the branch tip). Split (a) (the Baktfold environment, setup tool and `funsuite baktfold`) is on branch `t287a-baktfold-env-setup-and-command`; the label tables (T786) on `t786-baktfold-label-tables`. Split (b), the opt-in BGC Annotate annotator `structure_search`, is built on all three paths (CLI `--structure-search`, Snakemake `bgc_annotate.structure_search`, the web job and the launcher's unticked box with its scope list) with the label rule ported exactly from the study, policy P2 rewritten, the bottom P18 rung `N6d_structure_label_name`, the calibration record and its test, and the documentation; verified by the unit tier, a replay of the study's kept hit tables (9,523 proteins), a real Baktfold run on a 23-gene Starship under a network-deny sandbox, the cache and re-read runs, and a reconcile replay on the kept tree. **Not verified:** the `dark` scope end to end on a real InterProScan run (the kept trees hold no InterProScan cache; the rule is checked against the kept domain rows and the study's dark pool), the real download path of `baktfold` / `baktfold_labels`, the web box in a browser. **Not built (new card T787):** ESMFold and the P450 TM-align recall. Earlier status: gate G4 decided by the user on 2026-11-12 (setting S1 with an identity guard, hits of any identity, all four databases, a superfamily claim plus family ids at E4 and never a role, weak models searched and flagged, the 100 aa floor kept). **Split (a) is done on branch `t287a-baktfold-env-setup-and-command` (2026-11-12): the helper environment `funsuite-baktfold` (`workflow/envs/baktfold.yaml` and its osx-arm64 pin), `funsuite setup --tools baktfold` with exactly the two pinned downloads (the database tarball streamed, never stored; ProstT5's weights) and `--baktfold-from-dir`, the pre-flight, the licence record and the standalone `funsuite baktfold` (CPU only, offline); verified live on 7 proteins against the study's own results (identical 3Di strings and hit lists), and the unit tier; the real download path is unverified live (a synthetic tarball in the unit tests); **Baktfold is explicit-only (the user, 2026-11-12): a plain `funsuite setup` and a plain `--check-only` leave it out and `funsuite setup --tools baktfold` installs it, until split (b) exists and the default is decided again**. Split (b), the BGC Annotate annotator, has NOT started; the label tables it needs are built by card T786 on branch `t786-baktfold-label-tables` (option B: InterPro 110.0's `protein2ipr.dat.gz`, explicit-only like Baktfold; the study's coverage and chosen setting re-measured with them: truth precision 0.990, decoys 10 of 2,000, 817 of the 828 dark labels kept).** See "G4" and "Outcome" below. Phases 1 to 4 of the read-only study were done on 2026-11-11 and 12, CPU only; the plan's Phases 5 and 6 have not started. Earlier status: todo (later: starts after T776, T778, T779 and T780 have merged, the user's decision of 2026-11-11; a read-only batch study before any build, weak-model genes searched and flagged; D4 decided: a structure hit gives a role only through the three mechanisms below, applied after the study's calibration)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), later · effort L · depends on: T265, T278 · spec: `docs/bgc_annotate.md` (written by T262) §8–9

**Order.** Later card; not on the default path. Opt-in (decision 15) unless the user decides otherwise.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Decided (the user, 2026-11-11)

The user handed over a plan written outside the repository ("A11": structure-based rescue of the unknown proteins of Starships, ProstT5 3Di
strings searched with Foldseek through Baktfold). Its Phase 0 (read-only) found that A11 is this card, and the user answered:

- **D1: yes.** A11 is T287. Its assessment phases (pilot, full search, calibration of thresholds against a truth set and reversed-sequence
  decoys) run first as a **read-only study over a kept batch of results**; split (a) and split (b) below are built only if that calibration passes
  (precision of at least 0.90 at superfamily level, decoy rate under 1 %) and the user approves the thresholds.
- **D2: yes.** The two cheaper fixes Phase 0 found are their own cards: T776 (transposable-element signatures the TE class misses) and T777
  (Starship-cargo families with no class). The user then asked for a naming plan, card T778 (no gene with a protein-signature match is named
  "hypothetical protein").
- **D3: search and flag.** Genes with weak gene models are searched like the others and keep a flag on every row and in every count.
- **D5: a feature for the future, not for now.** Nothing is installed or run for this card until the user opens it. When it opens, the plan's
  installation steps (`conda install`, `baktfold install`) are replaced by this repository's rule: a pinned `workflow/envs/<tool>.yaml`, a
  `TOOL_ENVS` entry, `funsuite setup --tools <tool>` fetching the database and the ProstT5 weights with pinned sizes and sha256, a
  `FUNSUITE_<TOOL>_DIR`, a pre-flight, and runs that make no request (the DeepLoc / ESM pattern).
- **When it starts** (the user, 2026-11-11: "starts after the current cards"): after T776, T778, T779 and T780 have merged, so the dark
  pool is measured again on the code that ships before the pilot runs. T778 and T780 give names only; T779 gives `regulation` to genes that
  carry an unintegrated CDD or PANTHER TF signature, some of which have no InterPro entry and so sit in the dark pool today; T776 moves genes
  that carry a named TE signature, which are not in the dark pool. The pool can shrink only by part of T779's genes (72 for the four
  signatures, about 24 more for the mined families), so by fewer than a hundred of its 12,801.

## Phase 0 (2026-11-11): what the data says

Measured on the kept EBC batch (`~/funsuite-batch/starbase-curated-ebc-v0.2/`, FunSuite-BGC-NP v0.2.0, all 368 curated Starships completed):

- 25,294 genes; 20,847 (82.4 %) have the role `unknown` (7,121, level E5) or `unknown_conserved` (13,726, mostly E3).
- The unknowns are not one pool. **Dark** (no informative InterPro entry; at most MobiDB-lite, COILS, a DUF or an unannotated eggNOG group):
  12,801. **Named family with no role-giving class** (kinases, NLR, ankyrin / TPR, F-box, phosphotransferases, spore killer, HrmA): 5,939
  (card T777). **TE signatures the TE class misses** (keyword upper bound): 1,300 (card T776). Named only by an eggNOG group: 807.
  Only the dark pool is this card's target.
- Dark pool: median 142 aa, 30.6 % under 100 aa (where Foldseek is least precise), 38.8 % of all unknowns carry a MobiDB-lite region (the
  disorder fraction comes from rows that exist: no new predictor). MMseqs2 `easy-cluster` at 0.9 identity and 0.8 coverage: 7,426 clusters
  (1,076 on three or more Starships, 74 on ten or more); 4,997 representatives of at least 100 aa; 1.30 M residues in all.
- **Gene models.** 40.8 % of dark genes have no intact protein alignment and at most one predictor agreeing (12.7 % of named-family genes);
  2,662 dark clusters (2,697 genes) lie on one Starship with only such models. This is reported first and flagged on every row (D3).
- A truth set for calibration is ample: 3,365 distinct proteins with a role, plus the 5,939 named-family genes (confident InterPro families,
  not structure targets themselves).
- The plan's own names do not exist here: no A01 / I01 / A03, no tiers T1–T5 (levels E1–E5), no `config/pipeline/step_map.yaml`, no
  `tests/pipeline/test_step_overlap.py`, no second reconciliation pass (one reconciliation reads every row; only ESMFold on candidates, item 0
  below, would need a second pass). The plan's TE protein library, RIP index and disorder predictor are dropped: the TE class (T776), Gene
  Prediction's support fields and InterProScan's MobiDB-lite rows already give them. Its parallel set of final classes is dropped: flags.
- Within the pipeline a sample is one Starship, so cross-Starship clustering saves compute only in the batch study; the annotator itself runs
  per sample and caches by sequence key.

## D4, may a structure hit ever give a role? (decided 2026-11-11)

Today it cannot: P2 caps a `structure_hit` row at E4 and lets it set a class only where no sequence class exists, and a role comes only from a
class at E3 or better (`role_giving_max_level`). Three ways a structure hit could give one, each with a precedent in the code:
(A) a **calibrated level**, the P19 / T688 pattern: a stratum (label level, bits, coverage, length, model support) whose measured precision has
a Wilson lower bound of at least 0.90 at the level of the class is recorded in a calibration file and counts at E3, everything else stays E4;
(B) **corroboration**, the P17 / T522 pattern: E3 only when an independent line agrees (HIT-EC's EC class within the class's EC prefix, or the
gene's place in a BGC core extent for a tailoring class); (C) a **signed list of fold-diagnostic classes**, the T605 syntenic-vote pattern: a
role vote of kind `structural`, at E3 at most and below every sequence vote, for classes whose fold predicts function (terpene cyclase folds,
P450, the lipocalin-like Diels–Alderase and the pericyclase folds of T283). The recommendation given to the user (2026-11-11): none in the first
build; after the study, (C) restricted to the strata (A) calibrates, if the study finds dark genes in BGC core extents with such labels.

**The user's answer (2026-11-11): "the 3 mechanisms are good."** So a structure hit gives a role only through (A), (B) or (C), never in any
other way, and none of them is built before the study: until its calibration has passed and the user has approved the thresholds (D1), a
`structure_hit` row stays at E4, gives a class and a name only, and P2 is unchanged. Which strata (A) admits, which independent lines (B) counts
and which classes (C) lists, and how the three combine, are put to the user with the calibration's numbers.

## Phase 1 (2026-11-11): environment and pilot

Read-only study; nothing was installed in the repository, `third_party/` or a named `funsuite-*` env, and the kept batch was only read. The user's instruction of 2026-11-11, "Apple GPU - no gpu available", holds:
**every ProstT5 run used `--cpu`** (log: `Beginning ProstT5 predictions on device(s): ['cpu']`, `Using device: cpu`, fp32), and every timing and projection below is CPU, 8 threads, on the Apple M5 (10 cores, 32 GB). Without `--cpu`, baktfold would pick the Apple GPU (`pholdlib` order: `--cpu`, CUDA, MPS, XPU, CPU);
its log still prints "Released cached MPS memory" after a `--cpu` run (a cleanup call, not a use). Foldseek's `--gpu` is CUDA-only. The study directory, outside the repository, is `~/funsuite-batch/a11-study/` (env, database, pilot inputs and outputs, scripts, logs, licence texts, `PHASE1_REPORT.md` with the commands).

**Environment (exact).** `conda create -p .../env -c conda-forge -c bioconda --override-channels baktfold=0.4.0 foldseek mmseqs2 pytorch`: baktfold 0.4.0 (database v0.2.0), pholdlib 0.1.2, foldseek 10.941cd33, mmseqs2 18.8cc5c, pytorch 2.14.1 (`cpu_generic`), transformers 5.22.2, python 3.13.18 (222 packages in `env_explicit.txt`).
Database: baktfold's own file (Zenodo record 23966802, `baktfold_db_v0.2.0.tar.gz`, 8,733,619,674 bytes, md5 `350c4d2158ecbb8f411c2ec9519491fa`, checked against the md5 pinned in baktfold) streamed through `tar` instead of `baktfold install`, whose HuggingFace route keeps the blob, a copy of the tarball and the extracted files at once
(read from `baktfold/databases/db.py`, not measured; about 3x). Then `baktfold install` fetched ProstT5 (`Rostlab/ProstT5_fp16`, `pytorch_model.bin`, 5,637,876,077 bytes, sha256 `b1a9ffcef73280cc57f090ad6446b4116b574b6c75d83ccc32778282f7f00855`). It also fetched a second, unneeded copy of the weights (transformers' auto-converted `model.safetensors`, 5.3 GB), deleted after a run without it gave identical 3Di.
Disk: database 11 GB (AFDBClusters 8.0, Swiss-Prot 1.7, PDB 0.55, CATH 0.26), ProstT5 5.6 GB, env about 2 GB; the Mac went from 50 GB to 32 GB free.

**Pilot (500 proteins).** 250 dark cluster representatives (25 under 100 aa, 85 of 100-199, 70 of 200-399, 40 of 400-699, 24 of 700-1000, 6 over 1000) and 250 annotated proteins with a Pfam hit integrated in an InterPro family or domain entry (a DUF is not one; at most 4 per primary entry), stratified by length; 12 proteins over 1000 aa, 181,124 residues in all.
Flagged, not dropped: weak gene model (D3) on 77 dark (31 %) and 27 annotated proteins; TE-like (the T776 lists on `main`: `te_domains.tsv` plus the `te_specific` and `domesticated` rows of `te_signatures_added.tsv`, over the kept InterProScan rows) on 0 dark and 28 annotated proteins (26 `te_derived`).

**Measured.**
* **3Di (ProstT5 + CNN), CPU:** 2.56 s per protein and 7.1 ms per residue (500 proteins in 1,279 s); linear in length (6.5-8.2 ms/residue from 101 aa up, 11.6 under 100 aa; 8.25 s per protein over 1000 aa). Proteins over 1000 aa (up to 1501 aa) are not truncated or failed; every 3Di has its protein's length; one protein with a non-standard residue went through.
  Peak 6.5 GB per process. Threads scale badly: 1 job x 8 threads 61.9 s, 1 x 4 threads 65.0 s, **2 jobs x 4 threads at once 1.28x the throughput** of one 8-thread job (30 proteins, 7,602 residues).
* **Search of 500 queries, 8 threads:** Swiss-Prot 44.1 s (peak 2.3 GB), AFDBClusters 164.5 s (6.5 GB, 70 % of the search), PDB 15.8 s (1.5 GB), CATH 9.2 s (1.3 GB); 0.46 s per query for all four (231 s wall, peak 6.95 GB). End to end `baktfold proteins`: 1,523 s, peak 7.84 GB.
* **Outputs.** Per protein, `baktfold.tsv`/`.json` hold the best hit of each database; `baktfold_{swissprot,afdbclusters,pdb,cath}_tophit.tsv` have `query target bitscore fident evalue qStart qEnd qLen qCov tStart tEnd tLen tCov`. **More than the top hit is available:** with `--keep-tmp-files`, `foldseek_results_{swissprot,afdb_clusters,pdb,cath}.tsv` keep every hit at E <= 1e-3 (up to 1000 per query and database; no header; `query target bits fident evalue qstart qend qlen tstart tend tlen`).
  There is no `prob` or TM-score for ProstT5 queries, and `--report-prob` fails in 0.4.0 (exit 1: `convertalis` finds no `_ca` file for the query database).
* **Determinism (CPU):** `proteins-compare` on the same 3Di reproduced every table; a new end-to-end run of 50 proteins gave identical 3Di strings, ProstT5 confidences and full hit lists (50/50 in every database). Row order varies with threads; sort by query.
* **Custom database works as documented:** 20 characterized Swiss-Prot Fungi proteins (read-only from `third_party/refhits`) -> `baktfold proteins-predict --cpu` -> `baktfold createdb` -> `baktfold proteins --custom-db --custom-annotations`: all 20 hit themselves at identity 1.0, the annotation replaces the product, all hits are in `foldseek_results_custom.tsv`.
* **Direct Foldseek (the plan's fallback), tried although not needed:** `foldseek search -e 1e-3 -s 9.5 --max-seqs 1000` + `convertalis` per database on Baktfold's own query database gave hit lists identical to Baktfold's (246, 320, 207 and 211 queries of 500) at the same times. `--max-seqs 25` loses the top hit of about half the queries: keep 1000 and cut the top 25 afterwards.
* **Hits, uncalibrated (any hit at E <= 1e-3 is a yardstick only, not a result).** Annotated proteins: 239/250 (96 %) have a hit in some database, so the plan's "under 50 %, suspect the wrappers" rule does not fire. Dark representatives: **84/250 (34 %)**: Swiss-Prot 37, AFDBClusters 83, PDB 26, CATH 25; 46 of the 84 have a hit only in AFDBClusters;
  59 get a non-"hypothetical protein" product, 25 of them at Baktfold's medium or high confidence (a heuristic, not calibrated). Weak-model dark proteins hit less (13/77 = 17 % against 71/173 = 41 %); under 100 aa 1/25; 200 aa or more 65/140.

**Projection of the full run (CPU).** The brief's 4,997 dark representatives of 100 aa or more hold **1.148 M** residues (1.297 M is all 7,426 representatives, 2,429 of them under 100 aa).

| set | proteins | residues | 3Di, one 8-thread job | 3Di, two 4-thread jobs | search | total (one job / two jobs) |
|---|---|---|---|---|---|---|
| A: dark reps of 100 aa or more | 4,997 | 1.148 M | 2.4 h | 1.8 h | 0.4-0.6 h | 2.8-3.0 h / 2.3-2.5 h |
| B: truth set, all 7,601 annotated and named-family proteins | 7,601 | 3.842 M | 7.4 h | 5.8 h | 1.0-1.4 h | 8.4-8.8 h / 6.8-7.2 h |
| B': truth set, 2,500 of them of 1,000 aa or less | 2,500 | 0.980 M | 1.9 h | 1.5 h | 0.3-0.4 h | 2.2-2.3 h / 1.8 h |
| C: decoys, 2,000 reversed dark reps | 2,000 | 0.461 M | 0.9 h | 0.7 h | 0.2-0.3 h | 1.1-1.2 h / 0.9-1.0 h |
| A + B + C | 14,598 | 5.451 M | 10.7 h | 8.4 h | 1.9-2.0 h | **12.6-12.7 h** / 10.3 h |
| A + B' + C | 9,497 | 2.589 M | 5.2 h | 4.1 h | 0.9-1.2 h | 6.1-6.4 h / 5.0-5.3 h |

Only A + B + C with one job is over the plan's 12 hours. Batching, in the plan's order: representatives only (already); two concurrent 4-thread jobs (10.3 h); chunks of about 1,000 proteins (about 40 min of 3Di each) in nightly batches, one search of the joined 3Di (1-2 h, 7 GB). Joining chunk outputs for `proteins-compare` was not tested. Memory: 2 jobs about 13 GB, search 6.5 GB; the 24 GB limit is never near (4 jobs would be).

**Licences (their own words; texts and URLs in `PHASE1_REPORT.md`).** Baktfold MIT ("MIT License ... Copyright (c) 2025 George Bouras"); pholdlib MIT (conda metadata); Foldseek GPL-3.0 ("GNU GENERAL PUBLIC LICENSE Version 3"; an external binary); **MMseqs2 18.8cc5c MIT** ("The MIT License (MIT)", not GPL as the plan says; `docs/third_party_licenses.md` already says MIT); ProstT5 code MIT ("ProstT5 is released under the under terms of the MIT license."); **ProstT5 weights: the Hugging Face card is only the front matter `license: mit`, with no separate weights terms stated anywhere**;
the database tarball "Creative Commons Attribution 4.0 International" (Zenodo, says nothing of its parts); its parts: AlphaFold DB "Data is available for academic and commercial use, under a CC-BY-4.0 licence" (Swiss-Prot models and AFDBClusters), PDB "CC0 1.0 Universal", CATH "Creative Commons Attribution 4.0 International License", Swiss-Prot names CC BY 4.0. The origin of the other tables of `baktfold.db` was not checked.

**What failed or is open.** `--report-prob` (above). Not tested: MPS (by instruction), joining chunk outputs, 4 parallel jobs, `--ultra-sensitive`. The pilot's `PHASE1_REPORT.md` and scripts are outside the repository.

**For the user at G1.**
1. **Databases for the full run.** All four cost 0.46 s per query. AFDBClusters is 70 % of that, 8 GB of disk and the 6.5 GB peak, and gives 46 of the 84 dark proteins' hits (many of its descriptions are "hypothetical protein"). Recommendation: keep all four for the study, decide after Phase 3 whether AFDBClusters labels are informative.
2. **Truth set.** All 7,601 proteins (A + B + C 10.3 h with two jobs) or a sample of 2,500 (5.0-5.3 h). Recommendation: the sample, stratified by length and family; the full set only if the sample's confidence intervals are too wide at superfamily level.
3. **Batching.** Two 4-thread jobs, chunks of about 1,000 proteins, nightly batches. Recommendation: yes.
4. **The ProstT5 weights' licence.** MIT is stated for the code and by the model card, with no separate weights terms. Accept it for the study; a build records it with the others (decision 13's review), and the Baktfold bundle needs the CC BY 4.0 attribution in `NOTICE`.
5. **No homology probability.** ProstT5 queries give E-value and bit score only; Phase 4 calibrates on those.
6. **A build's setup tool** must not use `baktfold install` as is (3x peak on disk, a duplicate 5.3 GB copy of the weights): D5's pinned tarball (8.7 GB) and the weights file (5.6 GB) with sizes and sha256.

## Phases 2 to 4 (2026-11-11 and 12): census, full search and calibration

Read-only study, CPU only ("Apple GPU - no gpu available"); the kept batch and `third_party/` were only read, nothing was installed in a named env or in the repository. Everything (scripts, tables, logs, the full report `PHASE2_4_REPORT.md` with the commands) is in `~/funsuite-batch/a11-study/` (`phase2/`, `phase3/`, `phase4/`, `scripts/`, `logs/`). The plan's decision rules are applied as written; the thresholds are proposals, not decisions.

**Choices taken on the user's "resume" of 2026-11-11** (G1 items 1 to 3, the recommendations): all four Baktfold databases (Swiss-Prot, AFDBClusters, PDB, CATH); a truth sample instead of all 7,601 annotated proteins; two concurrent jobs of 4 threads, chunks of about 1,000 proteins. **The user's answers to G1 items 4 to 6 (2026-11-11), in the user's words: "4 - A / 5 - B. If B result is 'no', then A. / 6 - A".** 4 = A: MIT is accepted for the ProstT5 weights as stated (code repository and Hugging Face front matter); a build records it in `docs/third_party_licenses.md` and adds the CC BY 4.0 credit for the Baktfold database bundle to `NOTICE`; the origin of the other tables of `baktfold.db` (PDB chain names through SIFTS, for example) is still to be checked by that build. 6 = A: a build's setup step downloads exactly two pinned files, with sizes and sha256 (the Zenodo record 23966802 tarball, 8,733,619,674 bytes, streamed through `tar`; `pytorch_model.bin`, 5,637,876,077 bytes, sha256 `b1a9ffce...`), into one asset root with a manifest, a pre-flight and offline runs, never `baktfold install`. 5 = B, then A if B's answer is no: B was tested and **the answer is no** (below), so Phase 4 calibrated on E-value, bit score, coverage, identity and consensus.

**Phase 2, census of the 7,426 dark clusters (12,801 genes).** The plan's gene-model rule **fires and is reported first**: a weak model (no intact protein alignment, at most one predictor agreeing) is on 40.8 % of the dark genes, 31.9 % of all 20,847 unknown genes (30.1 % of the 8,889 dark genes of 100 aa or more, 12.7 % of the named-family genes). The flag is on every row and every count of the study. Triage of the representatives: `te_derived` 0 (the T776 lists reach 369 of the 20,847 unknown genes, none in the dark pool), `too_short` (under 100 aa) 2,429 (32.7 %), `weak_model` 1,743 (23.5 %), `supported` 3,254 (43.8 %); **searchable (100 aa or more): 4,997 representatives (67.3 %), 8,897 genes (69.5 % of the dark genes, 42.7 % of all unknown genes), 1.148 M residues.** 71.7 % of the clusters are on one Starship and 94.7 % on one species; 778 searchable clusters are on 3 or more Starships (54 on 10 or more); 2,662 clusters (2,697 genes) are on one Starship with every model weak. The TE rule (over 20 %) does not fire (0 by signature; after the search 13.1 % of the labelled dark representatives and 2.2 % of all 4,997 are TE-like by the hit's name or fold; 20 inspected by hand: 13 clearly retroelement or transposon proteins, 4 plausible, 3 ambiguous): about 100 dark representatives are TE proteins the T776 lists miss.

**Phase 3, the full search.** Sets: A the 4,997 dark representatives; B' **2,486** annotated truth proteins of 1,000 aa or less (one per 0.9/0.8 cluster, a confident InterPro family, at most 35 per primary family: the 3,117 annotated clusters belong to 524 families and a cap of 5 gives only 1,287, so 2,500 was out of reach); C 2,000 reversed dark representatives (decoys); D 40 Starship captains (positive fixture). 9,523 proteins, 2.61 M residues; 364 pilot proteins kept their pilot 3Di (10 of 10 identical to a fresh run). **All 11 ProstT5 runs on the CPU** (logs: `Beginning ProstT5 predictions on device(s): ['cpu']`, `Using device: cpu`, 11 of 11; the "Released cached MPS memory" line is a cleanup call): 2 jobs x 4 threads, 4.2 h, 6.0 ms per residue for the pair (1.18 times one 8-thread job), 5.8-6.6 GB per job. **Joining chunk outputs works**: two chunks searched alone and joined gave identical hit lists in all four databases; the whole set was ONE `proteins-compare` of the joined 3Di: **36 min, 8 threads, peak 7.4 GB** (Swiss-Prot 416 s, AFDBClusters 1,490 s, PDB 155 s, CATH 94 s), 2.47 M hits kept. The plan's rule (under 50 % of annotated proteins with a hit) **does not fire: 92.0 % have a hit**; dark representatives 25.6 % (Swiss-Prot 8.5 %, AFDBClusters 25.3 %, PDB 5.7 %, CATH 6.9 %), decoys 1.2 %, captains 95 %. Weak-model dark representatives: 11.5 % have a hit against 33.1 % for supported ones. Dark proteins' top hits have a median 279-478 bits (annotated 578-1,161), identity 0.12-0.33 and ProstT5 confidence 45.8 (annotated 60.7). Top hit label status for dark proteins: AFDBClusters names are 56.6 % low-information ("hypothetical") and only 23.7 % of its top hits have a family or superfamily id (through UniProt cross-references of the representative); Swiss-Prot 92.5 % informative names, PDB 99.3 %, CATH 87.2 %.

**G1 item 5 (B): Foldseek's `prob` on ProstT5 queries is not available.** Tested on 20 predicted proteins, direct Foldseek 10.941cd33, CPU, 1 thread under `nice` (the two 3Di jobs held the 8-thread budget), CATH as target: `convertalis --format-output query,target,bits,evalue,prob` stops with "No datafile could be found for .../baktfold_ca!" (the same for `lddt` and `alntmscore`, and after `search -a`); `--alignment-type 1` fails the same way; `--alignment-type 3` (LoLalign) does not exist in this build. Foldseek's README documents `prob` as an "estimated probability ... to be homologous" without a formula and says ProstT5 databases do not enable features that need C-alpha coordinates. Record: `phase3/test20/probtest/OUTCOME.txt`.

**Phase 4, calibration** (28,800 settings; target labels from UniProt cross-references of Swiss-Prot, of the AFDBClusters representatives and of the PDB chains' entries, SIFTS Pfam and CATH of the chains, CATH superfamily codes from `baktfold.db`; Pfam 38.2 clans and InterPro 110.0 entry types from the InterProScan install; downloads recorded with URL, date, size and sha256 in `phase4/downloads.tsv`; UniProt's ID mapping answered 503, the accessions endpoint was used). A label is a set of family units (Pfam family, InterPro family/domain/repeat) or superfamily units (Pfam clan, CATH, SCOP superfamily, InterPro homologous superfamily); AFDBClusters supports ids only through that cross-reference table (64 % of its targets seen have one), PDB 89 %, Swiss-Prot 99.9 %, CATH 100 % at superfamily level only. Remote-homology filter: hits of 30 % identity or more are ignored (and measured apart). Precision is on the 2,486 truth proteins (units of their own InterProScan rows; a transferred type the truth lacks is "not assessable", not wrong), recall over all of them, decoy rate over the 2,000 reversed sequences, each with a Wilson 95 % interval and n; a cell under 30 items says "not assessed at this depth". The Foldseek bit scores of this search start near 190, so the plan's 150 bits removes nothing; the sweep goes to 1,000 bits.
* **Rule 1 is met** (loosest setting with superfamily precision of at least 0.90 and decoy rate under 1 %): **S1**, all four databases, E <= 1e-3, >= 150 bits, coverage >= 0.3, best informative hit, identity < 0.30: precision 0.989 [0.984-0.993] (n = 2,219), recall 0.883, decoys 19 of 2,000 = 0.95 % (the edge of the criterion), 838 dark representatives labelled (1,600 genes). Rules 2 and 3 (strong hits only; precision under 0.80 = escalate) do not apply. Selecting on one family-grouped half and testing on the other loses under 0.01 of precision.
* **Candidates** (all remote identity, E <= 1e-3; precision, decoys, dark representatives / genes labelled): S1 above; **S3: >= 300 bits, coverage >= 0.5: 0.992 [0.987-0.995] (n = 2,041), recall 0.815, decoys 3 (0.15 %), 525 (10.5 %) / 980 genes**; S4: >= 350 bits, coverage >= 0.7: 0.992, recall 0.781, decoys 0, 389 / 730; consensus 6 of the top 10 at >= 150 bits: 0.977, decoys 2, 454 / 852; S3 without AFDBClusters: 0.987, recall 0.693, 184 / 382; S3 with hits of any identity: 0.992, 588 / 1,069; S3 at family level: 0.978, 499 / 931. The decoy-based bound on the false share of A's labels (every dark protein taken as a non-homolog) is 5.7 % at S1, 1.4 % at S3, 0 at S4. Weak-model truth proteins: precision 0.977 (n = 173) at S3 against 0.994; weak-model dark genes are labelled at 5.3 % against 13.5 % for supported ones (S3). Strata of S3: precision 0.986-0.998 in every bit bin (250-349 bits: 0.986, n = 72), 0.983 for ProstT5 confidence 40-49, 1.000 at 100-199 aa; below 100 aa one truth protein is labelled in 77 (floor of 100 aa confirmed). Captain fixture: 35 of 40 labelled at S3, 33 of 40 (S1) with the tyrosine-recombinase clan CL0382 that holds the captain family itself. Full table: `phase4/candidates.md`; strata `phase4/S3_strata.txt`, `phase4/S1_strata.txt`.
* **Limits.** No dark-protein truth exists; the truth set is easier than the dark pool and thin where the dark labels sit (96 % of the truth labels are at 350 bits or more, 57 % of the dark labels are below 500); the decoys, the low-confidence and weak-model strata are the nearest checks. Yield is 7.8-16.8 % of the dark representatives (5.7-12.5 % of all dark genes), almost all on proteins of 200 aa or more (2.9 % of the 100-199 aa ones at S3); the most frequent labels are broad folds (protein-kinase-like, RNase H-like, F-box-like). "Any unit of the best hit matches" is lenient for multi-domain targets; the single-unit best-hit rule failed (precision 0.93 at best). Labels are ids, not names.

**For the user at G4** (recommendations in brackets): (1) which setting (S3: >= 300 bits, coverage >= 0.5, E <= 1e-3; S1 is the rule literally, S4 the conservative one); (2) all four databases (yes: AFDBClusters gives 481 of S3's 525 dark labels at the price of 8 GB, 69 % of the search time and a cross-reference table a build must make); (3) hits of any identity at the same thresholds (yes); (4) the superfamily claim and the family ids both at E4, never a role (D4 stands); (5) weak-model genes stay searched and flagged (D3); (6) keep the 100 aa floor; (7) whether to build splits (a) and (b) on these numbers, and whether to open a card for the TE proteins the structure screen found (about 100 dark representatives).

**Not done or open.** The full 7,601-protein truth set; 4 parallel ProstT5 jobs; `--ultra-sensitive`; MPS (by instruction); a newer Foldseek; ESMFold or 3D confirmation (Phase 6). The scripts and reports are outside the repository.

## G4 (decided by the user, 2026-11-12)

The user's answers, in the user's words: "T287 S1B / 2 Keep all / 3 any / 4 A / 5 keep searching / 6 keep the floor / 7a A / 7b,c follow
recommendations".

1. **Setting: S1 with a guard (1B).** All four databases, E <= 1e-3, bit score >= 150, coverage >= 0.3 (query coverage; target coverage
   for CATH), the units of the best informative hit; **a hit whose identity is below 0.15 needs 250 bits or more.** Why the guard: in S1's
   own records 16 of its 19 decoy labels had identity below 0.15, and 10 of them sat in the cell "identity below 0.15 and under 250 bits",
   which held 84 dark representatives (200 genes) and 5 truth proteins (not assessed at this depth). The cut was chosen after looking at
   this data, so T441's held-out benchmark checks it again.
2. **Databases: all four** (Swiss-Prot, AFDBClusters, PDB, CATH). At S1 the three without AFDBClusters label 486 dark representatives;
   AFDBClusters adds 352.
3. **Identity: any.** The plan's window (identity below 0.30) was a calibration device; the close hits had no decoy.

**The chosen setting, measured as one** (`~/funsuite-batch/a11-study/phase4/G4_strata.txt`, made by `scripts/p4_g4_runs.sh`; the guard
filters a hit before the best informative hit is picked, as a build would, and a rerun of plain S1 with the edited engine equals
`S1_strata.txt` byte for byte):

| | Chosen setting (S1, guard, any identity) | S1 as listed at G4 |
|---|---|---|
| Truth precision, superfamily level | 0.991 [0.986-0.994] (n = 2,265) | 0.989 [0.984-0.993] (n = 2,219) |
| Truth recall | 0.903 | 0.883 |
| Decoys labelled | 11 of 2,000 = 0.55 % [0.31-0.98 %] | 19 = 0.95 % |
| Decoy-based bound on the false share of the dark labels | 3.3 % (5.9 % at the upper Wilson limit) | 5.7 % |
| Dark representatives labelled | 828 of 4,997 (16.6 %) | 838 |
| Dark genes labelled | 1,526 of 8,897 searchable (17.2 %; 11.9 % of all 12,801 dark genes) | 1,600 |
| Of which weak models | 239 (15.7 %); weak-model genes labelled 8.9 %, supported 20.7 % | 242 |
| Labelled representatives on 3 or more Starships | 130 | 138 |
| Captains labelled (fixture of 40) | 37 | 37 |

The winning hit of the 828 labels: identity 0.30 or more 256, 0.15-0.29 381, below 0.15 191 (the truth set has 28 labels below 0.15: not
assessed at this depth); AFDBClusters 743, Swiss-Prot 47, CATH 21, PDB 17. Truth precision is 0.975 [0.947-0.989] (n = 242) for weak models
and 0.990 [0.966-0.997] (n = 208) for ProstT5 confidence 40-49. A correction to the morning's reply: the guard was first measured by dropping
the labels whose winning hit failed it (754 representatives, 9 decoys at the plan's identity window); filtering the hit lets the next hit win,
which gives 779 and 11 (`S1B_remote_strata.txt`).

4. **A: what a label claims.** The superfamily (Pfam clan, CATH, SCOP superfamily, InterPro homologous superfamily; precision 0.991) and
   the family ids (Pfam, InterPro family, domain or repeat) where the hit has them (the family-level twin of the chosen setting: precision
   0.978 [0.972-0.984], n = 2,270, 784 dark representatives, 10 decoys; `G4_family_strata.txt`), both at E4: a class and a name only, never
   a role. D4 stands; which of its mechanisms (A), (B) and (C) to build stays a later decision.
5. **Weak models: searched and flagged** (D3). The flag is T783's pipeline flag (the user chose T783's option A the same day), so the study's
   working definition and the pipeline's are one.
6. **The 100 aa floor is kept.** A number measured after the answer: at the chosen setting (any identity) the 77 truth proteins under 100 aa
   give 49 labels at precision 1.000 [0.927-1.000] (n = 49). The 2,429 dark representatives under 100 aa were never searched, so their yield
   is unknown; lowering the floor would need them searched first.
7. **7a: build, split (a) first, then split (b).** Not started. Split (a) carries G1 4 = A (MIT for the ProstT5 weights, the CC BY 4.0 credit
   of the Baktfold bundle in `NOTICE`), G1 6 = A (the two pinned files) and the AFDBClusters cross-reference table, made at setup (the study
   used UniProt's reviewed cross-references and its accessions endpoint; 30.5 % of the AFDBClusters targets seen had no UniProt row). ProstT5
   runs on the CPU (this Mac's GPU is not used: "Apple GPU - no gpu available"), about 7 ms per residue on 8 threads (Phase 1). Split (b)
   carries the setting above as constants with this calibration kept as a record a unit test holds equal to them (the T538 pattern), the
   weak-model flag, and the rule that turns a label's ids into a product name, to be decided in (b).
   **7b:** card T785 is opened for the dark proteins whose label is a transposon fold (114 of the chosen setting's 828 labels, 13.8 %).
   **7c:** the two study branches are pushed and go to `main` in one pull request.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Structure search places DUFs, Diels–Alderases and divergent proteins that sequence methods miss; fold similarity is family evidence only. GPU-bound; this Mac has none (HPC only).

## Task card

**T287 · Add ProstT5/Foldseek search for all proteins and ESMFold for reconciliation candidates** — L · spec `docs/bgc_annotate.md` (written by T262) §8–9 —

Files: `workflow/envs/baktfold.yaml` (+ `baktfold.osx-arm64.pin.txt`), `src/funsuite_bgc_np/baktfold.py` and `resources/baktfold/baktfold_files.tsv` (split (a): setup, pre-flight, the run), `src/funsuite_bgc_np/bgc_annotate/structure_search.py` (split (b)), setup (the Baktfold database and the ProstT5 weights), adapters + factory (`BaktfoldAdapter`), `tests/test_baktfold.py` (split (a)), `tests/test_annotation_structure_search.py` (split (b)).

**Split.** (a) env, `funsuite setup` assets with pinned sha256, licence record and a standalone `funsuite <tool>` command (the T232 pattern); (b) the Step 2 annotator, adapter, factory entry and web runner (the T243 pattern).

Do:
0. ProstT5 databases hold 3Di only: E-value, probability and bits, no TM-scores. ESMFold only on the candidate list reconciliation writes; P450 recall by TM-align to 3EL3, 7WEX, 7TLO (TM ≥ 0.6) only on those candidates.
1. Level E4; a second reconciliation pass reads them.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
```

Done when: structure rows are E4, ESMFold runs only on candidates, and runtime per sample on HPC is recorded.

Commit: `feat(annotation): add structural neighbours with Foldseek and ESMFold`

## Outcome

### Split (a), 2026-11-12: the environment, the setup assets, the pre-flight and `funsuite baktfold` (branch `t287a-baktfold-env-setup-and-command`)

**What was built** (names follow the wrapped program, as `paras`, `hitec` and `contp` do): the env spec `workflow/envs/baktfold.yaml` (named env `funsuite-baktfold`, `FUNSUITE_BAKTFOLD_ENV`; baktfold 0.4.0, pholdlib
0.1.2, foldseek 10.941cd33, pytorch 2.14.1 `cpu*`, transformers 5.22.2 on python 3.13.18; no pip section, so `baktfold.osx-arm64.pin.txt` locks it: the explicit list of a scratch environment built
from the spec, which `conda create --offline --file` rebuilt); the asset root `FUNSUITE_BAKTFOLD_DIR` (default `third_party/baktfold`), which is the `-d` directory Baktfold reads; the setup tool `baktfold`
(`baktfold.py`: `bootstrap_baktfold`, `funsuite bootstrap-baktfold`, `funsuite setup --tools baktfold`, `--baktfold-from-dir`); the pre-flight `check_baktfold_health` (sizes at every run, sha256 in setup and
`--check-only`); the command `funsuite baktfold` (sample or `--fasta`; `--output`, `--cpus`, `--timeout-min`, `--log-dir`), `TOOL_DEFAULTS["baktfold"]` (a `FIXED_SECTIONS` constant), `timeouts.baktfold`,
`BaktfoldAdapter` and its factory entry, the toolchain record, and the documentation (`docs/setup_assets.md`, `tools.md`, `cli.md`, `installation.md`, `tool_notes.md`, `third_party_licenses.md`, `NOTICE`,
`features_and_rules.md` rule X-15, `CLAUDE.md`, `config/README.md`, `CHANGELOG.md`).

**G1 6 = A, kept to the letter.** Setup downloads exactly two pinned files and never runs `baktfold install`: (1) the Zenodo record 23966802 tarball (8,733,619,674 bytes), **streamed through `tarfile` and never
stored**: only the regular files `baktfold_db/<name>` whose name is one of the 52 pinned ones are written, to `.incoming/`, each checked for size and sha256 as it is written; after the stream's end the whole
tarball's size and md5 (`350c4d2158ecbb8f411c2ec9519491fa`, the record's own and Baktfold's) and the presence of all 52 are checked, and only then do the files replace anything; a broken stream, a wrong md5, a wrong
member or a missing one installs nothing; (2) `pytorch_model.bin` (5,637,876,077 bytes, sha256 `b1a9ffce...`, resumable with a `Range` request) and the five small files of `Rostlab/ProstT5_fp16` at commit
`07a6547d51de603f1be84fd9f2db4680ee535a86` (the repository's head since 2023-08-07; the Hugging Face API's `lfs.sha256` for the two LFS files is the pinned one), written in the Hugging Face cache layout Baktfold's
own md5 check reads (`models--Rostlab--ProstT5_fp16/blobs/<six names>`, `refs/main`, `snapshots/<commit>/<name>` as relative links). The pins are the study's copy hashed read-only: 52 database files
(11,472,102,273 bytes) + 6 ProstT5 blobs + `refs/main`, in `resources/baktfold/baktfold_files.tsv`; the 52 are exactly Baktfold's `BAKTFOLD_DB_NAMES` (49) plus the three `.version` files the tarball holds
(`.tarball.md5`, `CACHEDIR.TAG`, `blobs/`, `.locks/` and `refs/refs/pr/1` of the study's directory were made by `baktfold install` or Hugging Face, are not in the tarball and are not pinned). The second 5.3 GB
`model.safetensors` that transformers 5.22 fetched online is never pinned or fetched. The Zenodo API confirmed the record (one file, the size and the md5, `cc-by-4.0`).

**Live check** (the only run: the study's own files through a scratch asset root of symlinks, no copy, nothing written into the study folder, the environment or the root, checked by `find -newer`; the env built from
the spec in a scratch prefix, never a `funsuite-*` name; CPU, 3 threads; under `sandbox-exec` with outbound network denied): `check_baktfold_health(deep=True)` ready (17 GB hashed in 7.6 s cached; every pin matches the
study's files); `funsuite baktfold --fasta` on 7 proteins (4 dark representatives, 2 annotated, 1 Starship captain of 601 aa; 1,636 residues): **3Di strings identical for 7 of 7, ProstT5 mean confidences identical, every hit of
all four databases identical to the study's** (610, 1,288, 463 and 439 hits); a second run wrote byte-identical tables, and `funsuite baktfold --fasta ... --cpus 3` through the real parser, pre-flight and reporter gave the same results in 77.5 s (exit 0, network denied). Log: `Beginning ProstT5 predictions on device(s): ['cpu']`, `Using models in full-precision`.
Times on 3 threads (Apple M5, 32 GB; nothing else heavy running): `proteins-predict` 26.6 s and `proteins-compare` 63.8 s for the 7 proteins (a second run 38.9 s and 60.6 s while the unit tests ran); **for ONE protein of 162 aa `proteins-predict` 10.9 s
(the model load is about 7 s) and `proteins-compare` 50.1 s, so the databases' load is a fixed cost of about 50 s per `proteins-compare` whatever the number of queries** (the card's unknown): batch the queries into one
call (the study's 9,523-protein joined search took 36 min). Peak resident memory of the process tree 7.7 GB (`/usr/bin/time -l`, all three runs).

**Not verified live:** the download path itself (the 8.7 GB stream from Zenodo and the 5.6 GB download from Hugging Face): it is tested on a synthetic tarball and a stand-in server in the unit tier (broken stream, wrong
md5, wrong member, missing member, extra, repeated and path-escaping members, resume, the free-space check), because the card forbids downloading again; the first real `funsuite setup --tools baktfold` is the user's
(`--baktfold-from-dir` registers an existing copy and was unit-tested on a copy laid out as `baktfold install` leaves it, not run on the 16 GB). The osx-64 and linux builds of the environment were not solved (no
pin for them). The real tarball's member list was not read: a member outside the 52 pinned names is ignored and counted in the manifest (`stream.ignored_members`), a missing pinned member fails; the study's extraction
(`tar --strip-components=1` into an empty directory) left exactly the 52 files.

**Explicit-only (the user, 2026-11-12, "follow recommendations").** `SetupStep.explicit_only` is a small general mechanism: `setup_plan(None)` leaves such a tool out (its environment too), so a plain `funsuite setup` and a plain `--check-only` neither install nor audit it and print `Left out unless named, skipped: baktfold (...)`; `--tools baktfold` plans it; no `required_tools_for_*` path lists it (a test checks the five steps, Gene Prediction and the consolidation).

**What stays for split (b)** (not started): the annotator `structure_search`, the setting of G4 as constants with the calibration kept as a record a test holds equal to them, the weak-model flag (T783), the rule that turns a
label's ids into a product name. The label tables of **T786** (built: InterPro 110.0 and Pfam 38.2, `baktfold_labels.label_targets`) are done. Two things split (a) measured that (b) must know: the databases'
load is a fixed ~50 s per `proteins-compare`, and Baktfold's own `--report-prob` fails on ProstT5 queries (no `prob`).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.

### Split (b), 2026-11-12: the annotator `structure_search` (branch `t287b-structure-search-annotator`, stacked on T786's `t786-baktfold-label-tables` bc025d4f, which carries split (a))

**Decisions kept to the letter** (the user, G4 "S1B" and the 2026-11-12 answers): all four databases; E <= 1e-3, bits >= 150, coverage >= 0.3 (query; target for CATH), any identity, a hit under identity 0.15 needs 250 bits and the guard filters BEFORE the best hit is picked; the label is the informative units of the best informative hit; proteins under 100 residues never searched; CPU only; opt-in on the three paths with the launcher's box unticked; Baktfold and `baktfold_labels` stay explicit-only in `funsuite setup` and a run that asks for the annotator pre-flights both; the scope `all` or `dark`; weak gene models searched and flagged; a label claims superfamily and family units at E4, a class and a name only, never a role.

**What was built.** `bgc_annotate/structure_label.py` (the pure rule, a port of the study's `p4_engine.py` / `p4_hits.py`), `bgc_annotate/structure_search.py` (the annotator: one chunk of up to 1,000 proteins through split (a)'s `run_baktfold`, the hit tables kept in `raw/structure_search/<chunk>/`, `reading_parameters` + `reread` so a new setting, label-table release or Gene Prediction flag re-reads with no tool run, the scope in no cache key through `protein_digests`, one `structure_hit` row per winning hit at E4, `upstream:baktfold@0.4.0`), vocabulary 1.25.0, `TOOL_DEFAULTS["structure_search"]` (`FIXED_SECTIONS`), policy P2 rewritten and the bottom P18 rung `N6d_structure_label_name` (naming rule version 7, policies 1.48.0), the reconciliation matcher (a class only through the class map's Pfam / InterPro identifiers on the FAMILY units and only without a sequence class), `AnnotatorContext.gene_prediction_flags`, the CLI flags `--structure-search` and `--structure-search-scope`, the Snakemake keys `bgc_annotate.structure_search.{enabled,scope}` (parse-time checks), the web job fields `structure_search` and `structure_search_scope`, `GET /api/tools/availability` `structure_search`, the launcher box and its two-choice scope list, the web readers (`annotationRecord.ts`: the annotator and the rung label), `resources/structure_search/label_calibration.json` and its test, and the documentation (`docs/bgc_annotate.md` §34 and §29 item 18, `data_dictionary.md` §1.C and §8.J9, `features_and_rules.md` BA-43 to BA-45, `cli.md`, `tools.md`, `tool_notes.md`, `web_app.md`, `config/README.md`, `config/config.yaml`, `CHANGELOG.md`, `CLAUDE.md`).

**Acceptance** (numbers in `docs/bgc_annotate.md` §34 and `label_calibration.json`). (1) The package's rule applied to the study's kept hit tables (9,523 proteins) reproduces the study's labelled-ness of every protein: 17 (superfamily) and 14 (family) proteins pick another hit, every one an exact bit-score tie the study broke by file order; precision at superfamily level 2,244 of 2,266 (0.990), 10 of 2,000 decoys, 817 of 4,997 dark representatives, 37 of 40 captains, with the label tables T786 builds. (2) A real run (Baktfold 0.4.0, 3 CPUs, `sandbox-exec` denying the network) on a copy of the kept tree of SSB000530.1 (23 genes, 15 of 100 residues or more): 88 to 94 s, 7.67 GB at the peak, 6 proteins labelled; the same output served from the cache in 1.3 s with identical rows; a run under another bit-score floor re-read the kept tables in 2.0 s with Baktfold not run (4 labelled at 500 bits, back to 6 at the default, rows byte-identical to a fresh run's). (3) The reconcile replay of the kept tree with and without the rows: no gene changes role, level, protein class, EC, reaction class, flags or conflicts; three genes with no name get one (`C2H2-type zinc finger domain-containing protein`, `BTB/POZ domain-containing protein`, `protein kinase domain-containing protein`; the other three labelled genes already had a sequence-derived name). (4) The `dark` rule against the study: all 12,801 genes of its Phase 0 dark pool are dark by the scope rule (1,127 more unknown genes carry only an eggNOG name or a TE keyword, which the InterProScan-only scope does not use).

**Deviations and findings.** (a) The strict Family test of rung N6 refused "Zinc finger C2H2-type" (an InterPro Domain entry carrying the founding-member token "C2H2"), so the rung uses the entry's type: Family entries pass the Family tests, any other unit the pathway test (764 against 812 names on the 834 labelled dark representatives); an InterPro Repeat entry reads "<name> repeat-containing protein". (b) Several winning-hit ties of the study are broken by bit score, database order, closer hit, then target name (the study broke them by file order): the 17 and 14 differences above. (c) Foldseek's `temp_db/latest` is a symbolic link to a directory it also holds: the clean-up of a chunk's raw directory never follows a link (found by the first live run). (d) The kept trees carry no T783 `weak_gene_model` flag (they predate it), so the flag's counts were checked in unit tests and the live run records `not_recorded`. (e) INSDC has no `/inference` category for a structural neighbour, so a name from the rung cites none and the GenBank `/note` names the rung.

**Unverified.** The `dark` scope on a real InterProScan run; the real download path of the two setup tools; the launcher in a browser (the web tests are source scans and pure helpers); T441's held-out benchmark of the setting.

**Decided after the build (the user, 2026-11-12, "Keep it").** A gene whose only evidence was at E5 (role `unknown`) and that a structure label reaches becomes `unknown_conserved` at E4 (rule BA-45: the label counts as E4 evidence, as G4 item 4 decided, and `unknown_conserved` is the role of family-type evidence with no function). In the study's records 156 of the 828 labelled dark representatives (300 genes of the batch) are `unknown` at E5 today (`phase4/G4_records.tsv` against `phase0/pools.tsv`); the other 672 (1,226 genes) are `unknown_conserved` at E3 already. No functional role is given.

**Checked by the orchestrator (2026-11-12).** BGC Annotate's reconciliation replayed on all 368 kept trees of the EBC batch (25,294 genes, 370 BGCs) at `bc025d4f` and at this branch, with no `structure_hit` row: every field of every gene and BGC is identical but `predicted_product_rule_version` (6 to 7) on the 10,111 genes FunSuite names. `scripts/local_ci.py` on `516f052d`: every job passed (the advisory ruff step aside).
