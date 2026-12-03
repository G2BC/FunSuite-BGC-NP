# The calibration campaign: one set of runs on six annotated genomes

Six calibrations wait for pipeline runs on the same genomes: the **held-out benchmark** (the provisional numbers of BGC Annotate and BGC Mining, measured with the genome's own species and genus left out of the reference databases), the **benchmark report against antiSMASH alone**, the **curated-match validation** (the S1 to S4 thresholds), the **absolute f-BGM threshold for Starship inputs**, and **measurements 4 and 5 of the virulence calibration** ([`virulence_calibration.md`](virulence_calibration.md)). This page says which tools the runs need and why, gives the one command per genome, what it leaves on disk, how long it should take, how to see that it finished, what to copy back and how each calibration reads the result. It is written for a Linux workstation without a container engine; [`../linux_host.md`](../linux_host.md) installs FunSuite there.

**Measurements 4 and 5 need every gene of the genome annotated**, which BGC Annotate does not do for a genome unless BGC Mining is asked for it (`funsuite consolidate --every-gene`): they are the optional **genome-wide tree** of section 2, made by the same runner with `--genome-wide`, and the longest step of the campaign (hours to days a genome). Everything else is in the commands of section 4, the **exact** hold-out included (section 3).

## 1. The profile: what runs, what does not, and who reads it

The profile is the pipeline's own default with the tools nobody reads left out. Nothing is switched on that production does not run, and the profile adds no pipeline option: every row below is an option of `funsuite bgc-mining`, `bgc-annotate`, `chemical-structure` or `curated-join` that exists. The optional genome-wide tree (section 2) uses one option added for it, `funsuite consolidate --every-gene`, off by default.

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
| `localization`, `phibase`, `virulence_families`, `effector_predict`, `funvfpred` (and `merops`) | V4, V5 | off here, on in the genome-wide tree (`--genome-wide`) | only meaningful over every gene of the genome: section 2. DeepLoc 2.1 and TargetP run only inside `localization`. `host_localization` is in neither: no association, level or secretion class reads its rows |
| Chemical Structure: routing, antiSMASH, Stachelhaus-NN, PARAS and RAIChU | HB, BR | **on** (`--skip-bgc-map`) | the routing and the A-domain predictors; PARAS is on by default (the vote-fraction floor). BGC-MAP is off: nothing reads it and it was trained on MIBiG 4.0, which holds these genomes' clusters. MASPR is the other engine (`--engine maspr` runs no RAIChU) |
| `curated-join` (`--skip-reassembly`) | CM | **on** | writes `curated_vs_predicted.tsv`; the re-assembly is a ranked alternative nobody reads |
| Chemical Classification, Bioactivity & Properties | none | off | |

**An annotator left off now can be added later on the kept tree.** BGC Annotate's cache is per annotator and per protein sequence, so `funsuite bgc-annotate <tree> --annotators <the profile's list>,<one more>` runs the added one alone; the hold-out trees are then made again (delete them and run the runner again: it keeps a hold-out tree that exists, section 3).

## 2. The genome-wide tree: virulence measurements 4 and 5

**Measurement 4 (the secretome recall penalty) and measurement 5 (the false-positive load) need every gene of the genome in BGC Annotate's scope.** The PHI-base reference proteins a genome holds, and the genes a candidate-per-megabase count divides by the genome's length, mostly lie outside every BGC, and for a genome input the scope is the genes of the consolidated BGCs and no others ([`../bgc_annotate.md`](../bgc_annotate.md) §1). **`funsuite consolidate --every-gene`** (also `funsuite bgc-mining --every-gene`, and `consolidation.every_gene` in the Snakemake config) makes the report record the genes no BGC lists, as a Gene Prediction input always did, and the genome's length ([`../bgc_mining.md`](../bgc_mining.md) §4.2.6 says why the switch is there and what it changes: nothing else). It is off by default.

**The tree.** `--genome-wide` adds a fourth tree, `<root>/genome-wide/<sample>/`, built like a hold-out tree: a copy of the production tree (no detector runs again), then, in this order:

| Step | Command | What it is for |
| --- | --- | --- |
| 11 | a copy of the production tree to `<root>/genome-wide/<sample>` | skipped when the tree exists |
| 12 | `funsuite consolidate <tree> --assembly <genome folder> --every-gene --skip-bigscape --asked-tools antismash,fbgm,funbgcex --tax-id T` | writes the report again on the copy from the detectors' kept outputs: **no detector runs** (seconds to minutes: the MIBiG search of the BGC proteins; the consolidation of the whole *A. fumigatus* record without any tool output took 5 s and 0.4 GB) |
| 13, 15, 17, 19 | `funsuite bgc-annotate <tree> --annotators interproscan_ingest,merops,localization,phibase,virulence_families,effector_predict,funvfpred --host-context both\|animal\|plant\|unknown --timeout-min 10080` | BGC Annotate over every gene. `both` is the long run; the other three read the kept answers (see below) |
| 14, 16, 18, 20 | keep `fungi_bgc_annotated_genes.tsv`, `evidence/phibase.tsv` and `bgc_annotate.json` under `<root>/readings/<host context>/<sample>/` | the files the two measurements read, which are what is copied back |

**The annotators are what the two measurements read and what those depend on, no more.** `phibase` gives the PHI-base reference proteins (measurement 4's population) and a row of every association; `virulence_families`, `effector_predict` (EffectorP 3.0, the plant track) and `funvfpred` (FunVFPred, the animal track) give the other rows of an association (measurement 5 counts `supported` and `candidate`); `interproscan_ingest` gives the domain rows `virulence_families` reads and the transmembrane topology of DeepTMHMM2 or Phobius, `localization` the signal peptides (SignalP 6, a member of the InterProScan run), DeepLoc 2.1 (the GPI-anchor proxy) and TargetP when installed, and `merops` the two peptidase-family rows of the families table: together they are a gene's **secretion class**, which measurement 4 reads and which gates an association's level. `host_localization` (LOCALIZER) is left out: its rows inform no association, level or secretion class. The pre-flight (step 00) lists their tools, SignalP 6 and DeepLoc 2.1 (the licensed copies of the host) included, because measurement 4 cannot be made without them.

**Host contexts.** A gene's association depends on the host context (a classifier row exists only under the track it fits, PHI-base's partitions follow the context), and `both` pools plant and animal: **the association of a gene cannot be read per track from a `both` run**, only from a run under each context. One run under `both` writes every track's evidence, and the three others read it: in the same tree, from its cache, which costs a reconciliation and PHI-base's two DIAMOND searches, not the tools. **The order is `both`, `animal`, `plant`, `unknown`** because an annotator's cache is one manifest that a context which gates the annotator off replaces: measured on a 27-gene tree (3 CPUs), `animal` after `both` read FunVFPred's kept answers and ran it on 0 proteins (4 s), `plant` ran EffectorP again (11 s) and `unknown` ran nothing but the PHI-base searches (6 s); in the order `both`, `plant`, `animal`, `unknown` the same tree ran FunVFPred twice (146 s the second time) and EffectorP once. At 10,000 to 14,000 proteins FunVFPred is the costly one (about 16 CPU-hours), EffectorP minutes. After each context the three files are kept, so the readings of the four contexts stay apart while the tree ends as the last run made it.

**What each annotator grows with, and what it costs on a genome.** A genome is 10,000 to 14,000 genes (the six: 9,823 to 13,312 loci with a protein, section 4), 8 to 14 times the 1,000 proteins of a BGC-only run. In the last column *measured* is the figure of a run (its size is said), *scaled* a measurement multiplied to the size of a genome and *estimated* a figure with no measurement of the Linux host behind it; the host's own speeds were measured for nothing here.

| Annotator | What grows with the gene count | Cost for about 12,000 proteins | Source |
| --- | --- | --- | --- |
| `interproscan_ingest` | one InterProScan run per chunk of 1,000 proteins (12 to 14 runs; the proteins the production tree's cache holds are not run again); one DeepTMHMM2 task asks 8 GiB and is the critical path; the run assembled from the chunks (JSON about 42 KB a gene, 0.5 GB) | the Mac's emulated images took **307 min of tasks for the 1,248 proteins of one chromosome** (the 488 min of a whole-chromosome run with the TMbed it no longer runs taken out; DeepTMHMM2 132 min of it, 6.3 s and 24 CPU-seconds a protein): about **49 h of wall time for 12,000 proteins at 4 CPUs there**, DeepTMHMM2 alone about 80 CPU-hours. On the host: not measured; **12 CPUs and native images make 6 to 17 h likely** (a ratio of CPUs and an emulation factor of 1 to 3, no more) | measured on 1,248 proteins (Mac), scaled; the host's: estimated |
| `localization` | chunks of 500 proteins; DeepLoc 2.1 runs on each (its driver peaks at 5.5 GB) | DeepLoc 2.1 took 5.6 min for the 177 BGC proteins of the same chromosome (2 s a protein): about 6 h for 12,000. SignalP 6 is an InterProScan member (3 of its 59 minutes for the 177 proteins: about 3 h of task time) | scaled |
| `phibase` | chunks of 500 proteins, two DIAMOND databases each (26 chunks, the databases loaded each time) | the whole proteome of each of the six genomes (9,823 to 13,312 proteins) against both partitions took **25 to 31 s at 3 CPUs** as one search; in chunks, minutes | measured (2026-12-03) |
| `merops` | chunks of 500 proteins, DIAMOND | 500 proteins took 0.45 s of search: seconds for a genome | measured on 500 proteins, scaled |
| `virulence_families` | one chunk with every protein: it holds every domain row of the scope in memory | seconds, memory of the rows below | estimated |
| `effector_predict` | chunks of 1,000 proteins, one CPU each, side by side | EffectorP 3.0 took 10.5 s for 1,000 proteins (60 WEKA models): about 2 min of CPU for a genome, and again under `plant` | scaled from 1,000 proteins |
| `funvfpred` | chunks of 50 proteins, one thread each: the UniRep recurrence is sequential, 9.9 ms a residue | about 5.8 million residues: **about 16 CPU-hours, 1.4 h at 12 CPUs** (run once: the order of the contexts above) | measured per residue (Mac), scaled |
| reconciliation and the exports | per gene (the evidence rows of every annotator are held in memory) | the replay of the 1,685 genes (257,000 rows) of a kept *Fusarium* tree takes 25 s and 2 GB at one CPU: **minutes and 4 to 8 GB** for a genome, each context. The scope, reconciliation and exports of the whole *A. fumigatus* record with no evidence at all took 6 s and 0.5 GB; `bgc_annotate.json` was 16.5 MB with none | the replay measured, scaled |

The **whole `both` run** is therefore expected at about **10 to 30 hours with 12 CPUs** (InterProScan with DeepTMHMM2 is most of it), and each of the three other contexts at minutes (a reconciliation, the PHI-base searches, the re-assembly of the InterProScan run from its chunks); with `--genome-wide-no-deeptmhmm2` and Phobius installed the DeepTMHMM2 share (about 7 h at 12 CPUs, scaled) goes. **These are estimates; the first genome run is the measurement** (the pilot below), and the runner's record (`<root>/campaign/<sample>.steps.tsv`) holds the minutes of every step.

**Which limits to raise.** Only one: the **time limit of BGC Annotate's whole step** (every annotator and the reconciliation together), `funsuite bgc-annotate --timeout-min` and `timeouts.bgc_annotate` in the Snakemake config. It is 1,440 minutes (24 h) for a run over the genes of the BGCs and **`funsuite bgc-annotate` refuses it for an every-gene scope, at once and naming the option** (`bgc_annotate.every_gene_limit_problem`; the Snakemake workflow refuses it when it is parsed), so a run is never stopped hours in by a limit nobody raised; the runner passes **10,080 minutes** (a week: the limit of a standalone whole-genome InterProScan run, a hang guard and no estimate; `--genome-wide-timeout-min`). The per-tool `timeouts.*` keys (`phibase`, `effectorp`, `funvfpred`, `interproscan` ...) bound the standalone commands only: inside BGC Annotate every annotator runs under `bgc_annotate`. `timeouts.consolidation` (2,880) covers the consolidation's MIBiG search, which is the same as production's. On a cluster scheduler the rule's `time_min` (`bgc_annotate.time_min`, reserved time only) must cover the step too. **Memory:** DeepTMHMM2 asks 8 GiB a task and the pre-flight refuses a host under 15,360 MiB; the runner's own step is estimated at 4 to 8 GB.

**Disk.** The genome-wide tree is estimated at 2 to 4 GB (the InterProScan outputs twice, as chunks and as the assembled run, the evidence tables about 22 KB a gene, the exports); the readings of the four contexts are about 60 MB each for a genome (`bgc_annotate.json` 3 KB a gene, the gene table, PHI-base's table), 0.3 GB a genome and about 1.5 GB for the six. Give the campaign 80 GB instead of 60.

**What the Linux host's kept batch says it has.** The kept 368-Starship batch (version 0.2.0, made on that host) was read for the secretion class of its 25,294 genes: **it is filled for every gene, and it is never `classical`.** SignalP 6.0 ran in all 368 trees (971 genes have a signal peptide, in 267 trees) and DeepLoc 2.1 in all 368, but **neither a transmembrane source ran**: the batch was run with `--no-deeptmhmm2` and Phobius was "not installed", so every gene with a signal peptide is `topology_not_assessed` (884) or `sp_retained` (87: 86 by the GPI proxy, 1 by an ER-retention signal), and the rest `not_secreted` (23,034) or `deeploc_extracellular_only` (1,289). **Measurement 4 on that configuration would have counted every secreted protein as failing the gate.** The genome-wide tree therefore never leaves DeepTMHMM2 out unless asked (`--genome-wide-no-deeptmhmm2`, which needs Phobius on the host), and `virulence_calibration.py m4` refuses a tree where SignalP 6, DeepLoc 2.1 or a transmembrane source did not run, or where no gene is `classical`, naming the tool. A host that has DeepTMHMM2 (it is part of `funsuite setup`) needs nothing more.

**What measurement 4 counts, and the 30-item rule.** The definition is the PHI-base reference proteins a genome holds (the genome's genes that are the reference or a copy of it: a `phi_hit` of a virulence phenotype at 95 % identity and 90 % coverage) that fail the secretome gate (`secretion_class` not `classical`; a gene with no class is not assessed). **The literature value (8 to 16 %, Jones et al. 2021) is the share of confirmed effectors that signal-peptide prediction misses**; a PHI-base reference protein is a gene whose deletion changed virulence, and most are kinases, transporters or transcription factors that no one expects to be secreted. The harness therefore reports **three strata** (all reference proteins, the effector-labelled ones, the others) and the literature value compares with the **effector-labelled** stratum alone. **Denominators on the six genomes** (the proteomes searched against the installed PHI-base 4.19 with the annotator's own DIAMOND options and floors, 2026-12-03, 3 CPUs, 25 to 31 s each; one protein for each locus tag of RefSeq's translated coding sequences, *A. fumigatus* from its GenBank file: the proteins of section 4's table are RefSeq's protein records, which count alternative transcripts; the *P. rubens* tree is made from the copy of section 4 and lacks 84 of its genes):

| Genome | Proteins | Reference proteins | Effector-labelled | Others |
| --- | --- | --- | --- | --- |
| *A. nidulans* FGSC A4 | 10,516 | 13 | 0 | 13 |
| *A. terreus* NIH2624 | 10,401 | 8 | 0 | 8 |
| *P. rubens* Wisconsin 54-1255 | 12,791 | 11 | 0 | 11 |
| *F. graminearum* PH-1 | 13,312 | 452 | 2 | 450 |
| *B. cinerea* B05.10 | 11,698 | 152 | 1 | 151 |
| *A. fumigatus* Af293 | 9,823 | 165 | 0 | 165 |
| **six genomes** | 68,541 | **801** | **3** | **798** |

The project's rule is 30 items for a statistic (`minimum_n`, one number for every stage): a stratum with fewer assessed proteins prints `not assessed at this depth`, never a rate or an interval. **The six genomes give 801 reference proteins and 798 others, and three effector-labelled proteins**: the pooled "all" and "others" strata and three genomes (*F. graminearum*, *B. cinerea*, *A. fumigatus*) reach 30; **the effector-labelled stratum, the one the literature value is about, does not, in any genome or pooled** (PHI-base holds 1,013 effector-labelled proteins, 165 of Pezizomycotina pathogens; the six genomes hold three of them as copies). So measurement 4 on these genomes can state a rate for the reference proteins in general and cannot compare with 8 to 16 %. At a looser definition (a gene whose best positive hit is an effector claim at 60 % identity and 80 % coverage, an ortholog of an effector) the six genomes hold 55 effector-labelled genes, at 40 % 157: that measures whether the orthologs of effectors are secreted, which is not the same claim, and the harness does not do it.

**The pilot.** Run **`GCF_000002655.1` (*A. fumigatus* Af293) first**: the smallest genome (9,823 proteins, 8 sequences), the one section 9 was checked on, and 165 reference proteins (162 in the animal partition), so its timing is the lowest of the six and its measurement 4 is the first one that reaches 30 assessed proteins. Its record (`<root>/campaign/GCF_000002655.1.steps.tsv`) gives the minutes of steps 12 to 20, from which the other five are scaled, before the other five start.

```bash
G=/data/funsuite/calibration/genomes; O=/data/funsuite/calibration/runs
python tests/benchmark/calibration_campaign.py $G/GCF_000002655.1 $O 12 --tax-id 330879 --genome-wide    # the pilot: A. fumigatus Af293
python tests/benchmark/calibration_campaign.py $G/GCF_000011425.1 $O 12 --tax-id 227321 --genome-wide    # A. nidulans FGSC A4
python tests/benchmark/calibration_campaign.py $G/GCF_000149615.1 $O 12 --tax-id 341663 --genome-wide    # A. terreus NIH2624
python tests/benchmark/calibration_campaign.py $G/$PRUB $O 12 --tax-id $PRUB_TAXON --genome-wide          # P. rubens (PRUB and PRUB_TAXON as in section 4)
python tests/benchmark/calibration_campaign.py $G/GCF_000240135.3 $O 12 --tax-id 229533 --genome-wide    # F. graminearum PH-1
python tests/benchmark/calibration_campaign.py $G/GCF_000143535.2 $O 12 --tax-id 332648 --genome-wide    # B. cinerea B05.10
```

On a genome whose section 4 command has already finished, the same command with `--genome-wide` added runs steps 00 to 10 again from the caches (minutes) and then the genome-wide steps. `--no-holdout --genome-wide` makes the production and the genome-wide trees alone (the hold-outs are for the other calibrations). With Phobius installed on the host, `--genome-wide-no-deeptmhmm2` leaves DeepTMHMM2 out of the genome-wide run. `--dry-run --genome-wide` prints the twenty steps.

**To read the result** (on the Mac, after the copy-back of section 7; each tree is the folder of one genome and one host context, in the layout it came from):

```bash
R=~/funsuite-calibration/runs/readings
# measurement 4 from the `both` readings (the PHI-base reference proteins do not depend on a track's classifiers; the pool is by host context), 3 strata a genome and pooled
python tests/benchmark/virulence_calibration.py m4 $(for s in GCF_000011425.1 GCF_000149615.1 GCF_000226395.1 GCF_000240135.3 GCF_000143535.2 GCF_000002655.1; do echo --tree $R/both/$s; done)
# measurement 5 from every host context: candidates per megabase of each genome (the length is the report's) and pooled, by context
python tests/benchmark/virulence_calibration.py m5 $(for c in both animal plant unknown; do for s in GCF_000011425.1 GCF_000149615.1 GCF_000226395.1 GCF_000240135.3 GCF_000143535.2 GCF_000002655.1; do echo --tree $R/$c/$s; done; done)
# add --write-record to either to write src/funsuite_bgc_np/resources/virulence/<record> (then list it in policies.P19.release_gate.measurements)
```

Both commands refuse a tree annotated over the genes of the BGCs alone (naming `--every-gene`), a missing file (naming the three to copy back), and, for measurement 4, a tree where no gene could be `classical`.

## 3. The modes and how they are kept side by side

| Mode | What it is | Where |
| --- | --- | --- |
| production | the tools run; nothing is left out of the references | `<root>/production/<sample>/` |
| leave-own-species-out | `funsuite bgc-annotate --holdout species --reference-search-depth all` on a **copy** of the production tree: the hits to references of the genome's own record, strain and species (taxon relations R0 to R2) and every hit at 95 % identity or more are left out of the four databases, the KnownClusterBlast rows of those relations too | `<root>/holdout-species/<sample>/` |
| leave-own-genus-out | the same with `--holdout genus` (R0 to R3) | `<root>/holdout-genus/<sample>/` |
| genome-wide (`--genome-wide`, section 2) | a **copy** of the production tree whose report is written again with every gene (`funsuite consolidate --every-gene`) and annotated over all of them, under four host contexts one after the other, for virulence measurements 4 and 5 | `<root>/genome-wide/<sample>/`, the files the measurements read in `<root>/readings/<host context>/<sample>/` |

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

For virulence measurements 4 and 5 add `--genome-wide` to each command and start with *A. fumigatus* (section 2). The six can run one after the other or side by side (two or three at a time, each in its own `tmux` window, 12 to 16 CPUs each: one f-BGM run does not use 48). `--dry-run` prints the steps and runs nothing; `--no-holdout` stops after production; `--antismash-profile comprehensive` and `--no-deeptmhmm2` are the two cost levers (section 5).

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
| 11 to 20 genome-wide (`--genome-wide`) | the copy and the consolidation: minutes; BGC Annotate over every gene under `both`: **about 10 to 30 h at 12 CPUs**; each other host context: minutes | section 2 (each annotator's cost, measured or scaled, and what is not measured: the host's InterProScan, DeepTMHMM2 and DeepLoc speeds) |

**Memory:** antiSMASH `full` peaked at 5.8 GB on the Mac; one DeepTMHMM2 task asks for 8 GiB and the pre-flight refuses a host below 15,360 MiB ([`../linux_host.md`](../linux_host.md) section 4.6); three runs side by side stay well inside the host's 503 GiB, but it is shared.

**Disk with `--genome-wide`:** add about 2 to 4 GB for the tree and 0.3 GB for the readings of the four host contexts a genome (section 2): give the campaign 80 GB. **Without it:** the three trees of a genome are copies of one another, so a genome takes about **5 to 6 GB and the six about 35 GB** (estimate: the whole-genome tree of *R. edulis*, which ran antiSMASH, f-BGM, FunBGCeX, icsBGC and starfish and BiG-SCAPE, is 2.5 GB, 1.1 GB of it icsBGC, which the profile does not run; the three copies of about 1.5 to 2 GB; not measured with this profile). Give the run 60 GB.

## 6. How to see that it finished

Each run prints `DONE <sample>: 12 steps` (22 with `--genome-wide`) and exits 0; a failure prints `FAILED <sample> <step> (exit N): <the command>` and the path of that step's log, and exits 1. Run the same command again to continue: finished work is kept (BGC Mining reuses a completed tool output, BGC Annotate its cache, a hold-out tree that exists is not copied over). The record of every run is one line a step:

```bash
column -t -s$'\t' $O/campaign/GCF_000011425.1.steps.tsv     # sample, step, status (ok, failed, skipped), exit status, minutes, UTC start, command
```

Twelve lines (22 with `--genome-wide`; `ok`, except the copies and `00-derive-input`, which are `ok` or `skipped`) mean the commands ended; the line of `00-derive-input` says whether the genome is read as published or a copy of its GenBank file (with its drop record and the sha256 of both files) is what `01-bgc-mining` was given. To read the results as well (each hold-out tree should say `search_depth` 0, `queries possibly depleted` 0 and `exact` True; production has no depth and no tally):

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

All three trees of every genome (the genome-wide tree stays on the host: **what a genome-wide run needs copied back is `<root>/readings/`**, three files for each host context and genome, section 2), the record and, for *B. cinerea* and *P. rubens*, the copy of the input with its drop record (`<root>/input/<sample>/`); `z_work/` must come with the trees (it holds f-BGM's per-contig scores and the hold-out's cache; **do not run `funsuite export --clean-work` or `funsuite results clean-work` on these trees**). From the Mac:

```bash
rsync -a --info=progress2 <user>@<host>:/data/funsuite/calibration/runs/ ~/funsuite-calibration/runs/
```

For virulence measurements 4 and 5 alone, the readings are all that is needed, about 0.3 GB a genome (`-z` for the transfer):

```bash
rsync -az --info=progress2 <user>@<host>:/data/funsuite/calibration/runs/readings/ ~/funsuite-calibration/runs/readings/
rsync -a <user>@<host>:/data/funsuite/calibration/runs/campaign/ ~/funsuite-calibration/runs/campaign/    # the record: the minutes of every step, to scale the other genomes from the pilot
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
| Virulence measurements 4 and 5 | `exports/fungi_bgc_annotated_genes.tsv`, `evidence/phibase.tsv` and `bgc_annotate.json` (the scope, the genome's length, the host context and the tool runs) of a tree annotated over every gene | `<root>/readings/<host context>/<sample>/d_step2_bgc_annotate/...` (section 2) |

**One maintainer script still reads layout 1.** `tests/benchmark/curated_holdout_af293.py` opens `bgc_annotate/...`, `consolidated/...` and `chemical_structure/...` by those names, which a fresh tree does not have: it finds the files through `funsuite_bgc_np.results_layout.ResultsLayout(tree).locate(...)` or is given the layout-2 paths before it is used on these trees. `virulence_calibration.py m4` / `m5` read a tree through `ResultsLayout` (either layout, or the three files of a reading in the layout of the tree they came from).

## 9. What the runner was checked on

On 2026-12-02, on a Mac at 3 CPUs, never on a genome. **The whole runner** (eleven steps, the real tools) ran on a 42.5 kb cut of *A. fumigatus* Af293 chromosome 6 with the gliotoxin cluster and 16 genes (`--tax-id 330879`): the pre-flight 0.3 min, BGC Mining 4.6 min (antiSMASH `full` found 1 region, FunBGCeX 2 clusters, f-BGM scored the 16 proteins and called none, so `genome_mining_tmp_result/<run id>/<contig>.csv` was written all the same), BGC Annotate 39.5 min (InterProScan runs in emulated container images on a Mac and is nearly all of it), Chemical Structure and the join seconds, the two copies and the two re-reads under a minute (the species hold-out left out 63 of 748 hits, the genus hold-out 276, 7 queries possibly depleted in both: the re-read of production's tables). A second run of the same command over the same output root ran every command again and finished in under a minute (BGC Mining and BGC Annotate answered from what they had kept; the three trees were not copied again). That cut routes to `REVIEW` in Chemical Structure (its antiSMASH region reaches the end of the sequence), so **the predictors were checked on a second cut**: 84 kb of the same chromosome with the fumiquinazoline cluster and 25 kb flanks, `bgc-mining` then `chemical-structure --skip-bgc-map` in the RAIChU environment (route `A_ASSEMBLE`, PARAS called anthranilic acid at a vote fraction of 0.915, RAIChU drew a structure) and `curated-join --skip-reassembly` (3 rows of `curated_vs_predicted.tsv`).

**The derived inputs** were checked on the unmodified RefSeq files of both genomes (2026-12-02). `derive_antismash_input.py` leaves out 706 of the 13,703 CDS features of *B. cinerea* (555 locations, no gene lost) and 84 of the 12,791 of *P. rubens* (84 genes lost) in 1.4 and 1.7 s; each copy is exactly the input's lines without the left-out blocks (a subsequence of the input), and its CDS features (location, locus tag, protein accession, translation), its other features and its sequences are those of the copies the resistance calibration gave antiSMASH (compared feature by feature; the bytes differ because those copies were written again by Biopython). antiSMASH 8.0.4's own GenBank parsing (`Record.from_genbank`) refused a 26 kb cut of the published *B. cinerea* chromosome around BCIN_01g00450 and a 16 kb cut of the published *P. rubens* record NW_003020110.1 around Pc21g00390 with the two messages of the table above and accepted the same cuts as copies; `funsuite bgc-mining --tools antismash --antismash-annotation-profile minimal --no-consolidate` ran on each copy in 6 s at 3 CPUs and stopped in 6 s on each published cut with the plain message of [`../bgc_mining.md`](../bgc_mining.md). The runner's `00-derive-input` step ran on both real files (1.4 and 1.6 s, then 0.1 s for the kept copy). **Not done:** a whole copy made by this version of the script was not given to antiSMASH (the resistance calibration's copies, the same CDS features, were), and the rest of the runner ran on a stand-in program only.

**The exact hold-out** was checked on the kept tree of that run (copies of it, `bgc-annotate --annotators reference_homology`, 3 CPUs): at depth 25 the species hold-out leaves out 63 of 748 hits and 7 of 16 queries are possibly depleted (the genus hold-out 276 and 7); at `--reference-search-depth all` the species hold-out leaves out 97 of 1,844 hits, the genus hold-out 645, and no query is possibly depleted (`exact` true; also at 100 and 250 for the species hold-out and at 100 for the genus one), each in 13.5 to 14.2 s against 2 s for a re-read. The rows of a hold-out of one taxon (*A. fumigatus*, `--exclude-reference-taxon 746128`, which depends on the reference alone) were compared with DIAMOND's own search at 25 of each database **built without the references the hold-out removes**: the same reference sets in 42 of the 44 (database, query) tables at `all` (the other two differ by one hit near the 25th place, 365 against 364 bits and 56.6 against 51.6 bits, which DIAMOND's own selection reports differently in the smaller database) and in 26 of 44 at depth 25 (the 18 others had lost 1 to 3 references).

**The genome-wide tree** (steps 11 to 20, section 2) was checked on 2026-12-03 on a Mac at 3 CPUs, on copies of the kept trees of the 42.5 kb and 84 kb cuts above, never on a genome. *Switch off:* the report of this version and the report of the previous one, written by `funsuite consolidate` on two copies of the kept 84 kb tree, are the same in `bgc_mining.json` (without its time stamp and code stamp), `.tsv`, `.gff3`, `.gbk` and the MIBiG summary (byte for byte), and BGC Annotate (`phibase,merops,effector_predict,funvfpred`, `--host-context both`) wrote the same `bgc_annotate.json` (without its times), evidence tables, exports and cache manifests (the cache keys) with the previous version's code and with this one's. *Switch on:* with `--only c_step1_bgc_mining/tools/funbgcex` (one BGC of 5 genes in the 27 genes of the cut) the report differs by `genes_outside_bgcs` (22 genes) and `metadata.every_gene` (`sequences` 1, `length_bp` 83,995, `genes` 27) and one GFF3 `CDS` line a gene outside; BGC Annotate annotated the 27 genes (the 5 of the BGC with the annotation they had) in 49 s for the 5 and 143 s for the 27 (FunVFPred is nearly all of it), and `metadata.scope` said so. *The contexts:* in the order `both`, `animal`, `plant`, `unknown` the same tree took 188, 4, 11 and 6 s, FunVFPred ran once (`animal` read its kept answers), EffectorP ran under `both` and `plant`; in the order `both`, `plant`, `animal`, `unknown` it took 143, 3, 146 and 5 s and FunVFPred ran twice. *The runner:* steps 11 to 20 ran for real through `run_plan` on the kept production tree of the 84 kb cut (the four annotators that need no container in place of the seven, the other commands as they are): ten steps, 3.2 min, the readings of the four contexts kept apart (`readings/<context>/AF293_fmq/`, each report naming its context). *The measurements:* `m5` read the four readings (the loads differed: 23, 16, 14 and 11 candidates of 27 genes under `both`, `animal`, `plant`, `unknown`) and `m4` refused the tree (no SignalP, DeepLoc or transmembrane source: it has no InterProScan run). At the scale of a genome: the consolidation of the whole *A. fumigatus* record with `--every-gene` and no tool output took 5.3 s and 0.4 GB (9,823 genes recorded, `bgc_mining.json` 6.2 MB, GenBank 52 MB), and BGC Annotate over them with `context_ingest` alone 6.1 s and 0.5 GB (`bgc_annotate.json` 16.5 MB, gene table 2.7 MB, GFF3 11.5 MB); the six proteomes searched against PHI-base took 25 to 31 s each (the denominators).

**Not checked:** InterProScan's native route (a Linux host's), native MEME inside antiSMASH, a sequence set of tens of contigs, the size of the trees, **a genome-wide InterProScan, DeepTMHMM2, SignalP 6 or DeepLoc 2.1 run (the secretion class, hence measurement 4, was never made on a tree here)**, a tree with a BGC and genes outside it through the runner's own step 12 (the `--only` check above made them by hand), and every time in section 5 (they are scaled from single-step measurements). The runner's own behaviour (order, the stop at the first failure, a run again, the copy kept, the record) is unit-tested with a stand-in program (`tests/test_calibration_campaign.py`), and the same test checks that every option the runner passes is one `funsuite` parses.
