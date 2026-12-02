# The calibration campaign: one set of runs on six annotated genomes

Six calibrations wait for pipeline runs on the same genomes: the **held-out benchmark** (the provisional numbers of BGC Annotate and BGC Mining, measured with the genome's own species and genus left out of the reference databases), the **benchmark report against antiSMASH alone**, the **curated-match validation** (the S1 to S4 thresholds), the **absolute f-BGM threshold for Starship inputs**, and **measurements 4 and 5 of the virulence calibration** ([`virulence_calibration.md`](virulence_calibration.md)). This page says which tools the runs need and why, gives the one command per genome, what it leaves on disk, how long it should take, how to see that it finished, what to copy back and how each calibration reads the result. It is written for a Linux workstation without a container engine; [`../linux_host.md`](../linux_host.md) installs FunSuite there.

**One thing cannot be run today and is not in the commands** (section 2): measurements 4 and 5 need every gene of the genome annotated, which BGC Annotate does not do for a genome input. Everything else is in the commands below, the **exact** hold-out included (section 3).

## 1. The profile: what runs, what does not, and who reads it

The profile is the pipeline's own default with the tools nobody reads left out. Nothing is switched on that production does not run, and no pipeline option is added: every row below is an option of `funsuite bgc-mining`, `bgc-annotate`, `chemical-structure` or `curated-join` that exists.

Readers: **HB** held-out benchmark, **BR** benchmark report against antiSMASH alone, **CM** curated-match validation, **FT** f-BGM threshold, **V4/V5** virulence measurements 4 and 5.

| Tool or annotator | Read by | In the profile | Why, and what it costs |
| --- | --- | --- | --- |
| antiSMASH 8 (`--tools antismash`) | HB, BR, CM | **on**, profile `full` (the default) | a detector of the core extent, the baseline of BR, the region spans and the KnownClusterBlast hits CM reads. In `full`, CASSIS inside antiSMASH is most of the time (section 5); `--antismash-profile comprehensive` leaves it out and changes the BGC borders |
| f-BGM (`fbgm`) | HB, BR, FT | **on** | a detector; FT reads its kept per-contig score files. 5 to 7 hours a genome (section 5) |
| FunBGCeX (`funbgcex`) | HB, BR, CM | **on** | the third detector; its "similar BGC" is a FunBGCs entry. Minutes |
| Consolidation and its MIBiG DIAMOND search (KnownClusterBlast scoring) | HB, BR, CM | **on** | the BGC set and each BGC's `mibig_top_hit`; the search is on unless `--skip-mibig-blast` is given |
| BiG-SCAPE | none | off (`--skip-bigscape`) | nothing in the profile reads a family |
| CASSIS, icsBGC, starfish, CoreFinder | none | off | not detectors of the core-extent rule; CoreFinder was trained on data that holds these genomes' clusters |
| `antismash_harvest`, `context_ingest` | CM, HB | **on** | antiSMASH's domains and the KnownClusterBlast `mibig_hit` rows that `curated_match` reads |
| `interproscan_ingest` | HB | **on** | InterProScan on the proteins of the consolidated BGCs (about 1,000 a genome) and SMIPS; `catalytic_integrity` reads its run and the pipeline refuses the list without it. With the members the host installed (SignalP 6 and Phobius run inside it when chosen at setup; `--no-deeptmhmm2` leaves DeepTMHMM2 out). The largest cost of BGC Annotate |
| `reference_homology` | HB, CM | **on** | DIAMOND against MIBiG, MITE, Swiss-Prot Fungi and FunBGCs: the references the hold-out cleans, the entry similarities, the reference EC family and the product-name floors |
| `catalytic_integrity` | HB | **on** | the integrity labels the EC consensus vetoes with |
| `curated_match` | CM, HB | **on** | the S1 to S4 decision; runs no tool |
| `self_resistance` | HB | **on** | the two-allele duplicated-core-gene test (R2, a pyhmmer search of the whole proteome against the BUSCO profiles of the genome's lineage) and, from the InterProScan rows of the same run, its curated target panel: the documented producer and target pairs of the panel (fellutamide's `inpE` in *A. nidulans*, lovastatin's HMG-CoA reductase in *A. terreus*) are the only real-data test of the role `resistance_immunity`, which needs both. The resistance panel's own runs carry `self_resistance` alone, so the panel was "not read" there and the role never appeared. It needs the BUSCO odb12.2 lineage datasets (`funsuite setup --tools busco_lineages`, 6.06 GB downloaded and 5.5 GB on disk, part of a plain `funsuite setup`; step 00 audits them) and the taxonomy; measured 3.2 to 5.5 minutes a genome at 3 CPUs on the Mac (`resistance_calibration.md`) |
| `kofamscan`, `ec_predictor_hitec` | HB | **on** | the EC consensus needs families beside the reference one: KofamScan is the orthology family (eggNOG-mapper is off) and HIT-EC the learned one, whose probability floor the benchmark sweeps |
| `eggnog_mapper`, `dbcan`, `merops`, `tcdb`, `contp`, `p450`, `transcription_factors` | none of the six | off | a number that reads one of them (ConTP's distance, a TCDB floor) can add it later on the kept tree (below) |
| `localization`, `phibase`, `virulence_families`, `effector_predict`, `host_localization`, `funvfpred` | V4, V5 | off | only meaningful over every gene of the genome: section 2. DeepLoc 2.1 and TargetP run only inside `localization` |
| Chemical Structure: routing, antiSMASH, Stachelhaus-NN, PARAS and RAIChU | HB, BR | **on** (`--skip-bgc-map`) | the routing and the A-domain predictors; PARAS is on by default (the vote-fraction floor). BGC-MAP is off: nothing reads it and it was trained on MIBiG 4.0, which holds these genomes' clusters. MASPR is the other engine (`--engine maspr` runs no RAIChU) |
| `curated-join` (`--skip-reassembly`) | CM | **on** | writes `curated_vs_predicted.tsv`; the re-assembly is a ranked alternative nobody reads |
| Chemical Classification, Bioactivity & Properties | none | off | |

**An annotator left off now can be added later on the kept tree.** BGC Annotate's cache is per annotator and per protein sequence, so `funsuite bgc-annotate <tree> --annotators <the profile's list>,<one more>` runs the added one alone; the hold-out trees are then made again (delete them and run the runner again: it keeps a hold-out tree that exists, section 3).

## 2. What cannot be run today

**Measurements 4 and 5 (the secretome recall penalty and the false-positive load) need every gene of the genome in BGC Annotate's scope.** For a genome input the scope is the genes of the consolidated BGCs and no others ([`../bgc_annotate.md`](../bgc_annotate.md) §1): the PHI-base reference proteins the genome holds, and the genes a candidate-per-megabase count divides by the genome's length, mostly lie outside every BGC, so `virulence_calibration.py m4` and `m5` on these trees would measure a few secondary-metabolism genes. Only a Gene Prediction input has every gene in scope (the consolidation writes `genes_outside_bgcs` for it alone: `consolidation/etl.py`, `genes_outside_bgcs=... if step_0 else None`), and Gene Prediction refuses a whole genome. **The missing option** is a switch of `funsuite bgc-mining` (and `funsuite consolidate`, and the Snakemake key) that writes `genes_outside_bgcs` for a genome as for a Gene Prediction input; `load_scope` already reads it. Once it exists the measurements need no new detector run: consolidate each kept tree again (minutes, the tools' outputs are reused), then run `funsuite bgc-annotate` over every gene with `--host-context plant` (or `both`) and the annotators of the `localization, phibase, virulence_families, ...` row of the table. That annotation is the campaign's longest step: a genome-wide InterProScan run with the deep-learning members took **53 to 80 hours on the Mac** (the comment of `timeouts.interproscan` in `config/config.yaml`; not measured on the Linux host) and BGC Annotate's own limit is `--timeout-min 1440`, so the run needs a larger one. Measurement 4 also needs SignalP 6 (the secretion class is empty without it) and a transmembrane source (Phobius, or DeepTMHMM2, which takes 5 to 17 s a protein and is the cost to avoid with `--no-deeptmhmm2` where Phobius is installed).

## 3. The three modes and how they are kept side by side

| Mode | What it is | Where |
| --- | --- | --- |
| production | the tools run; nothing is left out of the references | `<root>/production/<sample>/` |
| leave-own-species-out | `funsuite bgc-annotate --holdout species --reference-search-depth all` on a **copy** of the production tree: the hits to references of the genome's own record, strain and species (taxon relations R0 to R2) and every hit at 95 % identity or more are left out of the four databases, the KnownClusterBlast rows of those relations too | `<root>/holdout-species/<sample>/` |
| leave-own-genus-out | the same with `--holdout genus` (R0 to R3) | `<root>/holdout-genus/<sample>/` |

**A hold-out is exact only if the search is deeper than production's.** `--holdout species|genus` is applied when the kept DIAMOND tables are read ([`../bgc_annotate.md`](../bgc_annotate.md), the hold-out). Production keeps the 25 best targets per query and database, so once the genome's own references are left out a reference that ranked 26th with them in (and is the 25th without them) is not in the table: the hold-out would see fewer references than a database without that species gives. On the 16 proteins of the check of section 9, 7 queries were in that case for the species hold-out and 7 for the genus one, and searching again at 25 returns the same 25 targets. The hold-out steps therefore ask for **`--reference-search-depth all`** (DIAMOND's `--max-target-seqs 0`: every target that passes the e-value and coverage floors; the runner's `--reference-search-depth N` takes a number of at least 25 instead, and `25` restores the re-read of production's tables with the depleted queries counted): `reference_homology` searches the BGC proteins again in the copy, applies the removals to the deep table and keeps the 25 best hits that stay of each query and database as its rows, which is what a search of the databases without those references returns. At `all` no table can be full, so `metadata.annotator_summaries.reference_homology.holdout.tally.exact` is `true` and `queries_possibly_depleted` is 0; at a number the report names the queries that may still be depleted. **Why `all` and not a deeper number, or only the depleted queries:** DIAMOND's time does not depend on the depth (13.0 to 13.6 s for the 16 proteins at 25, 100, 250, 500, 1000 and `all`, 3 CPUs; 8 s of it is loading the databases), so a deeper search costs what production's does and the kept tables are 2.5 times larger (1,844 hits against 748). Deepening only the depleted queries searches fewer proteins (7 of 16: 11.1 s against 13.4 s on the check) and needs a second search, a merge and a rule for the second depth in the annotator for that saving, which on a genome is minutes: not built. A number (say 500) would be exact unless a query's table were full of the genome's own references, which `all` rules out by construction.

**What it costs.** The two hold-out `bgc-annotate` commands each search the BGC proteins of the genome with DIAMOND once (about 1,000 proteins a genome, a few minutes at 12 CPUs: the check's 13.4 s for 16 proteins at 3 CPUs is about 8 s of fixed cost and 0.3 s a protein; not measured on a genome) and answer every other annotator from the copy's cache; the hold-out tree's kept reference tables replace the copy's own and are deeper than production's. The search is in the copy, never in the production tree, whose kept tables stay at 25.

A hold-out **reads the production tree's cache** (`bgc-annotate` keeps it beside the report) and writes the report, the evidence tables and the cache entries of its own tree: that is why the production tree is **copied** first (`bgc-annotate -o <elsewhere>` would write a new cache beside the new report and search every annotator again). The copy is the whole tree, Chemical Structure's output included, which the hold-out does not change; `curated-join` is run again on each copy because the curated match differs. The same sample name is used in the three roots, so each root opens as a results folder of its own.

What a hold-out tree does **not** hold out, and says so in `metadata.annotator_summaries.reference_homology.holdout.not_held_out`: BGC Mining's own KnownClusterBlast hits (`mibig_top_hit`), which Chemical Structure's analog hit reads, TCDB, MEROPS, eggNOG-mapper and PHI-base. The hold-out needs the genome's NCBI taxon (the runner requires `--tax-id`).

## 4. The genomes and the commands

Six genomes, each an assembly in a folder named after its accession and holding one GenBank file; the accession is also the sample's name. The *P. rubens* assembly is an argument of the commands (`PRUB` and its taxon), not a constant:

| Accession | Organism and strain | Taxon (`--tax-id`) | Proteins | Length (bp) | Sequences |
| --- | --- | --- | --- | --- | --- |
| GCF_000011425.1 | *Aspergillus nidulans* FGSC A4 | 227321 | 10,453 | 29,828,291 | 8 |
| GCF_000149615.1 | *Aspergillus terreus* NIH2624 | 341663 | 10,401 | 29,364,022 | 27 |
| GCF_000226395.1 (`PRUB`) | *Penicillium rubens* Wisconsin 54-1255 | 500485 | 12,791 coding sequences | 32,223,735 | 49 |
| GCF_000240135.3 | *Fusarium graminearum* PH-1 | 229533 | 13,312 | 36,458,046 | 19 |
| GCF_000143535.2 | *Botrytis cinerea* B05.10 | 332648 | 13,703 | 42,630,066 | 18 |
| GCF_000002655.1 | *Aspergillus fumigatus* Af293 | 330879 | 9,823 | 29,384,958 | 8 |

(Proteins, length and sequences counted from the RefSeq files on 2026-12-02; for GCF_000226395.1 from its GFF3 and translated coding sequences. Wisconsin 54-1255 is the strain of the *P. rubens* entries of MIBiG. Another assembly takes the same commands with its own accession and taxon.)

**Fetch** them on the host (NCBI's FTP, checked against the directory's `md5checksums.txt`; the helper is stdlib Python and writes `<root>/<accession>/<accession>.gbff` beside the downloaded `.gbff.gz`, which the pipeline ignores):

```bash
W=/data/funsuite; cd $W/FunSuite-BGC-NP; source scripts/linux_host/funsuite-host.sh $W; conda activate funsuite-bgc-np
export PRUB=GCF_000226395.1   # the P. rubens assembly (Wisconsin 54-1255)
python - <<'PY'
import os
import sys
from pathlib import Path
sys.path.insert(0, "tests/benchmark")
import resistance_genomes as g
for accession in ("GCF_000011425.1", "GCF_000149615.1", os.environ["PRUB"], "GCF_000240135.3", "GCF_000143535.2", "GCF_000002655.1"):
    print(accession, g.fetch_genome(accession, Path("/data/funsuite/calibration/genomes"))["gbff_sha256"])
PY
```

**Two of the six are given to antiSMASH as a copy: *B. cinerea* and *P. rubens*.** antiSMASH 8.0.4 stops at the first CDS feature of a record that breaks one of two rules, and NCBI's RefSeq files of these two genomes break one each (its messages are quoted):

| Genome | The fault antiSMASH names | Where it comes from | What the copy leaves out | What is lost |
| --- | --- | --- | --- | --- |
| GCF_000143535.2, *B. cinerea* B05.10 | "Multiple CDS features have the same location" | RefSeq writes each alternative transcript as a CDS feature of its own, at the same location, with the same locus tag, product and translation and its own protein accession (XP_...) | 706 CDS features at 555 locations (447 locations with two features, 76 with three, 24 with four, 5 with five, 3 with six): all but the first of each location | no gene and no protein: every locus tag keeps a CDS feature with the same translation (13,703 CDS features become 12,997); only the protein accessions of the other transcripts are not in the copy |
| GCF_000226395.1, *P. rubens* Wisconsin 54-1255 | "translation longer than location allows" | 84 CDS features whose /translation is longer than their location (83 with the exception "reasons given in citation", 1 without), for proteins that are not the translation of their coordinates | those 84 CDS features | **84 of 12,791 genes (0.7 %)**: 12,791 CDS features become 12,707; the gene and mRNA features of the 84 stay in the copy |

The copy is made by `tests/benchmark/derive_antismash_input.py <input.gbff> <output.gbff>`, which the runner calls in step `00-derive-input` for every genome and which does nothing to a file antiSMASH accepts (the step is then `skipped`: *read as published*). Its rules, decided on purpose: a CDS whose translation is longer than its location allows is left out first (antiSMASH checks the translation before it takes the location); of several CDS features at one location **the first in the file is kept**, which is the transcript NCBI lists first and the same on every run (on the real *B. cinerea* file all 555 groups share their locus tag, product and translation, and differ only in `protein_id`, so the first-in-file rule keeps the proteome whole); every other line is copied byte for byte (the output is the input without the lines of the left-out features, checked on both files: a subsequence of the input's lines); the same input gives the same bytes. Beside the copy it writes `<file>.dropped.tsv` (every left-out feature: record, locus tag, protein id, location, reason, detail, and the feature kept at that location) and `<file>.derivation.json` (the sha256 of the input and of the copy, the counts, the genes with no CDS feature left, the rules); the runner keeps all three in `<root>/input/<sample>/`, reads `01-bgc-mining` from that folder, and names the copy, its drop record and the hashes on the step's line of the record. **The published file stays what it is**: the unmodified files are the ones the resistance panel pins and the truth sets read. The two drop records of the unmodified files are committed (`tests/benchmark/truth_sets/<assembly>/antismash_input_dropped.tsv.gz`) and `tests/test_derive_antismash_input.py` checks against the draft truth sets that **no gene of either set is lost** (one truth-set gene, *B. cinerea*'s botrydial gene BCIN_12g06420, is in the *B. cinerea* record because it has two CDS features at one location, two transcripts of one gene: the copy keeps the first, with the same locus tag and translation). To make a copy by hand: `python tests/benchmark/derive_antismash_input.py $G/GCF_000143535.2/GCF_000143535.2.gbff /data/funsuite/calibration/derived/GCF_000143535.2/GCF_000143535.2.gbff`. A genome the guide does not name that antiSMASH refuses is stopped, in seconds, by a message that says which fault it met and to run this script ([`../bgc_mining.md`](../bgc_mining.md)).

**Run** (one command a genome; in `tmux`, with the profile sourced and `funsuite-bgc-np` active as in [`../linux_host.md`](../linux_host.md) section 4.3; `12` is the CPUs of that run):

```bash
G=/data/funsuite/calibration/genomes; O=/data/funsuite/calibration/runs
PRUB=GCF_000226395.1; PRUB_TAXON=500485      # the P. rubens assembly and its taxon
python tests/benchmark/calibration_campaign.py $G/GCF_000011425.1 $O 12 --tax-id 227321    # A. nidulans FGSC A4
python tests/benchmark/calibration_campaign.py $G/GCF_000149615.1 $O 12 --tax-id 341663    # A. terreus NIH2624
python tests/benchmark/calibration_campaign.py $G/$PRUB $O 12 --tax-id $PRUB_TAXON          # P. rubens
python tests/benchmark/calibration_campaign.py $G/GCF_000240135.3 $O 12 --tax-id 229533    # F. graminearum PH-1
python tests/benchmark/calibration_campaign.py $G/GCF_000143535.2 $O 12 --tax-id 332648    # B. cinerea B05.10
python tests/benchmark/calibration_campaign.py $G/GCF_000002655.1 $O 12 --tax-id 330879    # A. fumigatus Af293
```

The six can run one after the other or side by side (two or three at a time, each in its own `tmux` window, 12 to 16 CPUs each: one f-BGM run does not use 48). `--dry-run` prints the steps and runs nothing; `--no-holdout` stops after production; `--antismash-profile comprehensive` and `--no-deeptmhmm2` are the two cost levers (section 5).

**The steps** (the runner runs these commands and nothing else; `<tree>` is `<root>/production/<sample>`):

| Step | Command | What it is for |
| --- | --- | --- |
| 00 | `funsuite setup --check-only --tools <the profile's tools> --log-dir <root>/campaign/<sample>/preflight-logs` | stops at once, naming `funsuite setup`, if an asset is missing; downloads nothing |
| 00 | `derive_antismash_input.py` on the genome folder's GenBank file, in process | only a file antiSMASH refuses gets a copy, in `<root>/input/<sample>/` with its drop record and hashes; `01` then reads the copy's folder; a file that needs nothing is read as published (`skipped`); a copy made earlier for the same input is kept (`skipped`) |
| 01 | `funsuite bgc-mining <genome folder> --tools antismash,fbgm,funbgcex --output-dir <root>/production --cpus N --skip-bigscape --tax-id T` | the detectors, the consolidation and its MIBiG search |
| 02 | `funsuite bgc-annotate <tree> --cpus N --annotators antismash_harvest,interproscan_ingest,context_ingest,reference_homology,catalytic_integrity,curated_match,kofamscan,ec_predictor_hitec,self_resistance` | BGC Annotate, production |
| 03 | `$FUNSUITE_RAICHU_ENV/bin/funsuite chemical-structure <tree> --cpus N --skip-bgc-map` | routing, predictors, RAIChU; it runs in the `funsuite-raichu` environment, which imports RAIChU in process (the root environment stops it at the pre-flight naming that package); `funsuite setup` stores the variable, so open a fresh shell after setup as in [`../linux_host.md`](../linux_host.md) section 4.3, or give `--structure-funsuite <path to funsuite in that environment>` |
| 04 | `funsuite curated-join <tree> --skip-reassembly` | the benchmark table of curated against predicted structures |
| 05, 08 | a copy of `<tree>` to `<root>/holdout-species/<sample>` and `<root>/holdout-genus/<sample>` | skipped when the tree exists |
| 06, 09 | `funsuite bgc-annotate <copy> ...` as in 02, with `--holdout species` / `--holdout genus` and `--reference-search-depth all` | the exact hold-out: `reference_homology` searches the BGC proteins again at every depth, the other annotators answer from the cache |
| 07, 10 | `funsuite curated-join <copy> --skip-reassembly` | |

Every command verifies its own tools before it starts and stops with a message naming `funsuite setup`: nothing is downloaded or configured during a run.

## 5. Time and disk

**The profile has not been run on a whole genome, on the Linux host or anywhere**; the figures are measurements of single steps on smaller inputs, scaled, and each says where it comes from. Steps run one after another inside a genome; the whole of one genome is **about 10 to 24 hours at the Mac's speeds**, so six genomes are 2.5 to 6 days one after the other and less side by side.

| Step | Estimate for these genomes | Source |
| --- | --- | --- |
| 00 pre-flight | 11 to 16 s | measured 2026-12-02 on the Mac (11.5 s for the 19 tools the profile had before `self_resistance` added `busco_lineages`; 11.5 s for `busco_lineages` and `taxdump` alone) |
| 00 derive-input | 2 to 3 s a genome | measured 1.4 s for *B. cinerea* (76 MB, 18 records, 706 CDS features left out) and 1.7 s for *P. rubens* (84), two reads of the file; a genome that needs no copy takes the first read |
| 01 antiSMASH `full` | about 5 to 6 h (44 regions in Af293) | measured per chromosome on the Mac (73 min and 50.6 min, of which CASSIS is 3,989 s for 10 anchors, MEME under Rosetta 2; `../bgc_mining.md`), scaled by region count; not measured on a genome. Native MEME on the host is expected to be faster: not measured |
| 01 antiSMASH `comprehensive` | about 22 min (Af293) to 32 min (B. cinerea) | measured 172 s for one 3.8 Mb chromosome, scaled by length |
| 01 f-BGM | A. fumigatus 5.0 h, A. terreus 5.3 h, A. nidulans 5.3 h, P. rubens 6.5 h, F. graminearum 6.7 h, B. cinerea 6.9 h (36 h for the six) | measured 37.8 min for 1,248 proteins at 10 cores on the Mac (2026-09-30), scaled by protein count; not measured on a genome or on the host |
| 01 FunBGCeX, consolidation, MIBiG search | minutes | measured 16 s, 2 s and 7 s on one chromosome; not measured on a genome |
| 02 BGC Annotate | 3 to 8 h | InterProScan 59 min of tasks for 177 BGC proteins on the Mac (emulated member images, `../bgc_annotate.md` §12), about 1,000 BGC proteins a genome (1,065 in Af293); the host runs the members natively: not measured. DeepTMHMM2 is the largest member (16 min of the 59); `--no-deeptmhmm2` removes it. `self_resistance` adds 3 to 6 minutes a genome (3.2 to 5.5 min at 3 CPUs on the Mac, `resistance_calibration.md`) |
| 03 Chemical Structure | 1 to 2 h | measured 18.8 min for the 9 BGCs of one Af293 chromosome, BGC-MAP included (2026-09-30), scaled to about 54 BGCs; this profile not measured |
| 04, 07, 10 curated-join | minutes | not measured on a genome |
| 05 to 10 hold-outs | the copy, then two DIAMOND searches of the BGC proteins (`reference_homology` at `all`) and the re-read of the other annotators: minutes each | measured 13.4 s for 16 proteins at 3 CPUs (8 s fixed, 0.3 s a protein), the same at 25 and at `all`; not measured on a genome |

**Memory:** antiSMASH `full` peaked at 5.8 GB on the Mac; one DeepTMHMM2 task asks for 8 GiB and the pre-flight refuses a host below 15,360 MiB ([`../linux_host.md`](../linux_host.md) section 4.6); three runs side by side stay well inside the host's 503 GiB, but it is shared.

**Disk:** the three trees of a genome are copies of one another, so a genome takes about **5 to 6 GB and the six about 35 GB** (estimate: the whole-genome tree of *R. edulis*, which ran antiSMASH, f-BGM, FunBGCeX, icsBGC and starfish and BiG-SCAPE, is 2.5 GB, 1.1 GB of it icsBGC, which the profile does not run; the three copies of about 1.5 to 2 GB; not measured with this profile). Give the run 60 GB.

## 6. How to see that it finished

Each run prints `DONE <sample>: 12 steps` and exits 0; a failure prints `FAILED <sample> <step> (exit N): <the command>` and the path of that step's log, and exits 1. Run the same command again to continue: finished work is kept (BGC Mining reuses a completed tool output, BGC Annotate its cache, a hold-out tree that exists is not copied over). The record of every run is one line a step:

```bash
column -t -s$'\t' $O/campaign/GCF_000011425.1.steps.tsv     # sample, step, status (ok, failed, skipped), exit status, minutes, UTC start, command
```

Twelve lines (`ok`, except the two copies and `00-derive-input`, which are `ok` or `skipped`) mean the commands ended; the line of `00-derive-input` says whether the genome is read as published or a copy of its GenBank file (with its drop record and the sha256 of both files) is what `01-bgc-mining` was given. To read the results as well (each hold-out tree should say `search_depth` 0, `queries possibly depleted` 0 and `exact` True; production has no depth and no tally):

```bash
S=GCF_000011425.1
for mode in production holdout-species holdout-genus; do
  python - "$O/$mode/$S" <<'PY'
import json, sys
from pathlib import Path
tree = Path(sys.argv[1])
report = json.loads((tree / "d_step2_bgc_annotate" / "bgc_annotate.json").read_text())
meta = report["metadata"]
tally = (meta.get("annotator_summaries", {}).get("reference_homology", {}).get("holdout") or {}).get("tally") or {}
print(tree.parent.name, "bgcs", len(report["bgcs"]), "genes", len(report["genes"]), "holdout", meta["reference_holdout"],
      "hits removed", tally.get("hits_removed"), "queries possibly depleted", tally.get("queries_possibly_depleted"), "exact", tally.get("exact"))
PY
done
ls $O/production/$S/z_work/c_step1_bgc_mining/fbgm/tmp_result/genome_mining_tmp_result/*/ | wc -l   # one score file per contig that f-BGM read
```

## 7. What to copy back

All three trees of every genome, the record and, for *B. cinerea* and *P. rubens*, the copy of the input with its drop record (`<root>/input/<sample>/`); `z_work/` must come with the trees (it holds f-BGM's per-contig scores and the hold-out's cache; **do not run `funsuite export --clean-work` or `funsuite results clean-work` on these trees**). From the Mac:

```bash
rsync -a --info=progress2 <user>@<host>:/data/funsuite/calibration/runs/ ~/funsuite-calibration/runs/
```

The hold-out trees are copies of the production tree with a different `bgc_annotate.json` and deeper kept reference tables (2.5 times production's on the check), so the transfer is about three times the production trees (section 5).

## 8. How the six consumers read the trees

A fresh run writes the results layout 2 ([`../results_layout.md`](../results_layout.md)): the folders are `c_step1_bgc_mining/`, `d_step2_bgc_annotate/`, `e_step3_chemical_structure/` and the working data is in `z_work/`.

| Consumer | Reads | Where in each tree |
| --- | --- | --- |
| Held-out benchmark | the gene rows, EC votes, product names, entry similarities and curated match of each mode, and the core extents | `d_step2_bgc_annotate/bgc_annotate.json` and `evidence/`, `c_step1_bgc_mining/bgc_mining.json` |
| Benchmark report against antiSMASH alone | the consolidated BGCs against the truth sets, and antiSMASH's own regions | `c_step1_bgc_mining/bgc_mining.json`, `c_step1_bgc_mining/tools/antismash/` |
| Curated-match validation | the kept DIAMOND tables of the four databases (production's hold 25 targets a query, the hold-out trees' every target: the rows of a hold-out are the 25 best that stay), the consolidated report, Chemical Structure's report and the join's table | `z_work/d_step2_bgc_annotate/raw/reference_homology/*/diamond_*.tsv`, `c_step1_bgc_mining/bgc_mining.json`, `e_step3_chemical_structure/chemical_structure.json`, `e_step3_chemical_structure/curated_vs_predicted.tsv`, in all three trees |
| f-BGM threshold | each contig's peptide scores (`pred_score`); the genome's threshold is their 0.99 quantile | `z_work/c_step1_bgc_mining/fbgm/tmp_result/genome_mining_tmp_result/<run id>/<contig>.csv`, production only |
| Virulence measurements 4 and 5 | `exports/fungi_bgc_annotated_genes.tsv` and `evidence/phibase.tsv` of a tree annotated over every gene | not these trees (section 2) |

**The maintainer scripts that exist today read layout 1.** `tests/benchmark/curated_holdout_af293.py` and `virulence_calibration.py m4` / `m5` open `bgc_annotate/...`, `consolidated/...` and `chemical_structure/...` by those names, which a fresh tree does not have: they find the files through `funsuite_bgc_np.results_layout.ResultsLayout(tree).locate(...)` or are given the layout-2 paths before they are used on these trees.

## 9. What the runner was checked on

On 2026-12-02, on a Mac at 3 CPUs, never on a genome. **The whole runner** (eleven steps, the real tools) ran on a 42.5 kb cut of *A. fumigatus* Af293 chromosome 6 with the gliotoxin cluster and 16 genes (`--tax-id 330879`): the pre-flight 0.3 min, BGC Mining 4.6 min (antiSMASH `full` found 1 region, FunBGCeX 2 clusters, f-BGM scored the 16 proteins and called none, so `genome_mining_tmp_result/<run id>/<contig>.csv` was written all the same), BGC Annotate 39.5 min (InterProScan runs in emulated container images on a Mac and is nearly all of it), Chemical Structure and the join seconds, the two copies and the two re-reads under a minute (the species hold-out left out 63 of 748 hits, the genus hold-out 276, 7 queries possibly depleted in both: the re-read of production's tables). A second run of the same command over the same output root ran every command again and finished in under a minute (BGC Mining and BGC Annotate answered from what they had kept; the three trees were not copied again). That cut routes to `REVIEW` in Chemical Structure (its antiSMASH region reaches the end of the sequence), so **the predictors were checked on a second cut**: 84 kb of the same chromosome with the fumiquinazoline cluster and 25 kb flanks, `bgc-mining` then `chemical-structure --skip-bgc-map` in the RAIChU environment (route `A_ASSEMBLE`, PARAS called anthranilic acid at a vote fraction of 0.915, RAIChU drew a structure) and `curated-join --skip-reassembly` (3 rows of `curated_vs_predicted.tsv`).

**The derived inputs** were checked on the unmodified RefSeq files of both genomes (2026-12-02). `derive_antismash_input.py` leaves out 706 of the 13,703 CDS features of *B. cinerea* (555 locations, no gene lost) and 84 of the 12,791 of *P. rubens* (84 genes lost) in 1.4 and 1.7 s; each copy is exactly the input's lines without the left-out blocks (a subsequence of the input), and its CDS features (location, locus tag, protein accession, translation), its other features and its sequences are those of the copies the resistance calibration gave antiSMASH (compared feature by feature; the bytes differ because those copies were written again by Biopython). antiSMASH 8.0.4's own GenBank parsing (`Record.from_genbank`) refused a 26 kb cut of the published *B. cinerea* chromosome around BCIN_01g00450 and a 16 kb cut of the published *P. rubens* record NW_003020110.1 around Pc21g00390 with the two messages of the table above and accepted the same cuts as copies; `funsuite bgc-mining --tools antismash --antismash-annotation-profile minimal --no-consolidate` ran on each copy in 6 s at 3 CPUs and stopped in 6 s on each published cut with the plain message of [`../bgc_mining.md`](../bgc_mining.md). The runner's `00-derive-input` step ran on both real files (1.4 and 1.6 s, then 0.1 s for the kept copy). **Not done:** a whole copy made by this version of the script was not given to antiSMASH (the resistance calibration's copies, the same CDS features, were), and the rest of the runner ran on a stand-in program only.

**The exact hold-out** was checked on the kept tree of that run (copies of it, `bgc-annotate --annotators reference_homology`, 3 CPUs): at depth 25 the species hold-out leaves out 63 of 748 hits and 7 of 16 queries are possibly depleted (the genus hold-out 276 and 7); at `--reference-search-depth all` the species hold-out leaves out 97 of 1,844 hits, the genus hold-out 645, and no query is possibly depleted (`exact` true; also at 100 and 250 for the species hold-out and at 100 for the genus one), each in 13.5 to 14.2 s against 2 s for a re-read. The rows of a hold-out of one taxon (*A. fumigatus*, `--exclude-reference-taxon 746128`, which depends on the reference alone) were compared with DIAMOND's own search at 25 of each database **built without the references the hold-out removes**: the same reference sets in 42 of the 44 (database, query) tables at `all` (the other two differ by one hit near the 25th place, 365 against 364 bits and 56.6 against 51.6 bits, which DIAMOND's own selection reports differently in the smaller database) and in 26 of 44 at depth 25 (the 18 others had lost 1 to 3 references).

**Not checked:** InterProScan's native route (a Linux host's), native MEME inside antiSMASH, a sequence set of tens of contigs, the size of the trees, and every time in section 5 (they are scaled from single-step measurements). The runner's own behaviour (order, the stop at the first failure, a run again, the copy kept, the record) is unit-tested with a stand-in program (`tests/test_calibration_campaign.py`), and the same test checks that every option the runner passes is one `funsuite` parses.
