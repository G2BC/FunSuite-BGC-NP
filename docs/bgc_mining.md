# Step 1 — BGC Mining

## 1. Overview & Architecture

BGC Mining is the foundational stage of **FunSuite-BGC-NP**. Its goal is to take raw fungal genomic assemblies (GenBank or FASTA + GFF3) and produce a high-confidence, comprehensive, non-redundant, and deeply annotated database of Biosynthetic Gene Clusters (BGCs).

BGC Mining integrates two complementary pillars:
1. **BGC Identification**: Detecting candidate biosynthetic gene cluster loci across whole-genome assemblies using 6 diverse computational engines (plus the optional CoreFinder), cross-referencing against the MIBiG database, and clustering into BiG-SCAPE 2 Gene Cluster Families (GCFs).
2. **BGC Annotation & Consolidation**: Consolidating multi-tool predictions with the FunSuite interval consensus engine, optional classification of core vs. tailoring gene roles via post-consolidation CoreFinder transformer token classification, standardizing chemical classes, and serving results in the interactive FungiBGC-View visualizer.

```
   Raw Genomic Assembly (.gbff / .gbk OR .fasta + .gff3)
                          │
         ┌────────────────┴────────────────┐
         ▼                                 ▼
   [Identification: 6 Mining Tools]  [Pre-Consolidation Homology & Clustering]
   • antiSMASH 8                     • MIBiG DIAMOND search (KnownClusterBlast scoring)
   • f-BGM (Deep Learning)           • BiG-SCAPE 2 (GCF Family Clustering)
   • FunBGCeX (Curated DB)
   • CASSIS (Promoter Motifs, upstream cassis.pl per anchor gene)
   • icsbgc (Isocyanide Synthases, upstream cassis.pl per PF05141 anchor)
   • starfish (candidate Starship captains, one genome; no element boundaries)
         │
         ▼
   [Annotation & Consolidation (FunSuite Consensus Merger)]
   • Reciprocal overlap interval clustering
   • Agreement tier classification (High / Medium / Low)
   • Distance to the nearest starfish candidate captain (no Starship linking)
   • Synthesis of consensus classes & full gene catalog
         │
         ▼
   [Optional Annotation: Post-Consolidation CoreFinder]
   • ESM-2 + RoBERTa token classification across consolidated BGCs (off by default)
   • Biosynthetic core vs. tailoring enzyme assignment
         │
         ▼
   [Outputs & Visualization]
   • fungi_bgc_consolidated.json / .tsv / .gff3 / .gbk
   • Regional cluster GenBank records (clusters/*.gbk)
   • Interactive FungiBGC-View Web Visualizer (funsuite view)
```

---

## 2. Tool Roster & Execution Roles

FunSuite strictly organizes BGC Mining into **Identification (Candidate Detection)** and **Annotation & Consolidation**:

### 2.1 Initial BGC Mining Tools (Candidate Cluster Detection)
InterProScan and SMIPS are no BGC Mining tools since decision 41 (T316, §2.1.2): BGC Annotate runs them on the proteins of the
consolidated BGCs, and SMIPS adds no BGC to the consolidation. These 6 tools identify candidate biosynthetic gene clusters directly
from whole-genome assemblies:

| Tool | Detection Method | Typical Signatures |
| --- | --- | --- |
| **antiSMASH 8** | Profile HMMs, rule-based heuristics & ClusterBlast | PKS, NRPS, Terpene, RiPP, Hybrid clusters |
| **f-BGM** | Upstream `f-bgm.py` (clone `1d5430b`, Figshare models md5-verified at setup): deep learning (f-DLC CNN & f-ESM2 transformer embeddings); `--cpus` (default: every available CPU, T100) feeds `--n_thread_hmmer` / `--n_thread_augustus` and torch's thread pools; only the newest `prediction_result/<unix time>/putative_BGC.csv` is read, with a strict header check (`method = upstream:f-bgm@<commit>` from `fbgm_manifest.json`); `fbgm/putative_BGC.csv` and `fbgm/putative_BGC_detail` are relative links to that run, so a copied or moved tree keeps them (T138) | Novel / atypical fungal BGCs beyond standard HMMs |
| **FunBGCeX** | Curated fungal BGC database & tailored HMMs | Characterized fungal secondary metabolite clusters |
| **CASSIS** | Upstream `cassis.pl` (MEME/FIMO promoter-motif islands around an anchor gene), run once per anchor gene (given IDs or an anchors file; standalone `funsuite cassis --anchors-from-smips` also reads the anchors a standalone `funsuite smips` run listed) from `results/<sample>/cassis/` with MEME Suite 4.11.2, the one MEME of every CASSIS run (T257, decision 35), and the perl of `funsuite-cassis` (`FUNSUITE_CASSIS_ENV`); borders come only from its output, read by the consolidation parser into `cassis_boundaries` and `cassis_boundary_evidence` (T33, T259); opt-in, its anchors are the ones you give (`cassis.anchors_from_smips` stays `false` since decision 41: SMIPS no longer runs in BGC Mining), and an anchor that is an antiSMASH core gene of a `--cassis` run is skipped, recorded with its reason (CASSIS once per anchor gene, T260, below); an ICS anchor it runs is not run again by icsbgc (T321, below); the former k-mer/substring heuristic was removed | Co-regulated promoter binding-site islands |
| **icsbgc** | PyHMMER `PF05141` anchor-gene scan (upstream Fungal_ICSBGCs step 1), then the upstream `cassis.pl` once per anchor with upstream's cut-offs (`--meme 1.0e+005 --fimo 0.00006 --frequency 14 --gap-length 2`, steps 2–3, T36) in `results/<sample>/icsbgc/boundaries/`; the borders are the first row of each `<anchor>_all_predictions.csv`, as upstream's `CassisToClusters.py` reads them (`boundary_method = upstream:cassis@<commit>`). An anchor that is an antiSMASH core gene of the sample's `--cassis` run (antiSMASH's `isocyanide` / `isocyanide-nrp` rules anchor ICS–TauD fusions and ICS–NRPS genes) is not given to `cassis.pl` and takes antiSMASH's CASSIS borders (`boundary_method = upstream:antismash-cassis@<version>`), a recorded deviation from Fungal_ICSBGCs (T260, below). An anchor the sample's standalone CASSIS run already gave to `cassis.pl` with the same cut-offs is not run again: its locus is read from that run's table by the same first-row rule (T321, below). `--skip-cassis`, an anchor absent from the `cassis.pl` annotation, an empty prediction or borders on two contigs leave a single-gene locus with `boundary_method = not_computed` and the reason in `boundary_note`; the former MEME/FIMO re-implementation and synteny heuristic were removed (T19) | PF05141 isocyanide synthase clusters (xanthocillin-type ICS BGCs) |
| **Starfish** | Upstream starfish toolkit (`egluckthaler::starfish` 1.1.0: the linux-64 package, or on macOS its recipe replayed on the same commit by `workflow/envs/starfish_toolkit_macos.yaml`), **single-genome scope** (T30): FunSuite formats the one genome (genomeID = sample name without non-alphanumerics, `_` separator, `mRNA` GFF3 of the gene models, ID maps in `input/`) and runs `starfish annotate → consolidate → sketch` plus the tutorial's captain-family `hmmsearch` from `results/<sample>/starfish/`, each with `check=True`; because `bin/starfish` drops its subcommands' exit status, every step must also print its `done` line and leave its outputs (the one exception: when MetaEuk predicts no YR-like gene at all, upstream `annotate` dies at its `hmmsearch` on the empty FASTA, which the wrapper records as `candidate_captains: 0` with a `warnings` entry, not as a failure). `funsuite_starfish_run.json` (written last) records `scope: single-genome`, every argv and the tool versions. `insert`/`flank`/`summarize` need other genomes and never run (§4.3). Run for real on Af293 in a linux/amd64 container (fixture `tests/fixtures/starfish/`). The toolkit lives in the helper env `workflow/envs/starfish_toolkit.yaml`, which `FUNSUITE_STARFISH_ENV` names for the CLI, the web runner and the `starfish_mining` rule (T79). The parser (T31) returns one candidate-captain record per `tyr` row of the `sketch` BED; consolidation copies them into the report's `starfish_captains` and gives each BGC its `nearest_captain` (§4.3, T77) | Candidate Starship captains (YR genes), their captain family and `sketch` neighbourhoods; **no element boundaries** |

#### antiSMASH: the `full` profile, every analysis toggle that serves fungal genomes (T258, decision 35; T379, decision 43)

`funsuite antismash`, `funsuite bgc-mining`, the Snakemake rule `antismash_mining` and a web job run
antiSMASH 8.0.4 with the annotation profile `full` by default (`TOOL_DEFAULTS["antismash"]`,
`antismash.annotation_profile`, `--annotation-profile` / `--antismash-annotation-profile`): every
analysis toggle antiSMASH 8.0.4 has, each one verified against `antismash --help-showall` of the
locked release (T258), but the three whose models or data serve bacterial genomes only
(`--cb-subclusters`, `--rre`, `--tfbs`: T379, decision 43, which amends decision 35; the user's
words: "drop --tfbs from full and other options that are only related to bacteria"), written in the
order of decision 35 (`mining.ANTISMASH_FULL_PROFILE_TOGGLES`, `mining.antismash_profile_flags`;
`mining.ANTISMASH_ANALYSIS_TOGGLES` keeps all 13 and `mining.ANTISMASH_BACTERIAL_ONLY_TOGGLES` the
three left out):

```
--cb-general --cb-knownclusters --cc-mibig --asf --clusterhmmer --fullhmmer --tigrfam --pfam2go
--smcog-trees --cassis --hmmdetection-strictness relaxed
--executable-paths meme=<FUNSUITE_MEME_DIR>/meme,fimo=<FUNSUITE_MEME_DIR>/fimo
```

**What each toggle runs on (T379).** Read on 2026-10-21 in the antiSMASH 8.0.4 package of
`funsuite-antismash` (paths relative to its `lib/python3.11/site-packages/antismash/`) and in the
database tree `funsuite setup` downloads (`<databases>`, `mining.antismash_database_dir()`). "Af293"
is the two 13-toggle runs of T258 and T260 (`--taxon fungi`, chromosomes 6 and 5, 6 and 9 regions).
An option is left out only when its models or data serve bacterial genomes only; an option that also
serves fungal genomes, or whose scope could not be read, stays (no option was unclear).

| Option | What it runs on (source) | Scope | In `full` |
| --- | --- | --- | --- |
| `--cb-general` | antiSMASH's ClusterBlast database of predicted regions (`modules/clusterblast/__init__.py:31`; `<databases>/clusterblast/clusters.txt`: 190,990 regions of NCBI genomes, 1,450 of them Aspergillus regions, with Saccharomyces, Schizosaccharomyces and other fungi). On Af293 the top hit of every one of the 15 regions is an Aspergillus genome | fungal too | yes |
| `--cb-subclusters` | one reference set shipped in the package, `modules/clusterblast/data/sub/clusters.txt` (`modules/clusterblast/sub.py:33`): 126 "subclusters responsible for synthesising precursors" (`__init__.py:37`) of 67 GenBank records. 51 records are MIBiG 4.0 entries by their proteins, all bacterial (Streptomyces, Amycolatopsis, Micromonospora, Actinomadura, Actinoplanes, Nonomuraea, Saccharopolyspora, Actinosynnema, Aeromicrobium, Salinispora, Nostoc, Cylindrospermopsis, Pseudomonas, Bacillus); NCBI names 15 of the other 16 as Streptomyces, Nocardia, Lentzea, Amycolatopsis, Salinispora, Bacillus and Photorhabdus records, and the 16th, GY241466, is the patent sequence of the everninomicin cluster (Micromonospora carbonacea in MIBiG). None is fungal. No subcluster ranked for any Af293 region | bacterial only | **left out** |
| `--cb-knownclusters` | MIBiG 4.0 (`modules/clusterblast/__init__.py:44`; `<databases>/knownclusterblast/4.0/`), fungal entries included; Af293 regions rank fumiquinazoline (BGC0000355) and pyripyropene (BGC0000129) | fungal too | yes |
| `--cc-mibig` | MIBiG 4.0 (`modules/cluster_compare/__init__.py:32`; `<databases>/clustercompare/mibig/4.0/data.json`), fungal entries included | fungal too | yes |
| `--asf` | 9 HMMER2 profiles of type I PKS domains (KS, AT, ACP, DH, ER, KR), the thioesterase and P450 (`modules/active_site_finder/__init__.py:88`, `analysis.py:25`, `data/*.hmm2`): domains fungal PKSs and NRPSs carry; 9 and 11 checked domains on Af293, and Chemical Structure's routing evidence reads them | fungal too | yes |
| `--clusterhmmer`, `--fullhmmer` | Pfam-A (`detection/cluster_hmmer/__init__.py:27`, `detection/full_hmmer/__init__.py:27`), every domain of life | fungal too | yes |
| `--tigrfam` | TIGRFAMs (`detection/tigrfam/__init__.py:29`; `<databases>/tigrfam/TIGRFam.hmm`, 4,488 models). A library built for prokaryotic genome annotation, but 43 descriptions name eukaryotic, fungal or yeast families and many models are domain families; 16 hits on each Af293 chromosome (6 amino acid adenylation domains, a thioester reductase domain, an EasF-family methyltransferase, a squalene cyclase ...) | fungal too | yes |
| `--pfam2go` | the Pfam-to-GO mapping InterPro2GO gives (`modules/pfam2go/__init__.py:21`, `data/pfam2go.txt`), every domain of life | fungal too | yes |
| `--rre` | RREFinder's precision mode (`modules/rrefinder/__init__.py:49`) with 28 profile HMMs, `data/RREFam.hmm` (`:108`), each the RiPP recognition element of a bacterial RiPP class (lanthipeptide LanB, lasso peptide, sacti-, thio-, cyanobactin, bottromycin, mycofactocin, ranthipeptide, proteusin ...; the module's docstring, `:4-8`: "found in roughly half of all bacterial RiPP classes"). It scans the genes of every RiPP protocluster (`rrefinder.py:159`), the `fungal-RiPP` rule's too (`detection/hmm_detection/cluster_rules/strict.txt:504`), with these bacterial models only. No Af293 region is a RiPP | bacterial only | **left out** |
| `--smcog-trees` | 301 smCOG reference alignments (`modules/smcog_trees/__init__.py:75`, `data/smcog*_muscle.fasta`, 25,120 sequences), fungal proteins among them (at least 68 of A. fumigatus A1163 and A. nidulans FGSC A4, in 39 alignments: GliA, Fum15, P450s ...); 28 and 25 trees on Af293 | fungal too | yes |
| `--tfbs` | `modules/tfbs_finder/data/PWMs.json` (`PWM_PATH`, `tfbs_finder.py:32`; `run_on_record` passes no taxon, `__init__.py:125`): 50 position weight matrices with 24 species strings, every one a bacterium's (16 Streptomyces coelicolor, 6 E. coli K-12, then Pseudomonas, Mycobacterium, Caulobacter, Geobacter, Bacillus, Vibrio ...). 209 and 241 matches on Af293, in 0.64 and 0.86 s | bacterial only | **left out** |
| `--cassis` | promoter motifs around every antiSMASH core gene, MEME and FIMO (`detection/cassis/__init__.py:94`); refused for any taxon but fungi (`:110`) | fungal only | yes |

The profile's other option, `--hmmdetection-strictness relaxed`, sets antiSMASH's detection rules,
bacterial and fungal ones; with `--taxon fungi` the fungal cutoff and neighbourhood multipliers apply
(`detection/hmm_detection/__init__.py:90`). It stays.

- **`--taxon fungi` turns no toggle off.** antiSMASH runs a module when its `is_enabled(options)`
  says so (`main.py:269`), and among the 13 modules only CASSIS reads the taxon, to refuse any other
  (`detection/cassis/__init__.py:110`); elsewhere the taxon sets the detection multipliers above and
  refuses a gene finder (`support/genefinding/__init__.py:68`). So no option of the old `full` was a
  no-op under `--taxon fungi`: both Af293 JSONs hold `antismash.modules.rrefinder`,
  `antismash.modules.tfbs_finder` and a ClusterBlast `subcluster` result. Two of the three left out
  found nothing there (`--rre` had no RiPP gene to scan, SubClusterBlast ranked nothing) and the third
  wrote bacterial regulators' matches.
- **Setup is unchanged.** The three read data shipped inside the antiSMASH package (`RREFam.hmm`,
  `data/sub/`, `PWMs.json`), not the database tree, so `funsuite setup` downloaded nothing for them
  alone: `download-antismash-databases` fetches the same tree, which the remaining toggles read
  (`mining.REQUIRED_ANTISMASH_DATABASES` is unchanged). Setup's `antismash --check-prereqs` runs with
  the options of a default run, now without the three; every module but CASSIS checks its
  prerequisites whatever the toggles, so the check covers what it covered.
- **Existing outputs are kept; only new samples change.** BGC Mining reuses a completed antiSMASH
  directory whatever options it ran with (`mining.is_antismash_complete`), and the Snakemake rule's
  params (`antismash.annotation_profile`) still say `full`, so a sample run before T379 keeps its
  13-toggle output, and BGC Annotate reads it as before (TFBS hits counted, not ingested, T370). A new
  sample, or one whose `antismash/` directory is removed, runs the 10 toggles: its JSON has no
  `rrefinder` or `tfbs_finder` module (the harvest summary lists them `absent`) and no `subcluster`
  result, its GenBank files no TFBS `misc_feature` and its HTML no TFBS panel.

| Profile | Toggles | MEME needed |
| --- | --- | --- |
| `full` (default) | the 10 above | yes: MEME 4.11.2 for `--cassis` |
| `comprehensive` | 8: `--clusterhmmer` (`--fullhmmer` in its place with `--fullhmmer`), `--asf`, `--cb-knownclusters`, `--cb-general`, `--pfam2go`, `--smcog-trees`, `--tigrfam`, `--cc-mibig` (the default before T258, without `--cb-subclusters` since T387) | no |
| `standard` | 7: `comprehensive` without `--cb-general` | no |
| `minimal` | none (`--fullhmmer` with `--fullhmmer`) | no |

- **No profile passes a bacterial-only toggle (T387, decision 44).** Decision 43 named `full`; the
  user extended its rule to every profile on 2026-10-21 (decision 44, which amends decision 35 again;
  the card recommended keeping the older profiles as FunSuite ran them before T258). Of the three,
  the older profiles passed only `--cb-subclusters` (never `--rre` or `--tfbs`), so `comprehensive`
  went from 9 toggles to 8 and `standard` from 8 to 7; `full` (10) and `minimal` (0) are unchanged.
  The `subclusters` switch of `mining.antismash_profile_flags` and `mining.run_antismash`, which no
  CLI flag, config key or web field ever set, then changed nothing in any profile and was removed. A
  completed antiSMASH output is reused whatever options it ran with (`mining.is_antismash_complete`),
  so a `comprehensive` or `standard` output made before T387 keeps its SubClusterBlast results (and
  BGC Annotate still reads them, `subclusterblast:` rows); only new samples, or a sample whose
  `antismash/` directory is removed, run without it.
- **Strictness.** Every profile passes `--hmmdetection-strictness relaxed`, antiSMASH's own default,
  written explicitly so that the command and the run log say it; detection is the one a run without
  the option makes.
- **`--clusterhmmer` with `--fullhmmer`.** antiSMASH 8.0.4 accepts both (it has no check against the
  pair, and the measured run below completed with both, `cluster_hmmer` and `full_hmmer` each in the
  JSON): the cluster-limited and the whole-genome Pfam scan each write their own results, so a region
  GenBank carries about twice the `PFAM_domain` features. The switches of the older profiles still subtract their toggle from
  `full` (`--no-clusterblast` leaves out `--cb-general`, `--no-smcog-trees` `--smcog-trees`);
  `--fullhmmer` changes nothing in `full`. `--cassis` has no switch, and neither has a bacterial-only
  toggle, which no profile passes.
- **MEME.** antiSMASH's CASSIS runs the one MEME Suite 4.11.2 (T257, the section below), passed as
  `--executable-paths meme=<bin>/meme,fimo=<bin>/fimo` with the `bin/` of `FUNSUITE_MEME_DIR` (else
  the `meme` / `fimo` on `PATH`; `funsuite bgc-mining --cassis-meme-bin-dir` sets it for the run).
  antiSMASH reads the option as `<name>=<path>` pairs separated by commas
  (`antismash/config/executables.py`, `get_executable_paths`), merges them into its own executable
  table and starts every `meme` and `fimo` of its CASSIS through that table
  (`antismash/common/subprocessing/base.py`, `execute`); every other program stays the one on the
  antiSMASH env's `PATH`. A path holding `,` or `=` cannot be written that way and is refused.
- **Pre-flight.** `check_tool_health("antismash", annotation_profile=...)` verifies the MEME Suite with
  the rule `cassis.pl` is held to (`cassis.meme_suite_version_problems`: `meme -version` exactly
  4.11.2, FIMO in [4.11.2, 5)) for a profile that runs CASSIS, and records and prints the versions
  (`✓ antismash: ready (meme 4.11.2, fimo 4.11.2)`); `comprehensive`, `standard` and `minimal` need no
  MEME. `funsuite antismash` / `bgc-mining` check the profile of their flag, the Snakemake `onstart`
  gate the `antismash.annotation_profile` of the config, `funsuite setup` (and `--check-only`) and a
  web job the default. `funsuite setup` creates `funsuite-meme` with antiSMASH (`SetupStep.helpers`),
  and its `antismash --check-prereqs` (T137, installation only) runs with the options of a default
  run (`mining.antismash_check_prereqs_options`): `--taxon fungi`, the toggles of `full`, the strictness and
  the `--executable-paths` of the MEME Suite, so antiSMASH checks MEME for its CASSIS as well as every
  database. A MEME that FunSuite's own check refuses is left out of that call (`--cassis` dropped):
  the database downloader cannot repair it, and the health check reports it. Measured on this host
  (writes into the database tree denied by `sandbox-exec`): the full option set with MEME 4.11.2
  answers "All prerequisites satisfied" on the user's database tree (no toggle needs a database
  that is not there), and with the 4.12.0 env "Incompatible MEME version, expected 4.11.2 but found
  4.12.0".
- **Process group.** antiSMASH runs as the leader of its own process group inside the caller's
  session (`run_process` / `run_command` with `new_session=False`, `reporting.process_group_options`),
  not as the leader of a session of its own as every other tool does: its CASSIS starts MEME and FIMO
  through `parallel_execute` (`antismash/common/subprocessing/base.py`), which first calls
  `os.setpgid(0, 0)`, and `setpgid` refuses a session leader. The first `--cassis` run under
  `start_new_session=True` died with `PermissionError: [Errno 1] Operation not permitted` when CASSIS
  started its first MEME. A time limit or a stop still terminates the whole group.
- **Web jobs** record the profile and what it passes in `metadata.parameters.bgc_mining.antismash`:
  `annotation_profile`, `analysis_toggles`, `hmmdetection_strictness` (data dictionary §1.C).

**`comprehensive` against `full`, measured (2026-10-20, T258).** Af293 chromosome 6
(`NC_007199.1`, the demo genome), antiSMASH 8.0.4 of `funsuite-antismash` with the user's database
tree, `--cpus 4`, under Rosetta 2, once with the base code (`comprehensive`) and once with this
code (`full`, MEME 4.11.2 from a scratch build of `meme.yaml`), on a host shared with an InterProScan
run; then `funsuite consolidate`, `chemical-structure`, `chemical-classification --skip-classyfire`
and `bioactivity-properties` on each, the same f-BGM, FunBGCeX and icsbgc outputs in both trees:

- **Regions.** 6 and 6, the same products, protoclusters (category, product, core and extent) and
  candidate clusters. CASSIS widens three of them to the left: region 1 (terpene, anchor
  `AFUA_6G00460`) 102,859-133,698 to 75,194-133,698 (+16 CDS), region 3 (NRPS-like, `AFUA_6G08560`)
  1,993,279-2,056,507 to 1,971,541-2,056,507 (+7 CDS) and region 4 (NRPS + terpene, the gliotoxin
  locus, `AFUA_6G09610`) 2,309,538-2,410,042 to 2,273,973-2,410,042 (+5 CDS); the other three keep
  their borders, their CASSIS predictions lying inside them. No region and no BGC is lost.
- **Per CDS.** Every CDS of the base regions keeps its `gene_kind`, `sec_met_domain` and `NRPS_PKS`
  qualifiers; six core genes list the same `gene_functions` in another order. New in the region
  GenBanks: `subregion` (CASSIS), `promoter` (CASSIS's promoter sequences), `misc_feature` (TFBS
  finder hits, e.g. "TFBS match to CatR, H2O2-responsive repressor": antiSMASH's TFBS finder ships
  bacterial regulator PWMs), and twice the `PFAM_domain` features (`--fullhmmer`). No RiPP region,
  so `--rre` found nothing to scan. New JSON modules: `antismash.detection.cassis`, `full_hmmer`,
  `modules.rrefinder`, `modules.tfbs_finder`. (This is T258's 13-toggle `full`; since T379 a new run
  has neither `--rre` nor `--tfbs`, so neither the TFBS `misc_feature` nor those two modules.)
- **Cost.** 172 s and 5.3 GB peak (process tree) for `comprehensive`; 4,365 s (73 min) and 5.8 GB
  for `full`, of which CASSIS took 3,989 s for its 10 anchor genes (about 6.6 min each with 4 CPUs,
  MEME under Rosetta 2, part of it beside a second job) and the whole-genome Pfam scan 204 s; the
  output grows from 53 to 77 MB.
- **Downstream.** 9 and 9 consolidated BGCs with the same ids, classes, tiers and GCFs; the three
  BGCs over the widened regions (`BGC_001`, `BGC_006`, `BGC_007`) take the new start and 15, 6 and 5
  more genes. Chemical Structure: the same route of every BGC (1 `A_ASSEMBLE`, 3 `A_PARTIAL`,
  4 `B_CLASS`, 1 `REVIEW`), the same SMILES, monomers, hints and analog hits. Chemical
  Classification: the same BGC-MAC call, rule-based, MIBiG and NP-Classifier classes for every BGC;
  only BGC-MAC's class probabilities of the three widened BGCs change (e.g. `BGC_001` Terpene 0.318
  to 0.114, the call staying `Other`). Bioactivity & Properties: the same 9 rows and values.

#### One MEME Suite for every CASSIS run: 4.11.2 (T257, decision 35)

`cassis.pl` (standalone `cassis`, and `icsbgc` around every PF05141 anchor) and antiSMASH's own
`--cassis` (the default profile `full`, T258, above) run the MEME Suite of one environment, `workflow/envs/meme.yaml`
(`funsuite-meme`), whose `bin/` is `FUNSUITE_MEME_DIR` (`cassis.meme_bin_dir` /
`icsbgc.meme_bin_dir`, `--meme-bin-dir`). It pins **MEME 4.11.2** (bioconda build 9: Python 3.11,
Perl 5.32, the libxml2 2.13 of conda-forge; osx-64 `py311pl5321he8cd670_9`, linux-64
`py311pl5321h26e5ae5_9`; no osx-arm64 build, so it runs under Rosetta 2 on Apple silicon) because:

- antiSMASH 8.0.4 accepts no other MEME: `check_prereqs` of `antismash/detection/cassis/__init__.py`
  requires `meme -version` to print exactly `4.11.2` ("later versions of MEME are broken, e.g.
  5.5.2 ignores the `-nmotifs` arg") and FIMO 4.11.2 or later;
- `cassis.pl` reads FIMO's `fimo.txt`, which only FIMO < 5 writes, in the 4.11 header
  (`#pattern name ...`) as well as the 4.12 one (`# motif_id ...`, lines 1527-1544).

The pre-flight of `cassis`, `icsbgc` and, for a profile that runs CASSIS, `antismash` (`check_tool_health`, `funsuite setup --check-only`, every
command, the Snakemake `onstart` gate, the web runner) runs both version commands
(`cassis.meme_suite_versions`) and refuses anything but MEME exactly 4.11.2 with FIMO in
[4.11.2, 5) (`cassis.meme_suite_version_problems`), naming the binary, the version it printed and
the remedy; `--check-only` prints what it verified (`✓ cassis: ready (meme 4.11.2, fimo 4.11.2)`)
and the run manifest records both (`tool_version.meme`, `tool_version.fimo`). antiSMASH's own
`check_prereqs`, run against the new env, returns no problem (against the 4.12.0 env:
"Incompatible MEME version, expected 4.11.2 but found 4.12.0").

**4.11.2 against 4.12.0, measured (2026-10-20, T257).** The same inputs, `cassis.pl` clone
`aacb854`, the perl of `funsuite-cassis`, upstream defaults and `--cpus 3`, once with the 4.12.0
env (the base code) and once with a scratch build of this spec (the branch code), on Af293:

- `funsuite cassis` on chromosome 6 (`NC_007199.1`) for the six anchors of the 2026-09-30 demo
  (`AFUA_6G03480`, `AFUA_6G07240`, `AFUA_6G08560`, `AFUA_6G09610`, `AFUA_6G09660`, `AFUA_6G12050`):
  every `<anchor>_all_predictions.csv` byte-identical (and identical to the demo's 4.12.0 run at
  10 CPUs), the same reported cluster directories, the 7 clusters consolidation reads with the
  same borders, and all 1,500 MEME motifs identical (width, sites, E-value, regular expression).
  FIMO found the same sites with the same scores in every one of the 955 motif searches; it prints
  the p-value of 63 site hits and the q-value of 11 others differently in the last digit
  (`5.39e-05` against `5.38e-05`, `0.0867` against `0.0866`), which changes the lowest-p-value
  column of `bs_per_promoter_fimo.csv` in 57 rows, never a binding-site count. The committed
  fixture `tests/fixtures/cassis/` is reproduced byte for byte. Run time is unchanged (9 to 10 min
  per anchor with 3 CPUs, under Rosetta 2, for both versions).
- `funsuite icsbgc` on chromosome 5 (`NC_007198.1`, the xanthocillin anchor `AFUA_5G02660`): the
  summary TSV and JSON, the cluster GenBank, GFF3 and FASTA, `AFUA_5G02660_all_predictions.csv`
  (83 predictions) and all 250 MEME motifs identical, so both versions give the same locus
  (`ics_cluster_01`, 685,654-700,845, `AFUA_5G02610` to `AFUA_5G02670`, 8 genes, motif `+0_-3`),
  the one the demo's 4.12.0 run at 10 CPUs gave. FIMO found the same 43,273 sites with the same
  scores in its 200 searches and prints 10 p-values differently in the last digit (in 5 searches;
  no q-value differs), which changes the lowest-p-value column of 10 rows of
  `bs_per_promoter_fimo.csv`, never a binding-site count. 673 s for each version with 3 CPUs.

Nothing was lost: no region and no BGC appears, disappears or moves.

**Deployment.** The spec change changes the env's recorded fingerprint, so on a host built
before T257 `funsuite setup --tools cassis` (or `--tools icsbgc`, or a full `funsuite setup`)
rebuilds `funsuite-meme` at 4.11.2 and stores the same `FUNSUITE_MEME_DIR`; until then the
`cassis` / `icsbgc` pre-flight refuses the 4.12.0 env. An env created by hand, without the
fingerprint setup records, is reused as it is: remove it first (`conda env remove -n funsuite-meme`).

#### CASSIS once per anchor gene (T260, decision 35)

Three routes can delimit a cluster around an anchor gene with CASSIS: antiSMASH's own `--cassis` (the default
profile `full`, T258), `funsuite icsbgc` (the upstream `cassis.pl` around every PF05141 anchor, T36) and the
standalone `funsuite cassis` (`cassis.pl` around the anchors you list, T32; or a standalone `funsuite smips` run's).
Decision 35 runs each anchor gene through CASSIS once:

- **antiSMASH `--cassis` delimits every antiSMASH core gene.** antiSMASH 8.0.4 seeds its CASSIS with every CDS
  whose gene function is `CORE` (`get_anchor_gene_names` of `antismash/detection/cassis/__init__.py`), which only
  the rule-based detection sets (`hmm_detection`, the stage before CASSIS), and writes it as `gene_kind`
  `biosynthetic`. It runs whether or not CASSIS then predicts anything.
- **`cassis.pl` runs only for anchors antiSMASH did not seed.** One filter, `cassis.split_anchors_by_antismash`,
  serves both `cassis.pl` callers: it reads the sample's antiSMASH JSON
  (`parsers/antismash.read_antismash_cassis_anchors`: the `gene_kind` `biosynthetic` CDS of the records whose
  `modules` hold `antismash.detection.cassis`, matched by locus tag, gene name or protein id; antiSMASH's name
  of the CDS is the `label` of its predictions) and keeps every such anchor away from `cassis.pl`, whether or
  not antiSMASH's CASSIS predicted anything for it (a second run would be a second CASSIS run). A run without
  `--cassis` (`comprehensive`, `standard`, `minimal`) has no CASSIS module, and no antiSMASH output means no
  seed: every anchor then goes to `cassis.pl`, as before. A named antiSMASH directory without a readable JSON
  report stops the tool (it cannot tell which anchors were delimited).
- **A skipped anchor is recorded with its reason**: `skipped_anchors` of `<sample>_cassis_runs.json`
  (`results/<sample>/cassis/`, or `icsbgc/boundaries/`), one entry per anchor: `reason`
  `delimited_by_antismash_cassis`, `antismash_core_gene`, `antismash_record`, `antismash_method`
  (`upstream:antismash-cassis@<version>`), `antismash_predictions` and `antismash_predictions_kept`; the
  manifest's `antismash_cassis` names the antiSMASH output read (`null`: none). The consolidation turns each
  entry into a `metadata.tool_runs["CASSIS"|"icsbgc"].notes` sentence (`anchor <id>: cassis.pl not run
  (delimited_by_antismash_cassis): it is the antiSMASH core gene ...`), and a standalone CASSIS run whose every
  anchor was skipped (no `cassis.pl` run, `runs: []`) is still listed, with 0 predictions and those notes. A
  prediction table an earlier run left for an anchor this run skipped is not read.
- **ICSBGC's deviation from Fungal_ICSBGCs** (the user's answer of 2026-10-19). antiSMASH 8.0.4's `isocyanide`
  rule (`cds(TauD and DIT1_PvcA)`: an ICS–TauD fusion; its example is the xanthocillin cluster of `NC_007198.1`)
  and `isocyanide-nrp` rule (`DIT1_PvcA and minimum(2, [AMP-binding, PP-binding, Transferase])` within 25 kb: an
  ICS–NRPS cluster) make the PF05141 (`DIT1_PvcA`) gene a core gene (`cluster_rules/strict.txt`, so at every
  strictness), and such an ICS anchor was already delimited by antiSMASH's CASSIS. Its locus takes antiSMASH's CASSIS borders instead of `cassis.pl`'s:
  of its predictions in the CASSIS module, the one with the most genes as antiSMASH counted them (its `genes`
  qualifier), the first of equal ones in antiSMASH's ranking, most abundant first (T369, decision 42, below; until
  T369 the first prediction antiSMASH kept in its region, `cassis_boundary_evidence`'s `in_antismash_region`): the
  span (0-based start + 1), `gene_left` / `gene_right`, `motif_left` (`<left>/<right>` when they differ),
  `motif_score` (the sum of the two border motifs' MEME E-values) and the number of predictions, with
  `boundary_method = upstream:antismash-cassis@<version>`, `boundary_selection = funsuite-heuristic:most-genes`,
  `boundary_rank` (the prediction's rank in antiSMASH's order) and a `boundary_note` saying the borders come from
  antiSMASH, which prediction was kept and why, and that they deviate from Fungal_ICSBGCs (which delimits every
  anchor with `cassis.pl` and takes the first row, the best motif score, of its table). An antiSMASH core gene
  antiSMASH's CASSIS predicted nothing for, or one of whose predictions has no gene count, or whose prediction lies
  on another record or misses the anchor CDS, stays an anchor-only locus with `boundary_note` saying so; `cassis.pl`
  is not run on it a second time. `--skip-cassis` reads no antiSMASH output.
- **Standalone CASSIS stays opt-in** (decision 35 as amended: upstream quotes about 40 min per anchor on 2 CPUs).
  `cassis` is not in the default `tools.bgc_mining`; when it is listed its anchors are the ones you give
  (`cassis.anchors` / `anchors_file`), filtered the same way. T260 had made SMIPS's anchors its default
  (`cassis.anchors_from_smips: true`); since decision 41 (T316) SMIPS runs in BGC Annotate on the BGC proteins and lists
  no anchor in BGC Mining, so `cassis.anchors_from_smips` is `false` again and `true` stops the workflow when it is
  parsed (`funsuite bgc-mining` and the web launcher have no such option any more).

**Where the antiSMASH output comes from, on each path.** `funsuite icsbgc` / `funsuite cassis` take
`--antismash-dir <sample's antiSMASH output>` (default: none). `discover_bgcs` (`funsuite bgc-mining` and a web
job) runs antiSMASH first (`STEP_TOOL_ORDER`) and names `<sample>/antismash` to `cassis` and `icsbgc`
(`mining.ANTISMASH_CASSIS_READERS`) when antiSMASH is part of the run; a caller cannot pass one of its own
(one directory for several genomes would be another sample's). In Snakemake `icsbgc_mining` and `cassis_mining`
take `results/{sample}/antismash` as their named input `antismash` when `antismash` is in `tools.bgc_mining`
(`get_antismash_cassis_input`), and the rule script turns it into `--antismash-dir` (it is not a config key). The
rule graph gains two edges (`snakemake --rulegraph --cores 4`, base `2ce2d80` against this branch):
`antismash_mining -> icsbgc_mining` with the integration config (37 to 38 edges) and, with `smips` and `cassis`
listed too, `antismash_mining -> cassis_mining` as well (48 to 50); `smips_mining -> cassis_mining` was already
there (both SMIPS edges went with the `smips_mining` rule in T316). `icsbgc_mining` therefore no longer runs beside
antiSMASH: it starts when antiSMASH ends.

**Measured, base `2ce2d80` against this branch (2026-10-20, T260).** MEME 4.11.2 (the T257 scratch build of
`meme.yaml`), the perl of `funsuite-cassis`, `cassis.pl` clone `aacb854`, antiSMASH 8.0.4 profile `full`; the host
was shared with another heavy job, so the wall times below are indicative.

- **Af293 chromosome 5 (`NC_007198.1`), icsbgc.** antiSMASH `full` (50.6 min at 4 CPUs) has 9 core genes, CASSIS
  predictions for all 9, and calls the xanthocillin ICS `AFUA_5G02660` (`DIT1_PvcA` + `TauD`) a core gene of its
  `isocyanide` region. Base: icsbgc runs `cassis.pl` on it (1,032 s at 2 CPUs; 673 s at 3 CPUs in T257). Branch:
  `cassis.pl` runs on no anchor (1.6 s), the anchor is recorded as skipped, and the locus takes the prediction
  antiSMASH kept: **the same borders** as base, 685,654-700,845, `AFUA_5G02610`-`AFUA_5G02670`, 8 genes; what
  changes is `boundary_method` (`upstream:cassis@aacb854` to `upstream:antismash-cassis@8.0.4`), the motif
  (`+0_-3`, `cassis.pl`'s spelling, to `+00_-03`, antiSMASH's), the score (0.36, the MEME E-value of the
  first-row motif, to 0.86, antiSMASH's sum of the two border motifs' E-values), `cassis_predictions` (83 rows of
  `cassis.pl`'s table to antiSMASH's 2 predictions) and the note. antiSMASH's *best* (most abundant) prediction
  for this anchor is the two genes `AFUA_5G02660`-`AFUA_5G02670` (696,501-700,845), which antiSMASH drops for the
  one it keeps: that is why the locus takes the kept prediction and not the best one (since T369, the prediction with
  the most genes: the same one, below). `funsuite bgc-mining
  --tools antismash,icsbgc` (antiSMASH reused) wrote the same summary byte for byte as `funsuite icsbgc
  --antismash-dir`. Consolidated (`funsuite consolidate --skip-mibig-blast --skip-bigscape`, antiSMASH +
  icsbgc): 9 BGCs on both sides, the same spans, genes and tiers (1 Medium, 8 Low); `BGC_004`'s icsbgc
  evidence has the new method and rule, and `tool_runs["icsbgc"].notes` names the skipped anchor.
- **Af293 chromosome 6 (`NC_007199.1`), standalone CASSIS** on the demo's six SMIPS anchors (T258's `full`
  antiSMASH output, which has 10 core genes). Base: six `cassis.pl` runs, 57 min 23 s at 3 CPUs (T257's real
  MEME 4.11.2 runs). Branch: five anchors skipped (`AFUA_6G03480`, `AFUA_6G08560`, `AFUA_6G09610`,
  `AFUA_6G09660`, `AFUA_6G12050`: antiSMASH core genes), one `cassis.pl` run (`AFUA_6G07240`, 11 min 8 s at 2
  CPUs), whose prediction table, result directories, annotation and promoter table are byte-identical to the
  base's. Consolidated with antiSMASH, f-BGM, FunBGCeX and icsbgc (T258's tree): **9 BGCs on both sides, the same
  spans and genes**; the CASSIS tool goes from 8 raw predictions to 1, leaves `BGC_003`, `BGC_006`, `BGC_007` and
  `BGC_008` (whose `cassis_boundaries`, the first `cassis.pl` span, becomes `null`) and stays in `BGC_005`
  (`AFUA_6G07240`); `BGC_007` drops from High to Medium (the four-tool agreement it had with CASSIS; the tier
  summary goes from 1 High, 6 Medium, 2 Low to 0, 7, 2); `cassis_boundary_evidence` goes from 19 records to 12
  (antiSMASH's 11 and `AFUA_6G07240`'s `cassis.pl` cluster), so gliotoxin's `AFUA_6G09660` keeps antiSMASH's
  borders only (`AFUA_6G09560`-`AFUA_6G09710`, 2,327,495-2,367,679) where base also listed `cassis.pl`'s
  (`AFUA_6G09630`-`AFUA_6G09785`, the disagreement T258 observed). With the nine anchors SMIPS lists there, the
  filter on the same real antiSMASH report keeps 2 for `cassis.pl` (`AFUA_6G07240` and `pyr6`, `AFUA_6G13980`,
  which antiSMASH calls biosynthetic-additional) and skips 7 (a test pins it). No region and no BGC is lost
  (decision 39).
- **The other host samples** (antiSMASH runs older than the `full` profile, so without CASSIS: the branch skips
  nothing on them as they are; their core genes are the anchors a `full` run would seed, because detection does
  not depend on the analysis toggles): `GCF_000219625.1` 1 ICS anchor, a core gene (`MYCGRDRAFT_117820`), and 28 of
  its 32 SMIPS anchors are core genes; `GCF_000585535.1` 2 ICS anchors, 1 a core gene (`A1O5_05364`, an ICS–NRPS
  gene that SMIPS also lists; the double run T321 removes, below), 12 of 16 SMIPS anchors core genes; `Rickiella_edulis` 1 ICS anchor, not a
  core gene, no SMIPS run. Under the `full` profile `cassis.pl` would run 2 instead of 4 times for icsbgc and 8
  instead of 48 times for standalone CASSIS on SMIPS's anchors across these three.

#### An anchor both icsbgc and standalone CASSIS list (T321, decision 42)

T260 left one double run: an anchor that **both** `cassis.pl` callers list and antiSMASH's CASSIS did not delimit (an
ICS anchor, for example an ICS–NRPS gene, also given to standalone CASSIS, with antiSMASH left out, run with a profile
without CASSIS, or not calling it a core gene) went through `cassis.pl` once in `cassis/` and once in
`icsbgc/boundaries/`, with the same cut-offs (icsbgc's Fungal_ICSBGCs cut-offs `--meme 1.0e+005 --fimo 0.00006
--frequency 14 --gap-length 2` are `cassis.pl`'s defaults, which standalone CASSIS uses unless told otherwise). The
user chose option A (decision 42): **icsbgc reuses the standalone run.**

- **The rule** (`cassis.split_anchors_by_standalone_cassis`, applied by `run_cassis` after the antiSMASH filter, so an
  antiSMASH core gene keeps antiSMASH's borders): an ICS anchor that the sample's standalone CASSIS run gave to
  `cassis.pl` (its `<sample>_cassis_runs.json` records the invocation, exit 0), on the same input (`input` of that
  manifest) and with the same cut-offs (`parameters`, the CPU count aside: results do not depend on it, T100), is not
  given to `cassis.pl` again. icsbgc reads that run's `<anchor>/CLUSTER/<anchor>_all_predictions.csv` with its
  first-row rule unchanged and places the borders with the gene table that run's `cassis.pl` read; the locus has
  `boundary_method` that run's `upstream:cassis@<commit>` and no `boundary_note` (no deviation from Fungal_ICSBGCs: the
  same `cassis.pl` question, asked once), so icsbgc's loci and summary are those of a run that delimited the anchor
  itself. An anchor for which that run wrote no table, or an empty one, stays an anchor-only locus with a note saying
  `cassis.pl` is not run a second time. icsbgc reads the standalone run's table with the same rule as its own run's:
  the first row (T369 left it, below; card T390 asks whether the most-genes rule should replace it).
- **Recorded**: `skipped_anchors` of `icsbgc/boundaries/<sample>_cassis_runs.json` and of `funsuite_icsbgc_run.json`, one
  entry per anchor (`reason` `delimited_by_standalone_cassis`, `standalone_cassis_dir`, `standalone_manifest`,
  `standalone_method`, `standalone_predictions_csv`, `standalone_log`), and `standalone_cassis` in both manifests (the
  run read: `directory`, `manifest`, `manifest_sha256`, `method`, `parameters`, `reused_anchors`, `not_reused`;
  `null` in the icsbgc manifest when none was named). The consolidation turns each entry into a
  `metadata.tool_runs["icsbgc"].notes` sentence (`anchor <id>: cassis.pl not run (delimited_by_standalone_cassis): the
  standalone CASSIS run of this sample (cassis/, upstream:cassis@<commit>) already ran cassis.pl on it ...`). The run
  options gain `standalone_cassis_run` (`{<manifest>: <sha256>}`) only when a run is named, so an icsbgc output made
  from another standalone run, or from none, is not reused, and an output of a run that names none keeps its options.
- **Other cut-offs**: a standalone run made with other `cassis` cut-offs answered another question, so icsbgc runs
  `cassis.pl` with Fungal_ICSBGCs' own on every anchor and says why (`standalone_cassis.not_reused`, and a log line
  `Not reading the standalone CASSIS run in <dir>: its cut-offs ...`). A standalone run made on another input is not
  this sample's and stops icsbgc.
- **Never a silent re-run.** icsbgc is told about the standalone run only when that run is due before it, and a named
  run that is missing, holds no `cassis.pl` manifest, did not finish (a failed invocation), or lost a prediction table
  it records stops icsbgc with a message (`run 'funsuite cassis' on this sample first`). On each path:
  `funsuite icsbgc --standalone-cassis-dir <output-dir>/<sample>/cassis` (default none); `discover_bgcs`
  (`funsuite bgc-mining` and a web job) runs `cassis` before `icsbgc` (`STEP_TOOL_ORDER`) and names the directory that
  run returned to `icsbgc` (`mining.STANDALONE_CASSIS_READERS`; a caller cannot pass `standalone_cassis_dir`, and a
  run in which CASSIS had not run on the sample before icsbgc stops); in Snakemake `icsbgc_mining` takes
  `results/{sample}/cassis` as its named input `cassis` when `cassis` is in `tools.bgc_mining` and
  `icsbgc.skip_cassis` is false (`get_standalone_cassis_input`), and the rule script turns it into
  `--standalone-cassis-dir` (it is not a config key). The rule graph gains one edge (`snakemake -n --rulegraph --cores
  4`, `origin/main` `b1bac33` against this branch, the integration config with `cassis` added and
  `icsbgc.skip_cassis: false`): `cassis_mining -> icsbgc_mining` (45 to 46 edges); the integration config itself (39
  edges) and the same config with `skip_cassis: true` (45) are unchanged. `--skip-cassis` reads no standalone run.

#### The CASSIS prediction with the most genes (T369, decision 42)

On 2026-10-21 the user changed what T260 had built for an isocyanide anchor (C231, "an isocyanide anchor takes
antiSMASH's kept CASSIS prediction, not its 'best' one, which would have shrunk xanthocillin from 8 genes to 2"):
**"keep the largest number of genes in the consolidation."** Where FunSuite keeps one of several CASSIS predictions of
one anchor gene, it keeps the one with the most genes, counted in the annotation the prediction was made on, and among
predictions with as many genes the first in the producer's own order, so nothing changes where the producer's first
prediction already has the most genes. The kept prediction is always one the tool wrote; FunSuite makes no border. The
rule is FunSuite's, not the producer's (antiSMASH ranks its predictions by border abundance, `cassis.pl` lists its
most abundant borders first): it is named `funsuite-heuristic:most-genes`
(`consolidation/parsers/cassis.MOST_GENES_SELECTION`, one function `most_genes_index`), and every prediction stays in
`cassis_boundary_evidence` (T259).

The five places in the code that see several CASSIS predictions of one anchor, checked against `origin/main`
`9815f9a6`:

| Where | What it chose before | Since T369 |
| --- | --- | --- |
| `icsbgc.antismash_cassis_border` (an ICS anchor antiSMASH's `--cassis` delimited, T260) | the first prediction antiSMASH kept in its region, in antiSMASH's order | the prediction with the most genes as antiSMASH counted them (`genes` qualifier, `ClusterPrediction.genes`), ties to antiSMASH's order; summary and evidence `boundary_selection` `funsuite-heuristic:most-genes` and `boundary_rank`, its rank; a prediction with no gene count leaves the anchor-only locus and a note (nothing is guessed). The icsbgc run options gain `antismash_cassis_selection` when an antiSMASH output is read, so an output made with T260's rule is not reused |
| `icsbgc.cassis_boundary_from_predictions` (an ICS anchor `cassis.pl` delimits, in icsbgc's run or, T321, the standalone run's) | the first row of `<anchor>_all_predictions.csv` (Fungal_ICSBGCs' `CassisToClusters.py`) | **unchanged** (`boundary_rank` 1, `boundary_selection` empty): see "Not applied" below and card T390 |
| `consolidation/parsers/cassis.py` (standalone CASSIS: the `CLUSTER/<first>_to_<last>/` clusters `cassis.pl` reports for one anchor) | one `CASSIS` record per cluster; the merger spanned their union | one `CASSIS` record per anchor, the cluster with the most genes of `annotation.tsv` inside its span, ties to `cassis.pl`'s order (`rank_cassis_clusters`, below); `metadata.boundary_selection` lists every cluster with its genes, abundances and rank; every cluster stays a `CassisBoundaryEvidence` with that record's `source_id`, and a `tool_runs["CASSIS"].notes` sentence names the clusters that are evidence only |
| `consolidation/merger.py` (`cassis_boundaries`) | the span of the first `CASSIS` record of the BGC, which could be any cluster of an anchor | unchanged code: an anchor has one `CASSIS` record now, so the first record is its cluster with the most genes, and a second one is another anchor's (a choice between anchors, not between predictions of one; card T390 asks about it too) |
| `consolidation/parsers/antismash.py` (antiSMASH's region) | antiSMASH grows its region over the predictions it keeps | unchanged: antiSMASH's own rule |

**`cassis.pl`'s order of its clusters.** `cassis.pl` prints its results table to stdout only (`cassis.log`, step 8,
lines 1996-2240): the most abundant upstream and downstream borders first (a less abundant level only when every
cluster of the level before is too short or spans contigs), and within one abundance the borders by the motif score of
the first prediction that names them. `rank_cassis_clusters` reads that order back from `<anchor>_all_predictions.csv`
(sorted by motif score): the number of rows naming each border (the abundances `cassis.pl` prints, `5/12 of 14`), then
the first row naming it. On the 29 real runs on this host with a log (Af293 chromosomes 5 and 6, GCF_000585535.1; 11 of
them with 2 to 4 clusters, two clusters of one abundance level among them, `AFUA_6G08560`) it is the printed order,
cluster for cluster.

**Not applied: the rows of `<anchor>_all_predictions.csv` (card T390).** That table holds one row per motif that passed
the frequency filter, the cluster that motif's island would give; Fungal_ICSBGCs takes its first row (the best motif
score) and `cassis.pl` itself reports the most abundant borders over all rows. The row with the most genes is a single
motif's widest island and is rarely the first: of the host's 22 non-empty tables (xanthocillin's in icsbgc's run, the
six chromosome 6 anchors of T260's composed run, the 14 of GCF_000585535.1's standalone run and its icsbgc anchor
`A1O5_06849`) the first row has the most genes in 3 (`AFUA_6G09610`, `A1O5_01207`, `A1O5_03541`). For xanthocillin the first row is the published locus, `AFUA_5G02610`-`AFUA_5G02670` (8 genes); the row with
the most genes is row 38 of 83, `AFUA_5G02460`-`AFUA_5G02760` (31 genes, motif `+6_-12`, E = 4,500); likewise
`A1O5_05364` 6 to 19 genes (row 18 of 72), `AFUA_6G07240` 19 to 34, `AFUA_6G09660` 16 to 23. Applying the rule there
would grow xanthocillin from 8 genes to 31 whenever icsbgc delimits it with `cassis.pl` (an antiSMASH profile other than
`full`, or no antiSMASH), the opposite of what the user's note protected, so T369 leaves the first row and card T390
asks the user.

**Measured, `origin/main` `9815f9a6` against this branch (2026-10-21).** APFS clones of the host's trees, `funsuite
consolidate --skip-mibig-blast --skip-bigscape --cpus 2` with each build's code (asserted), and for chromosome 5 `funsuite
icsbgc --antismash-dir` rerun with each build (MEME 4.11.2 scratch env; no `cassis.pl` run, the anchor being an antiSMASH
core gene):

- **Af293 chromosome 5 (`NC_007198.1`), xanthocillin.** icsbgc: antiSMASH's 2 predictions for `AFUA_5G02660` hold 2
  genes (its best, dropped) and 8 (kept); both builds take `AFUA_5G02610`-`AFUA_5G02670`, 685,654-700,845, **8 genes**;
  the branch adds `boundary_selection` `funsuite-heuristic:most-genes`, `boundary_rank` 2 and the new note. With the
  `cassis.pl` run of the same anchor (T260's base run, placed as a standalone CASSIS output) beside antiSMASH and icsbgc:
  `cassis.pl` reported 2 clusters (`AFUA_5G02660_to_AFUA_5G02670`, 2 genes, rank 1; `AFUA_5G02610_to_AFUA_5G02690`, 9
  genes, rank 2); CASSIS predictions 2 to 1, the 9-gene one kept, the other evidence only. 9 BGCs on both sides, the same
  spans, genes, tools and tiers (`BGC_004` 666,714-729,049); the GenBank exports lose the 2-gene `cand_cluster`, the TSV
  and GFF3 are byte-identical.
- **Af293 chromosome 6 (`NC_007199.1`)**, T260's composed tree (antiSMASH `full`, f-BGM, FunBGCeX, icsbgc and the six
  anchors' standalone CASSIS run before T260 skipped five): CASSIS predictions 8 to 6 (`AFUA_6G03480` keeps
  `AFUA_6G03470_to_AFUA_6G03510`, 5 genes, rank 2, over the one-gene rank 1; `AFUA_6G08560` keeps its rank 1, 15 genes,
  over 2); 9 BGCs, the same spans, genes, tools, tiers and `cassis_boundaries`; TSV and GFF3 identical. T260's current
  tree (one standalone anchor): byte-identical exports, no change.
- **GCF_000585535.1** (antiSMASH without `--cassis`, f-BGM, FunBGCeX, icsbgc, starfish, standalone CASSIS on 16 anchors):
  CASSIS predictions 23 to 14 (5 anchors reported 2 or 4 clusters each); 45 BGCs on both sides, the same spans, genes,
  tools and tiers. `cassis_boundaries` (the TSV's `cassis_refined_bounds`) moves to the cluster with the most genes in 3
  BGCs: `BGC_007` 2,897,629-2,921,051 to 2,897,629-2,927,504 (`A1O5_01018`, 11 to 13 genes), `BGC_008` 3,407,420-3,439,760
  to 3,407,420-3,446,146 (`A1O5_01207`, 8 to 11), `BGC_019` 1,173,091-1,191,760 to 1,173,091-1,197,619 (`A1O5_05448`, 10
  to 14). The GenBank exports lose the 9 `cand_cluster` features of the clusters that are evidence only.
- **No BGC's span or gene count changed** on any of them: on these genomes the cluster with the most genes of an anchor
  contains its others, so the union the merger spanned before is that cluster.

#### Reading SMIPS output (`consolidation/parsers/smips.py`)

**Since decision 41 (T316) the consolidation reads no SMIPS output**: SMIPS is no BGC Mining tool, `ConsolidationEngine`
has no SMIPS parser, and a `smips/` directory a standalone `funsuite smips` run left under the sample is not a mining
tool's output (`base.NON_MINING_RESULT_DIRS`), so SMIPS adds no BGC. Its anchor calls on the BGC genes are BGC Annotate
evidence (`miner_core_call`, `docs/bgc_annotate.md` §12), read with this module's `read_smips_anchor_genes` and
`smips_method_label`. The rest of this section describes the files and how `SMIPSParser` reads them, for a standalone
run:

`smips.pl` (clone `cfbd7fc`) extends the name of its InterProScan TSV with two TAB-separated
files written by `Text::CSV` (a field that contains a space is double-quoted):

| file | layout (`smips.pl` lines) | what the parser takes |
| --- | --- | --- |
| `proteins.fasta.tsv.anchor_gene_domains.csv` | header `"# ID", Domain, Start, Stop, IPR, Type, Annotation` (511), one row per anchor-domain hit: the upstream label (`KS`, `AT`, `PP`, `A`, `C`, `TE`, `MT`, `KR`, `DH`, `ER`, `Cyc`, `xPKS`, `xNRPS`, `Prenyltransferase`), its class, the amino-acid positions and the InterPro accession and description of the hit (383-391) | `metadata.domain_instances` of the anchor; genes listed here but absent from the second file have no anchor type and yield no record |
| `proteins.fasta.tsv.anchor_genes.csv` | a `#` legend, the head `## Gene ID, Anchor gene type, Domain arrangement, Domains` (853) and one ragged row per anchor gene (911): ID, type, arrangement (`-` between distinct domains, `:` between overlapping ones, 876-905) and one `name=…, type=…, start=…, stop=…, ipr=A|B, annotation=x | y` cell per domain; overlapping or adjacent hits of one label are merged upstream (743-783) | one `RawBGC` per row: `raw_class` = the type verbatim, `domains` = the merged domains, `core_genes` = `all_genes` = the gene |
| `annotation.tsv` (written by the wrapper) | `gene, contig, start, stop, strand`, the CDS outer span of every protein sent to InterProScan, 1-based inclusive | the record's `scaffold`, `start`, `end` and `metadata.strand` (`+` is `1`, `-` is `-1`, any other column `0`, "not recorded": the wrapper writes `+` / `-` only, T183); SMIPS itself knows only protein IDs and amino-acid positions |
| `<sample>_smips_runs.json` (written by the wrapper) | clone commit (`tool_version.smips_commit`, and `interproscan_commit` for the InterProScan pipeline clone; see the note under the table), perl and InterProScan versions, parameters, both commands with exit codes, result counts | `method = upstream:smips@<commit>`, `metadata.tool_version`, `metadata.citation` |

The clone commits of `tool_version` (`smips_commit`, `interproscan_commit`; `cassis_commit` in the CASSIS
manifest) come from `git rev-parse HEAD` and, when `git` cannot answer, from the clone's own `.git`
(`HEAD`, the loose ref or `packed-refs`; a `.git` file `gitdir: <path>` of a worktree or submodule is
followed; no subprocess), so they are recorded in every environment (T139): the osx-64 rule envs run under
Rosetta 2, where `/usr/bin/git` (the Xcode shim) dies with `xcrun: error: unable to load libxcrun` when the
PATH holds no other `git` (cron, launchd, `env -i`, some IDEs). Next to each one the manifest has a
`<name>_commit_error` (`smips_commit_error`, `interproscan_commit_error`, `cassis_commit_error`): `null`
when the commit was read, else the reason for the `null` commit (git's message, `git is not on the PATH`,
`<dir> is not a git checkout (it has no .git)`, an unreadable or unsupported ref such as git's reftable
format). Manifests written before T139 have no `*_commit_error`; a `null` commit there has no recorded
reason and its method label reads `upstream:smips@unknown`.

`score` stays `null` (SMIPS reports none) and `metadata.boundary_method` is `not_computed`:
SMIPS predicts anchor genes, and the cluster around them is CASSIS's job. The wrapper also
writes `<sample>_smips_anchors.txt`, the anchors of the types the upstream `smips2cassis.pl`
hands to `cassis.pl`, which standalone `funsuite cassis --anchors-from-smips` reads for the same sample (BGC
Mining, Snakemake and the web launcher no longer offer it: decision 41). A directory with the tables
but no `annotation.tsv`, or an anchor missing from it, aborts consolidation instead of
guessing a position. Verified against real `smips.pl` runs in `tests/fixtures/smips` (README
there): *A. fumigatus* chromosome 6 (gliP, pyr2, fmqA, fmqC, fsqF, …) and a synthetic table
covering every other anchor type.

#### Reading FunBGCeX output (`consolidation/parsers/funbgcex.py`)

One BGC per row of `allBGCs.csv` (upstream's BGCeXtractor writes it with pandas, so its first column is the unnamed index): `BGC no.`, `Scaffold` (the GenBank LOCUS name, resolved to the record id, T107), `Start position` / `End position` (1-based inclusive), `Core enzymes` (the `raw_class`), the two locus tags, the `Pfam domains` and the `Similar BGC` columns (an entry of the FunBGCs database, T134). `method` is `upstream:funbgcex@<version>` from `funbgcex_manifest.json`.

**The core genes are the proteins FunBGCeX calls core (T327).** `Core enzymes` is the BGC's class label (`NRPS, chimeric TS`): it names no gene, and until T327 the parser put it in `core_genes`, so the report held no FunBGCeX core gene at all. FunBGCeX 1.0.1 calls its core proteins one by one in `results/<genome>_results/CSVs/<genome>_analysis.csv`, which it writes with `--csv` (the wrapper always passes it): one row per CDS of the input that has a `/translation`, its `locus_tag` the CDS's own `/locus_tag` (`SeqHandling.CDS_extractor`; a CDS without one is named `PROTEIN<six digits>` by `SeqHandling.AddLocusTag`), `scaffold` the LOCUS name, `start` 0-based and `end` exclusive, and `core` the classes FunBGCeX gave the protein, `none` for the others. A class comes from a hmmscan of the protein against FunBGCeX's own core-enzyme profiles (`data/hmm/core/core.hmm`) and its domain rules (`BGfinder.Core_extractor`, `CoreAnnotation.Annotation`), except `RiPP PP`, a precursor peptide that a signal-peptide model and a repeat search name (`BGfinder.RiPPppFinder`). Upstream builds a row's `Core enzymes` from the `core` of the CDSs of the BGC's GenBank slice (`BGfinder.DefineBoundary`: `seq_record[start_pos:end_pos]` keeps the CDSs wholly inside the span). The parser applies the same rule to the analysis file, read by its one reader (`read_funbgcex_table`, which Chemical Structure's routing evidence uses too, T227): `core_genes` are the locus tags of the proteins with a class on the BGC's scaffold and wholly inside its span, in the file's order, `metadata.core_labels` maps each one to its classes, and `raw_class` keeps the label. The merger then treats them as every miner's core genes: the gene is `is_core`, its `function` `biosynthetic`, and it gets a FunBGCeX `origins` entry with `metadata.role` `core_enzyme` and FunBGCeX's `method`. The MIBiG search scores a BGC's core genes (`core_gene_hits`, `core_bonus` and the synteny bonus of antiSMASH's KnownClusterBlast scoring), so a FunBGCeX prediction's ranked hits (`metadata.mibig_hits`) now count its core genes too.

Measured on Af293 chromosome 6 (T327, 2026-10-21; card T269's tree, `funsuite consolidate --run-corefinder --captain-max-distance-bp 100000` with `origin/main` `5769ba7` and with T327, the CoreFinder and BiG-SCAPE runs reused, `PYTHONHASHSEED=0`): the 14 proteins the analysis file calls core all lie in one of the ten BGCs, and each BGC's classes make up its `Core enzymes` exactly (`BGC8`: `AFUA_6G09660` `NRPS`, `AFUA_6G09770` `chimeric TS`). The reports differ only in what follows from them: the ten predictions' `core_genes` and `core_labels`; 14 genes with a FunBGCeX `core_enzyme` origin (7 where the FunBGCeX `cluster_member` origin of a BGC's end gene became one, 7 new); four genes that only FunBGCeX calls core (`AFUA_6G00690` `RiPP PP`, `AFUA_6G06710` `TC (SHC/OSC)`, `AFUA_6G07240` and `AFUA_6G13980` `PT (UbiA)`) now `is_core` and `biosynthetic`; and the MIBiG ranking of four FunBGCeX predictions (`BGC7`-`BGC10`: core bonuses; `BGC8`'s first hit is now `BGC0002162.3`, sesterfisherol, where it was `BGC0001609.4`, gliovirin). BGC spans, classes, tiers, families, `mibig_top_hit` and the tool-run notes are unchanged. Exports: the TSV's `core_genes` column of four BGCs, the GFF3's `function` / `is_core` of those four genes, the GenBank's `/core_gene` / `/gene_kind` on them and `/tool_evidence` gaining FunBGCeX on seven core genes, and the MIBiG search summary's four FunBGCeX rows; the cluster GenBank files, the BiG-SCAPE staging and the CoreFinder run are byte-identical.

**FunBGCeX's own RiPP precursor call (T372).** The same analysis file holds what FunBGCeX found for a protein it calls `RiPP PP`: `repeated_sequence` (the repeat its `BGfinder.RepeatSeqFinder` found between KexB sites, `KR`, `KK`, `RK`, `RR`, followed by the site it split at) and `repeat_count`, and for every protein of the windows it inspected its `Pfam` (names of its own `fungalSM.hmm` profiles, `AddPfam`) and its closest FunBGCs protein (`known_homologue full name`, `known_homologue FBGC or FPROT ID`, `known_homologue_identity`, `AddHomologue`). `read_funbgcex_table` keeps those columns when the file has them (they are not required: a file without them still gives the core calls) and `funbgcex_ripp_call` turns the proteins of one cluster's span into the call Chemical Structure records for a RiPP whose precursor hunter has no antiSMASH region (`TierAStructurePrediction.funbgcex_ripp_calls`, Chemical Structure guide §4.7 item 5): the `RiPP PP` proteins with their length, repeat and count, and the proteins FunBGCeX's own UstY test passes (`DefineBoundary`: `UstYa`, `PhomB` or `VicY` in `Pfam`), value for value, `method` `upstream:funbgcex@<version>`. A `RiPP PP` call `DefineBoundary` dropped (no UstY homologue) has `core` `none` again and is not read, although its repeat stays in the file. The consolidated report is unchanged: consolidation records the core calls (`core_genes`, `metadata.core_labels`) and nothing of the repeat. FunBGCeX's cluster GenBank (`all_clusters/<genome>_BGCs/BGC<n>_<scaffold>_<first>_<last>.gbk`) carries the same values as `/core`, `/repeated_seq` (`<repeat> (<count> repeats)`), `/Pfam` and `/homologue` qualifiers, beside every qualifier of the input file (FunSuite stages the input unchanged), so it is not read (decision 34).

**A row that is not a prediction is named, never dropped silently (T166).** Before T166 a row whose `Start position` or `End position` was not an integer was skipped with no trace (three rows with a bad second one gave `['B1', 'B3']` and `Parsed 2 prediction(s)`), and a row cut short (a truncated file) stopped the whole consolidation with a `TypeError` (cut inside the positions) or an `AttributeError` (cut after them). Now `FunBGCeXParser.run_notes()` returns one sentence per such row, the consolidation records them in `metadata.tool_runs["FunBGCeX"].notes` (§4.5) and each goes to the module's logger as `FunBGCeX: <sentence>`; the row is still not in the predictions, and no row that was read changes:

| What cannot be read | The note |
| --- | --- |
| a `Start position` / `End position` that is not an integer (`abc`, empty, `1000.0`) | `allBGCs.csv row <BGC no.> is not a prediction: Start position 'abc' is not an integer` |
| a row shorter than the header (the file was cut) | `allBGCs.csv row <BGC no.> is not a prediction: the row ends before its "<first missing column>" column` (`row on line <n>` when the row has no `BGC no.`) |

What stops a core call reaching a gene is a note too (T327); the BGC is still a prediction:

| What | The note |
| --- | --- |
| no analysis file below the output directory (a run without `--csv`) | `no <genome>_analysis.csv below funbgcex/results (FunBGCeX writes it with --csv): the core genes of its <n> BGC(s) are not recorded; each keeps its 'Core enzymes' class in raw_class` |
| an analysis file that cannot be read (not UTF-8, no header, a column the reader needs is missing) | `FunBGCeX analysis file <file> could not be read (<error>); the per-protein core classes and domain orders it holds are missing` |
| rows of it that cannot be kept (cut, a position that is not an integer) | `FunBGCeX analysis file <file>: <n> row(s) were read and not kept (<the first three>); their proteins carry no FunBGCeX evidence` |
| a BGC whose core proteins do not give its `Core enzymes` | `allBGCs.csv row <BGC no.> names the core enzymes '<label>', but the core proteins of <file> inside its span give '<classes found, or none>': its core genes are recorded as the analysis file gives them` |
| a core protein named by FunBGCeX itself (`PROTEIN<six digits>`: its CDS has no `/locus_tag`) | `core protein <id> (<classes>) of <BGC no.> has the id FunBGCeX gives a CDS without a /locus_tag (SeqHandling.AddLocusTag); the consolidation keys its genes by /locus_tag, so unless the input names a CDS so, no gene carries this call` (the id stays in `core_genes`) |

An `allBGCs.csv` read whole, with its analysis file, has no note. `tests/fixtures/funbgcex/` is a real FunBGCeX 1.0.1 output (its analysis file trimmed to the proteins of the ten spans and their neighbours, with the RiPP repeat and homologue columns since T372) that parses with none.

#### Reading icsbgc output (`consolidation/parsers/icsbgc.py`)

`funsuite icsbgc` (upstream Fungal_ICSBGCs steps 1–3, T36) writes one row per locus to
`<sample>_ics_summary.json` / `.tsv` (1-based inclusive coordinates; list columns are JSON arrays,
comma-joined in the TSV) next to the locus GenBank/FASTA/GFF3 files, and keeps the `cassis.pl`
working directory in `boundaries/`:

| column / file | origin | what the parser takes |
| --- | --- | --- |
| `anchor_locus_tag`, `anchor_score`, `anchor_evalue`, `anchor_method` | the pyhmmer `PF05141` scan (`upstream:pyhmmer-PF05141@<version>`) | `core_genes` (plus `co_anchor_locus_tags`, anchors merged into the same locus), `score`, `metadata.anchor_method` |
| `boundary_start_gene`, `boundary_end_gene`, `boundary_motif`, `boundary_motif_score`, `cassis_predictions`, `boundary_method`, `boundary_selection`, `boundary_rank` | the first row of `boundaries/<anchor>/CLUSTER/<anchor>_all_predictions.csv`, exactly as upstream's `CassisToClusters.py` reads it (`A+B` promoter names reduced to the outer gene), with coordinates from the gene table `cassis.pl` read (`boundaries/annotation.tsv`); `boundary_rank` 1 and `boundary_selection` empty (upstream's own rule, T369) | `start` / `end` of the record, `method = boundary_method = upstream:cassis@<clone commit>`, `metadata.boundary_*` and `metadata.boundary_rule` |
| `gene_locus_tags`, `gene_count` | the CDS features of the input inside that span | `all_genes` |
| the locus GenBank / GFF3 (`<sample>_ics_cluster_NN.gbk` / `.gff`) | every CDS of the locus with its locus tag, protein id and translation, and its `/product` (on the CDS) and `/gene` (on its `gene` feature) **only when the input gave one** (T364, decisions 34 and 38: a CDS the input names no product has no `/product`, never `hypothetical protein`; an unnamed gene has no `/gene`, never its locus tag; an anchor keeps the product its input gave it, never `isocyanide synthase`), as upstream's files carry what the input's own GFF3 lines carried (`seqret` converts them; upstream adds only `/gene_kind`); the GFF3 percent-encodes a value as the specification says (T402, below); an anchor carries `/gene_kind="biosynthetic"`, `/gene_functions="biosynthetic (rule-based-clusters) isocyanide: PF05141"` and its `/sec_met_domain`; a flanking gene carries `/gene_kind="biosynthetic"` and `/gene_functions="biosynthetic-additional (pfam_biosynthetic.txt) <PFxxxxx> (E-value: …, bitscore: …)"` only when upstream's own Pfam search finds a profile of `pfam_biosynthetic.txt` on it (T309): upstream runs `hmmsearch -E 1e-4` of Pfam-A over every protein of the genome (`ReproducipleScripts.md` step 2) and `AddBiosyntheticFlags.py` flags the CDS; `icsbgc.flank_biosynthetic_pfams` runs it with pyhmmer over the flanking genes against the pressed `Pfam-A.hmm` of the antiSMASH databases, with `Z` the genome's protein count so every E-value equals a whole-proteome search's (deviation recorded in the manifest: the Pfam release is the antiSMASH databases', upstream does not state its own). Until T309 the flag came from `PFxxxxx` tokens of the input's `/db_xref` / `/inference`, which decision 34 rules out | nothing: the parser reads the summary only; these files are BiG-SCAPE's input in the Snakemake `bigscape_clustering` rule and `funsuite bigscape` (`select_bigscape_inputs`), where a `gene_kind="biosynthetic"` CDS is a core gene, as upstream intends. BiG-SCAPE 2.0.3 reads a CDS's `/gene_kind`, `/sec_met`, `/translation` and `/transl_table` and its location (`genbank/cds.py`), never its `/product` or `/gene` (it reads `/product` only from a record's `cluster` / `region` features, which these files, read as antiSMASH 4 records, take as an artificial region with `--force-gbk`). The MIBiG search reads a region GenBank only for a BGC that names one (`RawBGC.gbk_path`, which no parser sets), so it takes an icsBGC locus's proteins from the assembly. `funsuite bgc-mac` pointed at the directory reads `/protein_id`, `/locus_tag`, `/gene`, `/gene_kind`, `/gene_functions` and `/translation` of a CDS (`data_preparation/BGC.py`, `new` mode), each identifier only when present and never `/product`; icsbgc's `/gene` was always on the `gene` feature, not the CDS, so that reader never saw it |
| `boundary_note` | why a locus was not delimited (`--skip-cassis`, anchor absent from the `cassis.pl` annotation, no prediction, borders on two contigs; since T260 also an antiSMASH core gene antiSMASH's CASSIS predicted nothing for, or whose prediction lies on another record or misses the anchor CDS, and since T369 one of whose antiSMASH predictions has no gene count; since T321 an anchor the standalone CASSIS run wrote no table, or an empty one, for), or, for a locus delimited by antiSMASH's CASSIS, that its borders come from there, which prediction was kept and why (T369), and that they deviate from Fungal_ICSBGCs | `metadata.boundary_note`; a locus not delimited is the anchor CDS alone, `boundary_method = not_computed`, and `method` is the anchor scan's label |
| the same columns for an anchor the sample's standalone CASSIS run delimited (T321) | the first row of that run's `cassis/<anchor>/CLUSTER/<anchor>_all_predictions.csv`, read exactly as above, with coordinates from that run's `cassis/annotation.tsv` | as above: `method = boundary_method = upstream:cassis@<clone commit>` (that run's), `metadata.boundary_rule` = `BOUNDARY_RULE` |
| the same columns for an anchor antiSMASH's CASSIS delimited (T260) | of the anchor's predictions in `modules["antismash.detection.cassis"].subregions` of its JSON, the one with the most genes as antiSMASH counted them, the first of equal ones in antiSMASH's ranking (T369; `boundary_selection` `funsuite-heuristic:most-genes`, `boundary_rank` its rank): the span (0-based start + 1), `gene_left` / `gene_right`, `motif_left` (or `<left>/<right>`), `motif_score` (the sum of the two border motifs' MEME E-values), the number of predictions | `method = boundary_method = upstream:antismash-cassis@<version>`, `metadata.boundary_rule` = `BOUNDARY_RULE_ANTISMASH`, `metadata.boundary_motif_score_type` saying the score is antiSMASH's sum |
| `boundaries/<sample>_cassis_runs.json` | the T32 wrapper's manifest (clone commit `tool_version.cassis_commit` with `cassis_commit_error` beside it, the reason when that commit is `null`, see the SMIPS section; perl, MEME and FIMO versions (`tool_version.meme` / `fimo`, since T257 always 4.11.2: the pre-flight refuses any other), the exact command per anchor) | the clone commit of `boundary_method` |
| `funsuite_icsbgc_run.json` | the icsbgc run manifest (T71), written last: `options` (`skip_cassis`, `evalue_threshold`, `cassis_parameters`, and since T260 `antismash_cassis_reports`, `{<antiSMASH report>: <sha256>}` of the antiSMASH output whose CASSIS decided which anchors `cassis.pl` skipped, `null` when none was read; since T309 `flank_pfam_search`, the Pfam release and E-value of the flanking genes' search, `null` with `--skip-cassis`), the summary names, `flank_biosynthetic_flags` (T309: `method` `upstream:pyhmmer-Pfam-A@<pyhmmer version>`, `pfam_hmm`, `pfam_release`, `evalue`, `z`, `genes_searched`, `genes_flagged`; `null` when no locus has flanking genes to search), loci per `boundary_method` (`loci_by_boundary_method` since T260), since T183 `notes` (what the run left out of its input, `[]` when nothing: the CDS features with no single strand, below) and since T260 `antismash_cassis` (the antiSMASH output read) and `skipped_anchors` (as `boundaries/` records them; since T321 also the anchors read from the standalone CASSIS run), since T321 `standalone_cassis` (the standalone run read, `null` when none was named) and the option `standalone_cassis_run` (only when one was named) | the `notes`, as the first sentences of `run_notes()` (T183), then one sentence per skipped anchor (T260); otherwise nothing (reuse only): `funsuite icsbgc`, `funsuite bgc-mining` and the web job reuse an output only when these options match the requested ones, so a rerun in the other mode never returns the previous mode's loci |

**A summary the parser cannot read, and a record that is not a prediction, are named (T166).** Before T166 a truncated `<sample>_ics_summary.json` with no TSV gave `Parsed 0 prediction(s)`, which the report could not tell from the real run whose PF05141 scan found no anchor gene (whose note T141 added), and a record whose `start` was not an integer vanished. `ICSBGCParser.run_notes()` now returns one sentence for each, recorded in `metadata.tool_runs["icsbgc"].notes` (§4.5) and logged as `icsbgc: <sentence>` (the "holds no locus" sentence is a normal result and is not logged). The JSON is read first and, when it cannot be, the note is made before the TSV is tried:

| What | What the parser does | The note |
| --- | --- | --- |
| the JSON is cut or corrupt, has bad bytes, is empty, or holds something other than a list | reads the TSV instead; with no TSV there are no loci | `<sample>_ics_summary.json cannot be read (<error>)` / `... is empty (0 bytes)` / `... holds a JSON object, not the list of loci icsbgc writes`, then `; <sample>_ics_summary.tsv is read instead` or `; there is no TSV summary to read instead, so this run's loci are unknown` |
| the TSV cannot be read (empty, unreadable) | no loci | `<sample>_ics_summary.tsv is empty (0 bytes); this run's loci are unknown` (or `cannot be read (<error>)`) |
| the summary is a readable empty list (JSON `[]`), or a TSV holding only its header when there is no JSON | no loci | `<summary> holds no locus: the PF05141 anchor scan found no anchor gene, so cassis.pl had no locus to delimit` |
| a record whose `start` or `end` is not an integer, or is missing (a TSV row cut short) | the record is not a prediction, the others are kept | `<summary> record <cluster_id> is not a prediction: start 'abc' is not an integer` (`start is missing`; `record #<n>` for a row with no `cluster_id`) |

**A CDS with no single strand is skipped, never read as forward (T183).** `funsuite icsbgc` keeps the strand its input gives a CDS, `1` or `-1`. A GenBank CDS whose location has no single strand (its parts lie on both strands, as in `join(complement(10..30),50..90)`, to which Biopython gives `None`) and a GFF3 CDS whose strand column is `.` or `?` used to be read as forward (`feat.location.strand` `None` or `0` became `1`, the GFF3 reader wrote `-1 if "-" else 1`), translated forward by `SeqFeature.extract` when the input declared no `/translation`, scanned for PF05141 and written forward into the locus GenBank; now such a CDS is neither scanned nor placed in a locus (it would have to be written without `complement`, which a reader takes as forward), the way `cassis.pl`'s own gene table leaves it out (`cassis.py`, "without a strand were skipped"). The count is one sentence in `GenomeData.notes`: `N CDS feature(s) with no single strand (<a location whose parts lie on both strands, or on none | a GFF3 strand column that is not '+' or '-'>) were skipped: they are not scanned for PF05141 and not placed in a locus, because their orientation would have to be invented (read as forward)`. The run logs it (`Note: ...`), the run manifest keeps it in `notes`, and `ICSBGCParser.run_notes()` returns it, so `metadata.tool_runs["icsbgc"].notes` of the consolidated report names it. The locus GFF3 writes `.` in column 7 for a strand that is not `1` / `-1` (it could only be `+` or `-` before). A genome with no such CDS is unaffected: with `--skip-cassis`, the demo's chromosomes 5 and 6, their 120 kb gliotoxin slice and the whole Af293 `GCF_000002655.1` assembly (4 loci; as GenBank and as FASTA + GFF3) give summaries, GenBank, FASTA and GFF3 files byte-identical to those written before T183 (the manifest gains `"notes": []`). When the skipped CDS is the PF05141 anchor itself (chromosome 5's `AFUA_5G02660` rewritten as a `join` of parts on both strands) the locus is not found: 0 loci and the note, where the old code found it and wrote it forward.

**The FASTA + GFF3 reader makes one CDS of a gene model and decodes the GFF3 values (T402).** Upstream converts the GFF3 with EMBOSS `seqret` (`SeqretLooper.py`), whose GFF3 reader makes the `CDS` lines that share an `ID` one feature, written as one `join(...)` CDS (`featGff3FromLine` in EMBOSS's `ajfeatread.c`; GFF3 v1.26: "All lines that share an ID must collectively represent a single feature"). Before T402 `funsuite icsbgc` made a CDS of every `CDS` line, and an NCBI GFF3 writes one line per exon: Af293's `GCF_000002655.1` gave 30,114 CDS for 9,823 locus tags (7,918 tags on more than one record), the PF05141 scan ran on exon fragments, and two anchors had an exon's span and bit score. It now makes one CDS per gene model, with the span of the whole gene and the protein of its joined exons (translated from the first part's GFF3 phase, with `consolidation/genome_io.py::derive_cds_translation`), through **the reader the FASTA + GFF3 synthesis of the consolidation uses** (`genome_io.read_gff3_gene_models`: its key is the `CDS` line's `ID`, else its `Parent` transcript, else its coordinates, T409; one reader for both tools, never two). On Af293 the two readers now give the same 9,823 CDS (contig, span, strand, protein id and protein sequence equal for every locus tag), and `--skip-cassis` gives the same four loci from the GenBank and from the FASTA + GFF3:

| anchor | before, FASTA + GFF3: span, bit score | now, FASTA + GFF3 = GenBank: span, bit score |
| --- | --- | --- |
| `AFUA_3G13690` | 3,610,635-3,610,992, 108.8 | 3,610,635-3,612,376 (1,742 bp), 318.6 |
| `AFUA_5G02660` (xanB) | 698,287-699,049, 105.4 | 696,714-699,049 (2,336 bp), 310.7 |
| `AFUA_4G01420` | 373,174-374,814, 273.7 | 373,174-374,814 (1,641 bp), 273.7 |
| `AFUA_4G01370` | 362,611-362,971, 83.6 | 361,058-362,971 (1,914 bp), 196.9 |

(`anchor_evalue` is equal too: the database size `Z` is the same 9,823 proteins.) The PF05141 scan reported 6 anchor hits on the fragments, which are 4 genes, and reports 4 on the genes. Against upstream's own conversion, the published `Cluster_1` of Fungal_ICSBGCs (`seqret` run on the 51 `CDS` lines of its GFF3) has 18 CDS features, 13 of them joins; the reader gives the same 18, with the same exon parts, the same product text and the same protein for each. What is skipped is said, never forced (`GenomeData.notes`, the run log and the manifest): a gene model whose `CDS` lines lie on both strands (`N CDS feature(s) with no single strand (the CDS lines of one gene model on both strands) were skipped: ...`), one whose strand column is `.` or `?` (the T183 sentence), one whose lines lie on more than one record of the FASTA, and, kept but not scanned, a CDS with no derivable protein (an in-frame stop codon: the old reader scanned the translation up to the first stop). The GFF3 values are **percent-decoded** as the GFF3 specification says (`%2C` `%3B` `%3D` `%26` `%25` and the tab, newline and control characters; a run of escapes is UTF-8, one that is not valid UTF-8 stays as written), after the split on the commas of a multi-valued attribute, so `product=Pfs%2C NACHT and Ankyrin domain protein` reads `Pfs, NACHT and Ankyrin domain protein` (503 of Af293's 30,114 `CDS` lines carry an escape in their product; the 9,823 genes have 147 products with a comma), and a value is read whole when its comma was not escaped. The locus GFF3 writes the reserved characters of a value as `%XX` again with the one encoder of the project (`genome_io.gff3_attribute_value`, T195): `%` itself, `;` `=` `&`, the `,` that separates the values of an attribute, the tab, the newline and the other control characters, where it escaped only `;` and `=`, so the comma of `/sec_met_domain="PF05141 (E-value: 2.01e-95, bitscore: 318.6)"` is `%2C` in the `.gff` of a locus (GenBank and FASTA files are unchanged). **Decided later the same day (card T402 part 3, decision 47):** a GFF3 `Name` is a gene label only on a `gene` line, never an NCBI `CDS` line's (its protein accession): the FASTA + GFF3 route no longer writes `/gene="XP_077660621.1"` on `AFUA_3G13690`, and the two routes now give the same region files on Af293 (`gene_name` in §3 of `docs/data_dictionary.md` and the paragraph on gene labels in §3.2 of this file). **The full path (with `cassis.pl`) is affected, the borders are not.** `cassis.pl` reads the gene table `cassis.py` makes from the `gene` lines, which T402 does not touch, so its borders are the same; what changes is what icsbgc takes from the CDS reader: the genes of a locus, the anchors' scores, the flanking-gene Pfam search and its `Z`. Af293 from the FASTA + GFF3, the real `cassis.pl` on its 4 anchors (about 25 minutes under load; the base run and the GenBank run reused those tables): the four loci have the same borders (`AFUA_3G13690` 3,600,772-3,626,246, `AFUA_5G02660` 685,654-700,845, `AFUA_4G01420` 353,357-381,765, `AFUA_4G01370` 361,058-372,460), and now hold 11, 8, 12 and 5 genes, each once, where the exon fragments made them 30, 20, 30 and 14 CDS records with the same locus tags several times; 27 flanking genes were searched against Pfam-A instead of 76, with `Z` 9,823 proteins instead of 29,716 (12 of the 27 flagged, 11 of the 76 before); and the summary (columns 2 to 23: every border, gene list, anchor score and E-value) and the 4 region GenBank files of the FASTA + GFF3 route equal the GenBank route's, feature by feature and qualifier by qualifier (`/translation`, `/product`, `/gene_kind`, `/gene_functions`, `/sec_met_domain`), but for the sample name (until T402 part 3 also `/gene`: 25 genes whose GFF3 `Name` was their protein accession, see §3.2). A product that read `putative oxidoreductase%2C 2OG-Fe(II) oxygenase family` in the base's region GenBank reads `putative oxidoreductase, 2OG-Fe(II) oxygenase family` and the locus `.gff` carries it as `%2C`.

A TSV is read with `errors="replace"`, as before: a byte that is not UTF-8 becomes `U+FFFD` and is not an error, so it is not named. A summary read whole has no note beyond "holds no locus" for an empty one. `tests/fixtures/icsbgc/` holds the real summaries of Af293 chromosomes 5 (one delimited locus) and 6 (no anchor gene).

`boundaries/` is deliberately not named `cassis`: consolidation matches tool directories by name
one level below `results/<sample>/<tool>/`, and the CASSIS parser would otherwise ingest the same
runs a second time as a standalone `CASSIS` evidence (whose borders are `cassis.pl`'s own
"most abundant" choice, the cluster with the most genes among them since T369, not the first-row rule of
Fungal_ICSBGCs).

#### Reading antiSMASH 8 output (`consolidation/parsers/antismash.py`)

antiSMASH writes two files per run that FunSuite reads, and they use Biopython coordinate
conventions throughout — **0-based inclusive start, exclusive end**:

| antiSMASH field | Where | FunSuite 1-based inclusive value |
| --- | --- | --- |
| `records[].areas[].start` / `.end` | run JSON | `start + 1` .. `end` |
| `Orig. start` / `Orig. end` | region GenBank `##antiSMASH-Data##` structured comment | `Orig. start + 1` .. `Orig. end` |

Two consequences of how antiSMASH 8 actually serialises its results:

- **Gene membership is not in the JSON.** `gather_record_areas`
  (`antismash/common/serialiser.py`) emits each protocluster as
  `category/start/end/core_start/core_end/product/tool` only. Core genes, cluster genes and
  `sec_met_domain` hits come from the per-region GenBank file
  (`<record id>.region<NNN>.gbk`), where each CDS carries `gene_kind` and `sec_met_domain`
  qualifiers. `gene_kind="biosynthetic"` is the core (rule-defining) gene marker.
- **`Orig. start` / `Orig. end` live in the structured comment.** Biopython parses the
  `##antiSMASH-Data-START##` block into `annotations['structured_comment']['antiSMASH-Data']`,
  never into `annotations['comment']`. A region record with no such block is a whole record
  and spans `1..len(record)`. A region grown over a CASSIS subregion starts at a partial gene
  feature, and antiSMASH writes that start fuzzy (`Orig. start :: <2273972`): the parser reads the
  number without its `<` / `>` marker (until T259 the marker made it unreadable, and a region read
  from its GenBank alone was placed at `1..Orig. end`).

**antiSMASH's own CASSIS predictions are boundary evidence (T259).** With `--cassis` (the `full`
profile, T258) antiSMASH delimits a cluster around every core gene by promoter motifs and grows its
regions over the predictions it keeps. The run JSON carries them twice:
`records[].modules["antismash.detection.cassis"].subregions` holds every prediction CASSIS made, one
`subregion` feature each with its qualifiers (`label`, the anchor; `gene_left` / `gene_right`, the
border genes; `abundance`, `motif_*`, `promoter_*`, `note` "best prediction ..." or "alternative
prediction (n) ..."), and `records[].areas[].subregions` lists only the ones antiSMASH kept in a
region (`start`, `end`, `label`, `tool`), after `filter_subregions` dropped every prediction lying
wholly inside a larger one for the same anchor. The parser reads the **module**, which loses
nothing, and ties each prediction to the region whose span it overlaps (it contains its anchor, a
core gene of that region); `in_antismash_region` says whether that region's area lists it. Each
becomes a `CassisBoundaryEvidence` on the region's `RawBGC` (`method:
upstream:antismash-cassis@<antiSMASH version>`, the anchor's locus tag, the border genes, the span
converted once from antiSMASH's `[<start>:<end>](+)` to 1-based inclusive, every qualifier in
`metadata`), and the merger lists it on the consolidated BGC that holds the region
(`ConsolidatedBGC.cassis_boundary_evidence`, data dictionary §2.A), beside the record of every
`cassis.pl` cluster (`upstream:cassis@<commit>`) of the BGC. It is evidence only: no tool is added
for it, no tier changes and no border moves (the region already spans what antiSMASH kept). Nothing
is chosen in this list when two predictions delimit one anchor; an icsbgc locus antiSMASH's CASSIS delimited takes the
one with the most genes (T260, T369). With no readable JSON the `subregion` features of the region GenBanks are read instead
(`/aStool="cassis"`, located on the region record and shifted by its `Orig. start`); they hold only
the kept predictions, which a note says. `tests/fixtures/antismash_cassis/` is the real run below,
trimmed.

Measured on Af293 chromosome 6 (`NC_007199.1`, T258's `full` run, its f-BGM, FunBGCeX and icsbgc
outputs; `funsuite consolidate --skip-mibig-blast --skip-bigscape`, base code against T259's, and
once more with the `cassis.pl` run of `tests/fixtures/cassis` beside them): the module holds 11
predictions and the six areas list 10; the eleventh, the best prediction for `AFUA_6G03480`
(748,327-753,617, one gene), lies inside the alternative prediction for the same anchor
(748,327-761,190), which antiSMASH kept. The consolidation gives the same 9 BGCs, ids, spans, genes,
tools, tiers and exports (TSV, GFF3, GenBank byte for byte) as before, and the JSON differs only by
the new list: `BGC_001` 1 prediction, `BGC_003` 2 (the dropped one and its container), `BGC_006` 1,
`BGC_007` (the gliotoxin locus) 3, `BGC_008` 2, `BGC_009` 2, the three FunBGCeX-only BGCs none.
With the `cassis.pl` run, `BGC_007` lists 4: antiSMASH's `AFUA_6G09610`, `AFUA_6G09660`
(`AFUA_6G09560`-`AFUA_6G09710`) and `AFUA_6G09770`, and `cassis.pl`'s `AFUA_6G09660`
(`AFUA_6G09630`-`AFUA_6G09785`, also its `cassis_boundaries`); the two implementations do not agree
on that anchor, and both are listed.

`tests/fixtures/antismash/` holds a real, trimmed antiSMASH 8.0.4 run (the *Aspergillus
fumigatus* Af293 gliotoxin locus) that pins both conventions; see its `README.md` for the
exact command and what was trimmed.

**A file the parser cannot read is named, never dropped silently (T149).** The JSON gives each
region's coordinates, products and KnownClusterBlast hit; the region GenBank gives its genes and
domains; with no readable JSON the parser makes one BGC per region GenBank instead. Before T149 a
file that could not be read vanished (`Parsed 5 prediction(s)` for 6 regions, or a BGC with no genes
and no warning). Now `AntiSMASHParser.run_notes()` returns one sentence per file, and the
consolidation records them in `metadata.tool_runs["antiSMASH_8"].notes` (§4.5), where the web app
shows them beside the prediction count; each also goes to the module's logger (stderr, or the
Snakemake log) as `antiSMASH: <sentence>`. The shapes (`<error>` is `<ExceptionType>: <message>` on
one line, at most 200 characters):

| What cannot be read | What the parser does | The note |
| --- | --- | --- |
| a region GenBank of a region the JSON lists (cut inside its header or feature table, bad bytes: Biopython raises `ValueError`) | keeps the BGC with the JSON's coordinates, class and KnownClusterBlast hit and `gbk_path`, with no genes, core genes or domains | `<record>.regionNNN.gbk cannot be parsed (<error>): regionNNN keeps the coordinates and class the antiSMASH JSON gives, but its genes, core genes and domains are missing` |
| the same file, empty or not GenBank (Biopython yields no record and no error) | as above | `<file> holds no GenBank record (it is empty or not a GenBank file): regionNNN keeps ...` |
| the same file, absent | as above, `gbk_path` is `None` | `<file> is not next to <report>.json: regionNNN keeps ...` |
| a region GenBank no readable JSON lists (no JSON, or the JSON itself is unreadable) | the region is dropped: it is not a BGC | `<file> cannot be parsed (<error>): the region is dropped, as no readable antiSMASH JSON lists it` |
| a CASSIS prediction of the module that cannot be used (no single-interval location, no anchor, no border gene) or tied to one region (outside every region, or over two) (T259) | the prediction is not recorded as boundary evidence; the BGCs are unchanged | `<report>.json: CASSIS prediction N of record <id> has no single-interval location ('<location>'), so it is not recorded as boundary evidence` (or `... at <location> names no anchor gene (no label qualifier) ...`, `... of anchor <anchor> names no border gene (gene_left / gene_right) ...`, `... (anchor <anchor>, <start>-<end>) lies in no antiSMASH region ...` / `overlaps regionNNN, regionMMM ...`) |
| an area entry of `areas[].subregions` that the CASSIS module does not hold (T259) | not recorded (its border genes are unknown) | `<report>.json: regionNNN of record <id> lists a CASSIS subregion of anchor <anchor> (<start>-<end>) that the CASSIS module does not hold, so it is not recorded as boundary evidence (its border genes are not known)` |
| the JSON (cut, bad bytes, empty, or a coordinate that is not a number) | reads the region GenBanks instead | `<report>.json cannot be read (<error>)` / `<report>.json is empty (0 bytes)` / `<report>.json is not a readable antiSMASH report (<error>)`, then once `the antiSMASH JSON above could not be read, so the N region GenBank file(s) were read instead: each BGC is named after its file (<record>.regionNNN), its class is the first product the GenBank records, and the products beyond the first, the protocluster count and the KnownClusterBlast hit that only the JSON holds are missing` (or `... and no region GenBank file is beside it, so no region was read`) |

When the region GenBanks are read instead and hold CASSIS `subregion` features, one more note says
what they cannot give (T259): `the N CASSIS prediction(s) were read from the region GenBank files,
which hold only the subregions antiSMASH kept in its regions: a prediction its containment filter
dropped (one lying wholly inside a larger one for the same anchor) is in the antiSMASH JSON alone`.

Output that was read whole has no note. A region GenBank cut inside its *sequence* still parses with
every feature (Biopython only warns), and the parser reads no sequence, so nothing is lost and
nothing is named. The files of a region whose GenBank cannot be read are also reported by the
consumers of `gbk_path`: the MIBiG search (`search.diagnostics`) and the BiG-SCAPE staging (T114).
To see it: `jq '.metadata.tool_runs.antiSMASH_8' results/<sample>/consolidated/fungi_bgc_consolidated.json`.

### 2.1.1 InterProScan 6.0.3.0: the member set installed at setup (T255)

`funsuite setup --tools interproscan` (`src/funsuite_bgc_np/interproscan.py`; `smips` requires the step) installs
InterProScan **6.0.3.0** (tag commit `f3dd58b`, board decision 39) on the InterPro **110.0** data into
`third_party/interproscan-6.0.3.0/` (or `FUNSUITE_INTERPROSCAN_DIR`), with **every free member** the release offers
(decision 32 as amended by 39) **but TMbed** (decision 41, card T329: measured against DeepTMHMM2 on Af293 chromosome 6, its
output was a near subset of DeepTMHMM2's for 1.4 to 1.5 times the run time, `docs/bgc_annotate.md` §14.8) and the licensed
members whose copy you installed. Nothing downloads at run time: InterProScan
6 would fetch missing data (its `DOWNLOAD` process) and Nextflow would pull missing images, so setup does both, pinned:

- the pipeline clone at the tag, refused at another commit;
- one archive per member database, md5-pinned in `INTERPROSCAN_DATA_ARCHIVES` and checked against EBI's published `.md5`,
  its sha256 recorded, unpacked as `DOWNLOAD` does (`tar -C data -zxf`) through a staging directory that is moved into place
  only once complete;
- every member image, pulled for linux/amd64 and refused unless at the digest `INTERPROSCAN_IMAGE_DIGESTS` pins;
- `licensed.conf`, the Nextflow file of `docs/licensed_applications.md` (`params.appsConfig.signalp_euk { dir; mode =
  'fast' }`), written only when SignalP 6 is installed from your copy (`signalp6`, T293), and `interpro/signalp:6.0i` then;
- `funsuite_install.json`: the applications, every archive (md5, sha256, size, unpacked size and file count, download and
  extraction seconds), every image (digest, size, pull seconds), the licensed members, the container engine.

The pre-flight (`check_tool_health("interproscan")`, `funsuite setup --check-only --tools interproscan`) verifies exactly
that set offline: the release, the recorded applications against the pinned set, every `FIND_DATABASES` directory
(`<archive>/<version>/<subdir>`), every image at its pinned digest, `licensed.conf` against the copies installed, and
Nextflow. GO terms and pathways come from the InterPro archive (`goterms*.json`, `pathways*.json`; a run passes `--goterms
--pathways`). The genome-wide run of BGC Mining that uses the install is §2.1.2 (T256).

| Member (`--applications` name) | Data archive (InterPro 110.0) | Image | Default |
| --- | --- | --- | --- |
| AntiFam | `antifam-8.0` | `interpro/hmmer:3.3` | yes |
| CATH-Gene3D, CATH-FunFam | `cath-4.3.0` (one archive, `gene3d/` and `funfam/`) | `interpro/cath:0.16.10` | yes |
| CDD | `cdd-3.21` | `interpro/cdd:1.0` | yes |
| COILS | none | `interpro/ncoils:2.2.1` | yes |
| DeepTMHMM2 (deep learning) | none (weights in the image) | `interpro/deeptmhmm2:0.1.0-ffccb76` | yes (decision 40; free for academic use) |
| HAMAP | `hamap-2026_01` | `interpro/pftools:3.2.12` | yes |
| MobiDB-lite | none | `interpro/idrpred:1.0.3` | yes |
| NCBIFAM (incl. TIGRFAMs) | `ncbifam-20.0` | `interpro/hmmer:3.3` | yes |
| PANTHER | `panther-19.0` | `interpro/panther:1.0` | yes |
| Pfam | `pfam-38.2` | `interpro/hmmer:3.3` | yes |
| PIRSF, PIRSR | `pirsf-3.10`, `pirsr-2025_05` | `interpro/hmmer:3.3` | yes |
| PRINTS | `prints-42.0` | `interpro/fingerprintscan:3.597.ebiftp` | yes |
| PROSITE-patterns, PROSITE-profiles | `prosite-2026_01` (one archive) | `interpro/pftools:3.2.12` | yes |
| SFLD | `sfld-4` | `interpro/sfld:ebiftp` | yes |
| SMART | `smart-9.0` | `interpro/smart:1.0` | yes |
| SUPERFAMILY | `superfamily-1.75` | `interpro/hmmer:3.3` | yes |
| TMbed (deep learning) | none (models in the image) | `interpro/tmbed:1.0.2` (not pinned or pulled since T329) | **no: not run** (decision 41, card T329; `interproscan.NOT_OFFERED`) |
| SignalP-Euk (licensed) | your SignalP 6 fast copy (`third_party/signalp6`), `mode = 'fast'` | `interpro/signalp:6.0i` | when your copy is installed |
| Phobius (licensed) | your Phobius 1.01 copy | `interpro/phobius:1.01` (digest pinned, not pulled) | not installable yet (card T306) |

Every run also needs `interpro/groovy:4.0.27-1` (cross-references, representative locations). Not run: SignalP-Prok (the
prokaryotic model), DeepTMHMM 1.0 (decision 40) and InterPro-N (listed by the pipeline as licensed software, absent from its
analyses table, image not published). Until card T306 a licensed member without your copy is reported "not installed
(licensed, optional until T306)" and never fails a run (decision 39). Licences: `docs/third_party_licenses.md`, section 3.4.1.

**Measured on the macOS/arm64 host** (Docker Desktop 29.7.2, 2026-10-19/20; EBI FTP at about 2.3 MB/s). Setup took
**4,075 s** (68 min) from nothing, InterProScan 6.0.2.2's four shared images and `interpro/signalp:6.0i` being already
present.

| Archive | Compressed | Unpacked | Files | Download + extraction |
| --- | ---: | ---: | ---: | ---: |
| `cath-4.3.0` (Gene3D 4.9 GB, FunFam 14 GB) | 2,731 MB | 20.16 GB | 4,331 | 1,117 s + 12.7 s |
| `panther-19.0` | 1,095 MB | 4.87 GB | 78,416 | 506 s + 11.8 s |
| `superfamily-1.75` | 993 MB | 2.79 GB | 11 | 466 s + 3.6 s |
| `ncbifam-20.0` | 432 MB | 2.86 GB | 1 | 217 s + 2.0 s |
| `pfam-38.2` | 410 MB | 2.25 GB | 2 | 214 s + 2.0 s |
| `cdd-3.21` | 504 MB | 1.13 GB | 103 | 195 s + 1.5 s |
| `pirsf-3.10` | 100 MB | 0.61 GB | 2 | 46 s + 0.5 s |
| `pirsr-2025_05` | 67 MB | 0.43 GB | 2 | 29 s + 0.3 s |
| `smart-9.0` | 32 MB | 0.16 GB | 1,323 | 14 s + 0.3 s |
| `interpro-110.0` | 11 MB | 0.12 GB | 6 | 5.5 s + 0.1 s |
| `hamap-2026_01` | 18 MB | 0.09 GB | 2,394 | 8.6 s + 0.4 s |
| `prints-42.0` | 8 MB | 0.06 GB | 2 | 3.2 s + 0.1 s |
| `sfld-4` | 9 MB | 0.05 GB | 3 | 5.0 s + 0.1 s |
| `prosite-2026_01` | 8 MB | 0.03 GB | 1,422 | 3.4 s + 0.3 s |
| `antifam-8.0` | 3 MB | 0.02 GB | 1 | 1.8 s + 0.1 s |
| **15 archives** | **6.42 GB** | **35.6 GB** | **88,019** | **2,830 s + 35.8 s** |

| Image | Pulled (compressed) | On disk (Docker) | Pull time |
| --- | ---: | ---: | ---: |
| `interpro/deeptmhmm2:0.1.0-ffccb76` | 6.05 GB | 16.7 GB | 579 s |
| `interpro/tmbed:1.0.2` | 6.03 GB | 16.5 GB | 555 s |
| `interpro/signalp:6.0i` (licensed member) | 1.89 GB | 5.54 GB | present |
| `interpro/panther:1.0` | 0.26 GB | 1.0 GB | 13 s |
| `interpro/groovy:4.0.27-1`, `interpro/smart:1.0`, `interpro/hmmer:3.3`, `interpro/pftools:3.2.12` | 0.56 GB | 1.98 GB | present (shared with 6.0.2.2) |
| `interpro/cath:0.16.10`, `interpro/sfld:ebiftp`, `interpro/fingerprintscan:3.597.ebiftp`, `interpro/ncoils:2.2.1`, `interpro/idrpred:1.0.3`, `interpro/cdd:1.0` | 0.75 GB | 2.94 GB | 3–14 s each |
| **14 images** | **15.5 GB** | **44.6 GB** | |

So a complete install needed about **36 GB** under `third_party/` and **45 GB** in the container engine; FunFam (14 GB) and
the two deep-learning images (33 GB on disk) dominated, as expected. Since card T329 TMbed's image is not pulled: 13 images,
about 9.5 GB to pull and 28 GB in the engine (an `interpro/tmbed:1.0.2` a host pulled before is left where it is; a
`funsuite_install.json` written before lists TMbed, which no run asks for, and the next `funsuite setup --tools
interproscan` rewrites it without downloading or pulling anything). The pre-flight of the complete install takes about 4 s.

**Verified offline** on the first 50 proteins of NC_007199.1 (18,099 residues; Af293 chromosome 6), 2026-10-20: every
installed member (the 20 free ones and SignalP-Euk from the user's copy, through `licensed.conf`), `--goterms --pathways`,
`--no-matches-api`, `NXF_OFFLINE=true`, and every container started with `docker.runOptions = '--network none'` (a
verification-only Nextflow config, so a download at run time would have failed its task). No `DOWNLOAD` task ran; 25
container tasks, all exit 0; 2,923 s with `--max-workers 3 --cpus 2` under amd64 emulation (TMbed 593 s, Gene3D 471 s,
DeepTMHMM2 394 s, PANTHER 383 s, NCBIFAM 340 s, Pfam 306 s, FunFam 116 s, SignalP 6 95 s; the rest under 80 s each). The
TSV holds 513 matches on 48 of the 50 proteins, from 18 members (AntiFam, HAMAP and SFLD ran and matched nothing), 77 rows
with GO terms and 108 with pathways; SignalP 6 called 8 signal-peptide rows, DeepTMHMM2 162 topology rows and TMbed 76. The
memory needed is the deep-learning members' (`mem_high`, 8 GB each): the run gave the local executor 8 GB (`executor.memory`)
so that two of them never ran together on a Docker Desktop VM of 8.3 GB; TMbed peaked at 5.8 GB.

### 2.1.2 The InterProScan run: genome-wide in BGC Mining (T256), on the BGC proteins in BGC Annotate since decision 41 (T316)

**What moved, and why (decision 41, the user, 2026-10-20: "InterProScan must be run only on BGC proteins (from all BGC mining
tools).").** T256 made InterProScan the first tool of BGC Mining, once per sample over every protein of the genome (decision 32),
with SMIPS reading that run and adding its anchor genes to the consolidation. Measured below, that run costs about 8 h for the
1,248 proteins of Af293 chromosome 6 and two to three and a half days for a whole fungal genome on this host, two thirds of it in
the deep-learning members, while every consumer of the run (BGC Annotate's `interproscan_ingest`, `localization`,
`transcription_factors`, since T277 `catalytic_integrity` and since T278 `p450`) reads only the proteins of the consolidated BGCs (decision 38: no flanks). Since T316:

- **BGC Mining runs no InterProScan and no SMIPS.** `interproscan` and `smips` left its tool lists (`base.STEP_TOOL_ORDER`, the
  package registry, `funsuite bgc-mining --tools`, `tools.bgc_mining`, the web launcher's cards), the Snakemake rules
  `interproscan` and `smips_mining` are gone, and each of those places refuses the two names, saying why. The consolidation has
  no SMIPS parser any more, so SMIPS adds no SMIPS-only BGC; `cassis.anchors_from_smips` is `false` again (T260 had made SMIPS's
  anchors standalone CASSIS's default) and `true` is refused: standalone CASSIS stays opt-in with the anchors you give. T260's
  skip of the anchors antiSMASH's own CASSIS seeded is unchanged.
- **BGC Annotate runs InterProScan on the proteins of the consolidated BGCs, as its annotator `interproscan_ingest`** (the union of
  every BGC Mining tool's BGCs, BGC Annotate's scope, `docs/bgc_annotate.md` §1 and §12): one InterProScan run per chunk of the
  runner, with every member the install holds (the deep-learning ones included), GO terms and pathways, cached per protein
  (sequence key), so a re-run with nothing changed starts no InterProScan and a scope that gained proteins searches only those;
  Chemical Structure, which runs beside BGC Annotate, is not delayed. SMIPS runs on each chunk's run (the rows of its five members,
  `cassis.run_smips_on_interproscan_run`), and its anchor calls on the BGC genes are `miner_core_call` evidence. The run of the
  scope is assembled in `bgc_annotate/interproscan/` (the record below, in the same layout), which `localization`,
  `transcription_factors`, `catalytic_integrity` and `p450` read in the same step run. A container engine stays a requirement of a default run, now of BGC Annotate:
  its pre-flight (`interproscan` and `smips` in `required_tools_for_step("bgc_annotate")`: the CLI, the `onstart` gate, a web job,
  the launcher's BGC Annotate status) stops a run whose engine does not answer.
- **`funsuite interproscan` stays** as the standalone command over the proteome of a genome (`results/<sample>/interproscan/`, this
  section's run, `--skip-deep-learning` included), and `funsuite smips --interproscan-run` can read it; neither is part of a
  pipeline run.

The measurement of the run of the BGC proteins of Af293 chromosome 6 is `docs/bgc_annotate.md` §12.8. The rest of this section is
T256's genome-wide run, which `funsuite interproscan` still makes; `run_interproscan_on_proteins` is the one run both use.

T256's paths were `funsuite interproscan` (alone), the `interproscan` tool of `funsuite bgc-mining`, the Snakemake rule
`interproscan` and the first card of a web job; only the first remains.

- **Proteins.** One per gene identifier, the CDS's `locus_tag` (else `gene`, `ID`, `Name` or `protein_id`), from its `/translation`
  or the translation `genome_io.derive_cds_translation` gives, the longest isoform, a terminal `*` stripped: the proteome SMIPS has
  always sent, written to `results/<sample>/interproscan/proteins.fasta`; its sha256 (of `>id\nsequence\n` per protein) is recorded.
- **Command.** `build_interproscan_command` with every member the install holds (`interproscan.expected_applications`: the 19 free
  members FunSuite runs, TMbed not among them since T329, plus SignalP-Euk when your licensed copy is installed, through `licensed.conf`), `--goterms --pathways`,
  `--formats json,tsv`, `--outprefix interproscan`, `--cpus N --max-workers N` (N the CPU count: each multithreaded task gets them
  all, one at a time), `--no-matches-api`, `NXF_OFFLINE=true`, and a Nextflow config FunSuite writes beside the outputs
  (`funsuite_run.config`): a raw trace of every task, `docker.runOptions` / `podman.runOptions` = `--network none` (a task that
  tried to download would fail; nothing does), and `executor.memory` = the engine's memory (`docker info`'s `MemTotal`), never less
  than the 8 GB that DeepTMHMM2's tasks ask (`mem_high`; TMbed's asked the same before T329), so the VM of Docker Desktop (8.3 GB
  here) never gets two of them at once. An engine with less than 8 GiB gets that budget anyway, which the record
  (`scheduling.executor_memory_floored`) and the progress now say (T482), and an engine below DeepTMHMM2's measured need
  (`bgc_annotate.deeptmhmm2_min_engine_memory_mb`, 7,680 MiB) is refused by the pre-flight, see below.
- **Record.** `<sample>_interproscan_run.json` (`docs/data_dictionary.md` §0d): the release, data and image digests, the engine
  and Nextflow, the proteome, the parameters, the members that ran and every other one with why (a licensed copy not installed, a
  deep-learning member left out, not asked for, not run by FunSuite), the scheduling, the command and its times, and what the
  outputs hold (rows per analysis, rows with GO terms and pathways, task time and peak memory per member, and since T326 what
  TreeGrafter gave the PANTHER matches, `results.panther`, with the TreeGrafter script the run used,
  `tool_version.treegrafter_script_sha256` and, since T343, its upstream commit, `treegrafter_script_commit`: see *PANTHER
  subfamilies* below). A directory is reused when the record shows a finished run with the same members and options on the
  same proteome (the CPU count aside) and, when PANTHER ran, the install's TreeGrafter script (T343: a run made with the
  release's script is run again once setup has put the fix in place).
- **Pre-flight** (`interproscan.prepare_interproscan`: `funsuite interproscan`; since T316 also `funsuite bgc-annotate`, the
  `onstart` gate and a web job through `check_tool_health("interproscan")`): the install, the data and every image of the members
  asked for, the licensed configuration, Nextflow, and **the container engine**, which must answer: a stopped Docker Desktop fails
  with `'docker info' failed: ...` and `Start Docker Desktop (open -a Docker) ...`, before anything runs. Since T482 a run with
  DeepTMHMM2 also needs an engine that reports at least 7,680 MiB (`docker info`'s `MemTotal`, `podman info`'s `host.memTotal`):
  a smaller one is refused naming that number, and the run's record says whether the images ran emulated (`scheduling.emulated`,
  `engine_architecture`, `image_platforms`) and keeps DeepTMHMM2's own predictions, checked protein by protein
  (`results.deeptmhmm2`; `docs/bgc_annotate.md` §12.9). A container engine is
  therefore a requirement of the default pipeline (decision 32; of BGC Annotate since decision 41). When PANTHER is among the
  members asked for (it is in the default set), the pre-flight also requires upstream's fixed TreeGrafter script in the
  pipeline and refuses the release's own, or any other, naming `funsuite setup --tools interproscan` (card T343, *PANTHER
  subfamilies* below; until T343 the release's script was a note of the health, never a failure).
- **`--skip-deep-learning`** (`funsuite interproscan` only since T316; `interproscan.skip_deep_learning` and `funsuite bgc-mining
  --interproscan-skip-deep-learning` went with the BGC Mining run) leaves out DeepTMHMM2 and SignalP 6 (TMbed, run until T329,
  is not run at all now); the record lists them as left out. BGC Annotate's run of the BGC proteins always runs them (decision 41: every installed member).
- **Nextflow** stays in `funsuite-smips` (`FUNSUITE_SMIPS_ENV`; BGC Annotate reaches it there, and so did T256's Snakemake rule
  through `workflow/envs/smips.yaml`): that env
  already holds Nextflow 26.04.3 and Java 17, `smips` requires the `interproscan` setup step so the two are always installed
  together, and a separate env would make every host build one more environment for the same two packages.

**Measured on the macOS/arm64 host** (2026-10-20; Docker Desktop 29.7.2, VM of 8.3 GB and 10 CPUs, member images linux/amd64 under
emulation; `--cpus 4`; every installed member: the 20 free ones and SignalP-Euk from the user's copy) on Af293 chromosome 6
(NC_007199.1: 1,248 proteins, 629,053 residues). The run ended with exit status 0 and 133 tasks (0 failed). Its wall time was
**about 8.0 h** (02:36:49 to 12:22:22, less 1 h 43 min during which the run was frozen at the user's request (`SIGSTOP`, `docker
pause`), which only one TMbed task spanned and which is subtracted below); the tasks ran one at a time (each takes the 4 CPUs, and a deep-learning task the
whole executor memory), so the wall time is the sum of their times, 8.1 h:

| Member (pipeline label) | Task time | Peak memory of one task |
| --- | ---: | ---: |
| TMbed (13 chunks) | 181 min | 7.7 GB |
| DeepTMHMM2 (13 chunks) | 132 min | 7.4 GB |
| CATH: FunFam 67 min, Gene3D 28 min | 96 min | 0.1 GB |
| PANTHER (with TreeGrafter) | 20 min | 0.4 GB |
| SignalP 6 fast (SignalP-Euk) | 18 min | 3.2 GB |
| NCBIFAM, Pfam, SUPERFAMILY | 8, 7, 5 min | 0.3-0.5 GB |
| HAMAP, PRINTS, PROSITE profiles | 4, 4, 3 min | up to 1.5 GB (PRINTS) |
| MobiDB-lite, PROSITE patterns, CDD, PIRSF, PIRSR, SMART | 1-2 min each | under 0.3 GB |
| SFLD, AntiFam, COILS, input and output steps | under 1 min each | |
| **Total** | **488 min (8.1 h)**, the deep-learning members **331 min (68 %)** | Docker: 7.1 GiB at most; Nextflow on the host: 2.3 GB |

(FunFam's last chunk shared the CPUs with a 37-protein verification run for its last 15 minutes; TMbed's first chunk is counted
without the pause.) The outputs: `interproscan.tsv` 55 MB (20,237 rows on 1,208 proteins; 3,376 rows with GO terms, 5,865 with
pathways; DeepTMHMM2 3,779 rows, MobiDB-lite 3,340, Pfam 1,718, TMbed 1,577, Gene3D 1,486, PIRSR 1,385, SUPERFAMILY 1,185, PANTHER
1,068, FunFam 820, PRINTS 812, PROSITE profiles 693, SMART 661, CDD 580, COILS 342, PROSITE patterns 341, NCBIFAM 171, SignalP 96,
PIRSF 79, SFLD 53, HAMAP 51) and `interproscan.json` **384 MB**.

**Extrapolated to the nine genomes of `data/genomes/`** by their residues (the run's cost follows sequence length), on this host
at `--cpus 4`:

| Genome | Proteins | Residues | × chr. 6 | Every member | Without the deep-learning members |
| --- | ---: | ---: | ---: | ---: | ---: |
| NC_007199.1 (measured) | 1,248 | 629,053 | 1.00 | 8 h | 3 h |
| NC_007194.1 | 1,642 | 821,583 | 1.31 | 11 h | 3 h |
| GCA_014839625.1 | 8,173 | 4,243,164 | 6.75 | 54 h (2.3 d) | 18 h |
| GCA_001641265.1 | 9,405 | 4,143,600 | 6.59 | 53 h (2.2 d) | 17 h |
| GCF_000002655.1 (Af293) | 9,823 | 4,860,996 | 7.73 | 62 h (2.6 d) | 20 h |
| GCF_000219625.1 | 10,941 | 4,791,524 | 7.62 | 61 h (2.6 d) | 20 h |
| Redulis_NMJ514 | 13,078 | 5,556,076 | 8.83 | 71 h (3.0 d) | 23 h |
| GCF_000585535.1 | 13,421 | 6,279,492 | 9.98 | 80 h (3.3 d) | 26 h |
| Palbidus_MPD161 | 13,836 | 6,241,625 | 9.92 | 80 h (3.3 d) | 26 h |
| **The nine** | | | | **480 h (20 days)** | **156 h (6.5 days)** |

A whole fungal genome therefore spends two to three and a half days in this run on this host before antiSMASH starts, two thirds
of it in the deep-learning members, whose evidence only BGC Annotate's localization card reads, for the BGC genes only (T275,
decision 38); its JSON reaches about 4 GB. That is why decision 41 (card T316, above) moved the run to the BGC proteins. Not measured: a native
linux/amd64 host (no emulation), more CPUs per task, a GPU (`--use-gpu` is never passed).

The extrapolation is linear in residues, which holds for the deep-learning members (TMbed 8.7 s and DeepTMHMM2 6.3 s per
protein on chromosome 6, 9.4 s and 8.4 s on 37 proteins) and overestimates the HMM members, whose start-up does not scale
(on 37 proteins FunFam and Gene3D took 11 min together, NCBIFAM 7 min).

**Since card T329 (decision 41) TMbed is not run.** The run above, without TMbed's 181 min, is 307 min (5.1 h) of tasks, the
deep-learning members 150 min (49 %); the "Every member" column above shrinks by the same share, to about 63 % (NC_007199.1 about
5 h, the nine about 300 h). Why TMbed left, measured on this run's predictions: `docs/bgc_annotate.md` §14.8.

**The three paths of T256, run for real** (2026-10-20, T256's code against the installed InterProScan; since T316 only
`funsuite interproscan` and `funsuite smips --interproscan-run` remain):
`funsuite interproscan` on the 37 proteins of a 120 kb slice of chromosome 6 around the gliotoxin cluster with every member
(21, SignalP-Euk through `licensed.conf`): exit status 0 in 2,801 s, 497 matches on 35 proteins from 20 analyses, the record as
§0d describes it, the task directories removed; `funsuite smips --interproscan-run` on it: 133 rows of its five members for 31
proteins, 364 rows of the other members left out, the two NRPS anchors (AFUA_6G09610, AFUA_6G09660) the earlier SMIPS runs of this
slice found. The Snakemake rules `interproscan` (`interproscan.skip_deep_learning: true`: 18 members, the three deep-learning ones
recorded as left out) and `smips_mining` (the run's directory as its input, `--interproscan-run`) on the same slice: 1,590 s,
the same anchors, `anchor_genes.csv` byte-identical to the one from the run with every member. With the Docker daemon not
answering (`DOCKER_HOST` pointed at nothing) the `onstart` gate and `funsuite interproscan` stop before any job with `'docker
info' failed: ... Start Docker Desktop (open -a Docker) ...`. The web launcher, rendered against a server whose InterProScan is
ready, shows the InterProScan card first and ticked, SMIPS ticked and reading "the InterProScan run of this job", and blocks the
start ("SMIPS reads the InterProScan run of this job: select InterProScan too, or upload an InterProScan TSV for SMIPS.") when
InterProScan is unticked.

**SMIPS on the run, against SMIPS's own InterProScan run (T255's, the five members alone).** The run's rows of SMIPS's five members
for the genome's proteins are 4,076, the same 4,076 rows as SMIPS's own run (columns 1-10, 12 and 13; column 11 is the date, and
the genome-wide run fills the GO terms and pathways of columns 14 and 15, which `smips.pl` never reads). `smips.pl` on them writes
**the same `anchor_genes.csv`, byte for byte** (the anchor genes and their types), and an `anchor_gene_domains.csv` with the same
rows whose order differs within some genes: InterProScan writes a protein's matches member by member in an order that depends on
the members run (Pfam first in the genome-wide run, SMART first in SMIPS's own), and `smips.pl` lists a gene's domain hits in the
order it reads them. No anchor, type or domain changed.

**PANTHER subfamilies: InterProScan 6.0.3.0's own TreeGrafter script assigns none (card T326, diagnosed 2026-10-21); setup
installs upstream's fix in its place (card T343, decision 42).** InterProScan gives a PANTHER match
its **subfamily** with TreeGrafter (`modules/panther/main.nf`: `SEARCH_PANTHER`, `PREPARE_TREEGRAFTER`, then `RUN_TREEGRAFTER`,
`treegrafter.py --threads N panther.json Tree_MSF > epang.tsv` in `interpro/panther:1.0`, then `PARSE_PANTHER`), and the JSON then
writes the subfamily as the match's `model-ac` (`PTHR24305:SF162`) with `ancestralNode` and `graftPoint`. Every run on this host
had none: T256's genome-wide run (1,065 PANTHER matches), T316's run of the 177 BGC proteins (149 matches) and the product runs
all carry the family as `model-ac` and a null `ancestralNode`. **The cause is upstream's script, not FunSuite's install and not
the amd64 emulation:**

- *Reproduced* with `-profile docker` (Docker Desktop 29.7.2, the image under emulation) on four Af293 P450s (AFUA_6G08460,
  AFUA_6G09730, AFUA_6G09760, AFUA_6G13940; PANTHER alone, `--cpus 2`, 4.7 min): `RUN_TREEGRAFTER` ended with exit status 0 in
  0.7 s, `epang.tsv` empty, and the task's `epa_info.log` (EPA-ng v0.3.8) ends with `ERR  The reference and query alignment
  files do not seem to have the same alignment width! (493 vs. 206074). Are the query sequences not aligned?`.
- *Why.* `bin/treegrafter.py` of the release (lines 45-49) takes the "expected length of the sequence" as the sum of every
  non-header line of `Tree_MSF/<family>.AN.fasta`, which is the family's whole reference alignment, not one sequence of it: for
  PTHR24305 that is 418 sequences of width 493, so the query is padded to 418 × 493 = 206,074 columns and EPA-ng refuses it.
  `treegrafter.py` sends EPA-ng's output to `/dev/null` and prints a placement only when EPA-ng succeeds, so the task succeeds
  with nothing (T268's "431 vs. 85769" is the same arithmetic: 199 × 431).
- *The data are right.* The `panther-19.0` archive `funsuite setup` installed is the one pinned (md5 and sha256 recorded, 78,416
  files, 4.9 GB unpacked); `Tree_MSF/` holds 62,732 files, four per family (`.AN.fasta`, `.bifurcate.newick`, `.newick`,
  `.tree`) for all 15,683 families, the layout the script reads, and each of the 15,683 `.AN.fasta` is a rectangular
  alignment (one width for every sequence) of at least two sequences (up to 3,226, PTHR11654): the script's sum exceeds the
  width for **every** family, so no PANTHER match of any protein can be placed.
- *The image under emulation is right.* The same run with upstream's fixed script (commit 3c7942b of ebi-pf-team/interproscan6,
  "Fix panther alignment width", 2026-09-28: it reads the width of the first sequence only), from a scratch copy of the pipeline
  and on the same installed data and image, gave TreeGrafter the same `panther.json` byte for byte and placed all four:
  PTHR24287:SF5, PTHR46206:SF10, PTHR24305:SF162 and PTHR46206:SF6, each with its `ancestralNode` (AN49, AN52, AN157, AN7) and
  `graftPoint`.
- *Upstream.* The script came with commit fb37a01 ("Consolidate PANTHER", 2026-04-10) and is the same file (sha256
  `bf30c68a…`) in 6.0.1, 6.0.2, 6.0.2.1, 6.0.2.2 and 6.0.3.0; 6.0.0 ran TreeGrafter another way. The fix is pull request #360
  ("Fix panther align", open since 2026-10-02), which upstream holds for the PANTHER 20.0 release, so no release carries it.

**Upstream's fix, installed at setup (card T343, board decision 42, the user's choice of 2026-10-21).** `funsuite setup --tools
interproscan` (`interproscan.bootstrap_interproscan`, `_install_treegrafter_fix`) replaces the clone's `pipeline/bin/treegrafter.py`
with the file of commit `3c7942bd927886987d52f1dec06bf46a03521366` of ebi-pf-team/interproscan6, downloaded from
`raw.githubusercontent.com` at that commit and refused unless it is 4,815 bytes with sha256
`660ae901220d8430deec3830175960af2743276f88344bc2ccf5ab6a06fb2e1a` (the download goes to a temporary name beside the script and is
moved into place with the script's mode, 755: `RUN_TREEGRAFTER` runs it by name, `treegrafter.py`, from the pipeline's own
`bin/`, Nextflow's project `bin/` directory, inside `interpro/panther:1.0`). It is the only file of the release FunSuite changes, and the only
change the commit makes to it is the one above (`get_alignment_width`: the expected query length is the width of the first
sequence of the alignment); pull request #360's head (`67ba715`, 2026-10-05) carries the same file byte for byte, and also
changes `modules/panther/main.nf` (a tie-break on the E-value when two PANTHER families or locations score alike), which
FunSuite does not take. Apache-2.0, like the whole pipeline (the repository's `LICENSE`; the file has no header of its own;
`NOTICE`, `docs/third_party_licenses.md` §3.4.1); the repository ships no copy of it. The clone's `HEAD` stays the release's
commit (`git status` shows the one modified file), so `_install_interproscan_pipeline`'s commit check is unchanged.
`funsuite_install.json` records it (`treegrafter_script`: the script path, commit, URL, pull request, licence, sha256, size,
the release's sha256 it replaced and when it was put there). A script that is already the fix is kept; one that is neither the
release's (`bf30c68a…`) nor the fix is refused (the clone was changed by hand: remove it and rerun setup), and so is a download
of any other size or sha256 (the release's script is then kept). An install made before T343 is incomplete for setup, which
puts the script in place, rewrites the record and fetches no archive or image again.

**The pre-flight** (`interproscan.treegrafter_script_problem`, in `check_interproscan`'s `interproscan_pipeline` item: `funsuite
setup --check-only`, `funsuite interproscan`, `funsuite bgc-annotate`, the Snakemake `onstart` gate, a web job) refuses a run
with PANTHER among its members unless the install's script is the fix, naming `funsuite setup --tools interproscan`; a run
without PANTHER (SMIPS's five members, for one) does not need it. Nothing is downloaded at run time. Every run records the
script it used (`tool_version.treegrafter_script_sha256` and `treegrafter_script_commit`, §0d of `docs/data_dictionary.md`)
and `results.panther` (`interproscan.PantherSubfamilies`: the PANTHER matches, the sequences, how many TreeGrafter placed
(`ancestralNode`) and gave a subfamily (`model-ac` `PTHR<n>:SF<n>`), the distinct subfamilies, a `status` (`assigned`,
`none_placed`, `no_subfamily`, `no_match` or `not_run`), a `statement` and, when nothing was placed by the release's script, its
`known_cause`, which only a run made before T343 can name now), and a run that placed none says so in its progress. BGC
Annotate repeats it (`docs/bgc_annotate.md` §12), puts the script in its cache key (so a tree annotated before T343 runs
InterProScan once more on every BGC protein, §12.6 there) and writes a note when nothing was placed. A PANTHER family is
unaffected: it comes from `hmmsearch`, not from TreeGrafter. `funsuite interproscan` reuses a finished run only when PANTHER
ran with the install's script.

**Measured** (2026-10-21, the author's host, Docker Desktop 29.7.2, `interpro/panther:1.0` under amd64 emulation, the worktree's
code): the setup step on a scratch copy of the installed `third_party/interproscan-6.0.3.0` (its `pipeline/` copied, its
`data/` linked to the real one, which the pre-flight showed complete): the release's script replaced (sha256 `bf30c68a…` to
`660ae901…`), the record rewritten, nothing else fetched, 5.6 s; a second setup left it alone (0.6 s); `funsuite setup
--check-only --tools interproscan` refused the install before the step (exit 1, naming the setup step) and called it ready
after. Then PANTHER alone on the four Af293 P450s of T326's reproduction, through `run_interproscan_on_proteins`
(`-profile docker`, `--cpus 2`, 380 s wall, `SEARCH_PANTHER` 329 s beside another InterProScan run on the same Docker VM):
`RUN_TREEGRAFTER` ended with exit status 0 in 1.3 s and placed all four, the subfamilies and nodes T326's scratch run had
given: AFUA_6G08460 `PTHR24287:SF5` (node AN49), AFUA_6G13940 `PTHR46206:SF10` (AN52), AFUA_6G09760 `PTHR24305:SF162`
(AN157), AFUA_6G09730 `PTHR46206:SF6` (AN7), each with its `graftPoint`; `results.panther` `assigned`, 4 of 4 matches with a
subfamily, `known_cause` null, `treegrafter_script_commit` `3c7942b…`. Card T344 then ran PANTHER alone on the 177 BGC proteins of NC_007199.1 the same way (`--cpus 6`, 649 s wall, `SEARCH_PANTHER` 492 s,
`RUN_TREEGRAFTER` 90 s): `results.panther` `assigned`, 149 matches on 149 sequences, 143 placed, 142 with a subfamily (140
distinct), the seven others on genes that are no P450; all six P450s are placed (the four above, GliC AFUA_6G09670 `PTHR24303:SF31`
and Pyr9 AFUA_6G13945 `PTHR46206:SF3`), and 73 matches carry PANTHER GO terms, none of them a P450's (`docs/bgc_annotate.md` §22.11). The upstream report T326 drafted (for the maintainer to send as a comment on pull request #360) is in that
card's Outcome (`docs/remediation/tasks/T326-*.md`).

### 2.2 Pre-Consolidation Homology & Syntenic Clustering
Before candidate BGCs are merged into consensus clusters, two global analyses run across all candidate BGCs:
Both are verified before the first prediction is read (T118): `funsuite consolidate` and `funsuite bgc-mining` (unless `--no-consolidate`) run the pre-flight of `mibig_blast` and `bigscape` (and `corefinder` with `--run-corefinder`) against the database directory the run will use (`--mibig-dir`), the web runner does the same, and the Snakemake `onstart` gate verifies them whenever `consolidate` is in `tools.bgc_mining`, even when `mibig_blast` / `bigscape` are not (the `bgc_consolidation` rule makes both searches itself), so a missing DIAMOND, KnownClusterBlast database, Pfam file or BiG-SCAPE environment stops the run up front instead of after the first search. One helper, `setup_tools.required_tools_for_consolidation`, names them for all four paths; a search that is skipped (`--skip-mibig-blast` / `--skip-bigscape`, `consolidation.skip_mibig_blast` / `skip_bigscape`) is not verified. The rule never passes `--run-corefinder`, so CoreFinder is gated only through its own `tools.bgc_mining` entry.
1. **MIBiG DIAMOND search (antiSMASH KnownClusterBlast scoring)**:
   - Searches the proteins of every candidate BGC that has no MIBiG hit (antiSMASH regions keep antiSMASH's own KnownClusterBlast hit) against antiSMASH's KnownClusterBlast MIBiG database, with the real DIAMOND blastp and antiSMASH's options. FunBGCeX BGCs are searched like any other (T134): the "Similar BGC" FunBGCeX writes is an entry of the FunBGCs database (`FBGC#####`, `FPROT#####`), not a MIBiG hit, so the parser keeps it in its own field (`funbgcs_similar_bgc`, [`docs/data_dictionary.md` §5.A](data_dictionary.md#a-sub-entity-funbgcssimilarbgc-consolidatedbgcfunbgcs_similar_bgc)) and `mibig_top_hit` only ever holds a MIBiG accession. Before T134 the parser stored the entry as `mibig_top_hit` and the search skipped those BGCs (43 of the 57 FunBGCeX BGCs of Af293).
   - Ranks the reference clusters with antiSMASH 8.0.4's KnownClusterBlast scoring, ported line by line (Blin et al., *Nucleic Acids Research*, 2025, 53(W1): W32–W38, DOI [10.1093/nar/gkaf334](https://doi.org/10.1093/nar/gkaf334)); every hit carries `method: upstream:antismash-kcb-algorithm@8.0.4`. See [§5](#5-mibig-knownclusterblast-scoring).
   - `--evalue` (default 1e-5, antiSMASH's value), `--cpus` and `--mibig-dir` on `funsuite mibig-blast` are forwarded to DIAMOND and to the database lookup. The search inside consolidation takes the same E-value from `--mibig-evalue` on `funsuite consolidate` / `funsuite bgc-mining`, and the `bgc_consolidation` rule passes `mibig_blast.evalue`, the key of the `mibig_blast` rule (T62; it was fixed at 1e-5 before). It takes the same database from `--mibig-dir` on `funsuite consolidate` / `funsuite bgc-mining`, and the rule passes `mibig_blast.database_dir` as its `mibig_db_dir` param (T98; before, only the `FUNSUITE_MIBIG_DIR` exported by `onstart` reached it, which a cluster executor may not pass on).
   - Standalone: `funsuite mibig-blast <sample results> --output-dir <dir>` (Snakemake `mibig_blast`: `mibig_blast.evalue` / `mibig_blast.database_dir` in `config/config.yaml`) parses the tools' predictions and locates the genome exactly as consolidation does (every tool directory under the sample is read, a leftover one of an earlier run included, unless `--only DIR[,DIR...]` names the directories to read, T148: the meaning it has on `funsuite consolidate` (T146, §4.4) and `funsuite bigscape` (T133); a directory that is missing or outside the sample is an error naming it, before the pre-flight and any work; the names are recorded as `search.only` of the summary; the `mibig_blast` rule passes the mining directories it declares, `get_primary_mining_dirs`), runs the search and writes only `<sample>_mibig_blast.tsv` and `<sample>_mibig_blast.json` into `<dir>` (default `<sample results>/mibig_blast`), also when no BGC needed a search. It runs no consensus merge and writes no `consolidated/` set, the declared output of `funsuite consolidate` and `bgc_consolidation` (T73). A MIBiG error (database, `diamond`, the search, an unknown reference cluster) fails the command and the rule with a non-zero exit, and fails consolidation too (§6); `--skip-mibig-blast` / `consolidation.skip_mibig_blast` consolidates without the search.
   - Inside consolidation (T98): the summary goes to the consolidation's own output, `consolidated/<sample>_mibig_blast.tsv` / `.json`, never to `<sample results>/mibig_blast/`, which belongs to `funsuite mibig-blast` and the `mibig_blast` rule (before T98 consolidation rewrote the rule's files there, and created the directory when that rule was not run). Consolidation only reads that directory: every summary JSON records the search that made it (`search`: `method`, `record_format`, `evalue`, `database_dir`, `data_version`, the SHA-256 of `proteins.dmnd` and `clusters.txt`, `query_proteins` and `queries_sha256`, the SHA-256 of every query id and translation plus each BGC's core genes), and when `<sample results>/mibig_blast/<sample>_mibig_blast.json` records the same search (equal `method`, `record_format` (T164), `evalue`, `data_version`, both database hashes and `queries_sha256`; the directory path and thread count are not compared), consolidation takes its rankings and does not run DIAMOND again (`reused_from` names that file). Any other summary there (another E-value, database or set of predictions, or one written before T98 without `search`) is reported with the reason (`Not reusing the MIBiG search of …: its search differs in evalue`) and consolidation searches itself. The directories the queries were read from (`search.only`, written by `funsuite mibig-blast --only`, T148) are provenance and not part of the key: the rankings are a function of the queries, so a summary made from other directories that gave the same queries is reused, and one made from the same directories that gave others is not; when the queries differ, the reason names the recorded scope (`its search differs in queries_sha256 (it searched the predictions of --only antismash)`). A summary without `search.only` (written before T148, or by a run without `--only`) is therefore reused exactly when its queries, database and E-value match, as before T148. Both commands search the same candidates (the predictions that carry a span, T108; `mibig_blast_sample` used to search every prediction it read), so with `--only` on both, the rule's directories and consolidation's (those plus `corefinder/`, `mibig_blast/` and `bigscape/`, which are never read as predictions), the two searches are the same and consolidation reuses the rule's summary even with a leftover directory on disk. In Snakemake `bgc_consolidation` depends on the `mibig_blast` output when that rule is active, so the search runs once per sample; rerunning either rule leaves the other's files untouched.
   - Which hit names a BGC (T479, board decisions 56 and 58; data dictionary §5, `docs/bgc_annotate.md` §13.9): KnownClusterBlast's similarity counts a reference gene once however many query genes hit it and reads "100 %" from one hit of a one-gene reference, so beside antiSMASH's unchanged `similarity` and `score` the consolidation judges the rank-1 hit of each tool prediction for each BGC (`consolidation/mibig_label.py`, run by `merger.judge_mibig_hits`): the reference's gene count (`ref_genes_total`, new in the hit record, which makes the summary's `record_format` 3: a summary written before is searched again), the coverage metrics, a one-to-one similarity (a maximum bipartite matching of the hit's own gene pairs, `scipy.sparse.csgraph.maximum_bipartite_matching`) and `label_eligible` (at least 3 reference genes, a core gene hit, at least 20 % of the genes of the BGC's **core extent** hit (T503, board decision 61: the floor is read over the core extent, not over the envelope, the union of the tools' spans, which on Af293 vetoed four clear analogues; the consolidation computes the core before the analogue, a hit records both counts, `query_genes_in_bgc` and `query_genes_in_core`, and a BGC with no core is not assessable), at least 50 % of the reference's genes matched one-to-one; `"borderline"` exactly at 50 %; `TOOL_DEFAULTS["bgc_annotate"]` `mibig_label_*`, recorded as `metadata.mibig_label_rule`). The BGC's `mibig_top_hit` is the hit that may name it with the highest KnownClusterBlast score; with none that may it is the best hit as evidence (`label_eligible` `false`, `known_cluster` `weak_similarity`: it names nothing). Each part of a split BGC is judged on its own genes, and a hit that pairs none of them is no hit of that part. Chemical Structure's `analog_hit` lists no hit that may not (`docs/chemical_structure_routing.md`), Chemical Classification copies no `mibig_chemical_class` from one (`docs/chemical_classification.md`), the exports say each top hit's status in `mibig_known_cluster`, and the web words every BGC by it (`curated_match`, `weak_similarity`, `no_reference_match` only when the search ran; no novelty rate).
   - What a search covered (T109): every summary's `search` record also holds `diagnostics`, written by the run that made the ranking and never recomputed: the BGCs seen, skipped (a MIBiG hit was already set, with their ids), without query proteins and searched, the query proteins and those dropped (no translation, shorter than 10 aa, repeated name), the DIAMOND rows and what each filter removed, the references with a row and the rule that dropped each unranked one, the thresholds in force, and one row per BGC. Its `outcome` says where the search ended (`nothing_queried`, `diamond_returned_no_rows`, `all_rows_filtered`, `all_references_dropped`, `ranked`), so "0 hits" is never ambiguous; see [§5.1](#51-reading-a-search-that-found-nothing-t109). The run log prints the same numbers (`MIBiG search: N BGC(s) ranked, M searched (P protein(s)), K skipped because a parser had already set a MIBiG hit; DIAMOND returned …`), and it prints them also when no BGC was ranked. `diagnostics` is an output, not part of the reuse key: a summary written before T109 is still reused, and the reusing summary then says `diamond.status: not_recorded` instead of inventing counts.
2. **BiG-SCAPE 2 (Gene Cluster Family Clustering)**:
   - Runs the upstream BiG-SCAPE 2.0.3 (Navarro-Muñoz et al. 2020, *Nat. Chem. Biol.* 16: 60–68) through a `python -c` launcher that seeds numpy's global random generator and then runs upstream's own `big_scape.__main__` unchanged (T135, below; the arguments and the exit code are those of `python -m big_scape`), that is `<python> -c <launcher> cluster -i consolidated/predicted_bgcs -o consolidated/bigscape -p Pfam-A.hmm --label funsuite_candidates --classify <classify> --gcf-cutoffs <cutoff> --include-gbk '*' --force-gbk --no-trees`, where `<cutoff>` and `<classify>` come from `--bigscape-cutoff` / `--bigscape-classify` on `funsuite consolidate` / `funsuite bgc-mining` (defaults 0.3 and `category`), or from `bigscape.cutoff` / `bigscape.classify` in `config/config.yaml`, which the `bgc_consolidation` rule passes as it does to `bigscape_clustering` (T62; the run was fixed at 0.3 and `category` before, and `metadata.bigscape.cutoff` records the value run); FunSuite computes no distance and no family. BiG-SCAPE lives only in `workflow/envs/bigscape.yaml` (conda env `funsuite-bigscape`, `bigscape=2.0.3` with Python ≥ 3.11, `sqlalchemy=2.0.2` and the numeric stack pinned to `numpy=2.4.6`, `scikit-learn=1.9.1`, `scipy=1.17.1` and `pyhmmer=0.12.3`, T135), never in the root environment: the command runs with that env's interpreter, named by `FUNSUITE_BIGSCAPE_ENV` (stored by `funsuite setup`), or with the running interpreter inside that env. The pre-flight refuses a `big_scape` missing from that interpreter or not at version 2. SQLAlchemy is pinned to 2.0.2, the version BiG-SCAPE 2.0.3's own `environment.yml` declares; the bioconda package relaxes it to `>=2.0.2`, which resolves 2.1, and under 2.1 every run fails at start in `DB.init_run` with `sqlalchemy.exc.ObjectNotExecutableError` (it executes a compiled `insert(...)`). A `funsuite-bigscape` built from the spec before the SQLAlchemy pin (T94) or before the numeric-stack pins (T135) is rebuilt by `funsuite setup --tools bigscape`, which also pre-builds the `bigscape_clustering` rule's Snakemake env (Snakemake names it by the hash of the bytes of `bigscape.yaml`, so a `snakemake --use-conda` run after pulling T135 and before that setup would look for an env that does not exist and build it at run time, which `AGENTS.md` forbids; the named env keeps working meanwhile when it already has those versions, as the one built after T94 did on 2026-09-30); the pre-flight (`bigscape.bigscape_runtime_problem`, read by `funsuite setup --check-only`, `funsuite bigscape`, consolidation, the web runner and the Snakemake `onstart` gate) refuses, before any job, a SQLAlchemy that is missing or outside `>=2.0.2,<2.1` in that interpreter (T118), naming the version found, the pin, `workflow/envs/bigscape.yaml` and `funsuite setup --tools bigscape`; it does not check the numeric-stack versions. The range is derived from the sources, not from the pin alone: the lower bound is BiG-SCAPE's own requirement (`sqlalchemy=2.0.2` in its `environment.yml` at v2.0.3 and `sqlalchemy >=2.0.2` in the bioconda recipe; the installed `big-scape` distribution declares no runtime requirement), the exclusive upper bound is SQLAlchemy's (its 2.1 changelog: "The private method `Connection._execute_compiled` is removed"; the 2.1.0 and 2.1.1 sources have no `Compiled._execute_on_connection`, which `DB.init_run` reaches with `insert(...).compile()`). Executing that statement was measured on 2.0.2, 2.0.52 and 2.0.54 (it runs) and on 2.1.0 and 2.1.1 (`ObjectNotExecutableError`), and a full BiG-SCAPE run on 2.0.2 (runs) and 2.1.0 (fails, T94); a full run on the other versions was not made. `-p` is the pressed `Pfam-A.hmm` of the antiSMASH databases (`third_party/antismash/databases/pfam/<version>/`) unless `FUNSUITE_PFAM_PATH` names another.
   - **Where it runs** (T105): both the staging and the run belong to the consolidation's own output, `consolidated/predicted_bgcs/` and `consolidated/bigscape/`, never `<sample results>/bigscape/`, the output of `funsuite bigscape` and the `bigscape_clustering` rule, nor `<sample results>/predicted_bgcs/`. Before T105 consolidation staged into `<sample results>/predicted_bgcs/` and added its `funsuite_candidates` run to the rule's directory (its `bigscape.db`, `output_files/`, `funsuite_runs/`), and created that directory when the rule was not run. The rule's runs (label `funsuite`, the whole sample directory as input) can never be the consolidation's run, so consolidation does not read that directory; it reuses only a finished run of its own in `consolidated/bigscape/` whose manifest records the same run (see *Cache*). `metadata.bigscape.output_dir` names `consolidated/bigscape/`. A `funsuite_candidates_*` run an older consolidation left in `<sample results>/bigscape/` is neither reused nor removed.
   - **Staging**: each candidate becomes `consolidated/predicted_bgcs/<tool>_<scaffold>_<original id>.gbk` (the scaffold is in the name because antiSMASH numbers regions per record, so `region001` exists on every scaffold with a region). Every staged CDS carries the `/translation` BiG-SCAPE's Pfam scan reads: the one the assembly (or the candidate's own GenBank, e.g. an antiSMASH region) declares, else the protein derived from the sequence by `derive_cds_translation` (exons in transcript order, `/codon_start` and `/transl_table` honoured, never truncated at an internal stop). A slice of the assembly keeps each CDS's exon structure (Biopython record slicing re-bases every exon) and leaves out a CDS that crosses the candidate's boundary rather than clipping it. CDS flagged `/pseudo`, without a derivable protein or crossing the boundary are left out, logged per record (`<record>: N CDS left out of the BiG-SCAPE input: <locus_tag>: <reason>; …`) and counted in `metadata.bigscape.cds_skipped`. `/gene_kind` is kept where the tool's own record declares it (antiSMASH's region GenBank) and never added: BiG-SCAPE reads `gene_kind="biosynthetic"` as a core gene (and, on a record without antiSMASH's structured comment, which it reads as antiSMASH 4, `/sec_met="Kind: biosynthetic"`). A slice of the assembly keeps only the identity of each input gene model (`genome_io.keep_identity_qualifiers`, decision 34, T309): an input `/gene_kind` or `/sec_met` (an antiSMASH GenBank given as the assembly, a GFF3 attribute) no longer marks a core gene, and the input's other notes are not copied. Measured (T309, consolidation with BiG-SCAPE before and after, families compared as partitions): NC_007199.1, 9 BGCs, 27 staged records, the same 9 families, `db_xref` and `EC_number` cut from 163 and 54 slice CDS; *Rickiella edulis*, 39 BGCs, 66 staged records, the same 37 families, `/note`, `/db_xref`, `/EC_number` cut from 121, 114 and 17 slice CDS; no CDS changed its core-gene mark (none of the nine genomes of `data/genomes/` carries `/gene_kind` or `/sec_met`). A slice of the assembly keeps its record's date. Stale `.gbk` files are removed before staging, and two candidates with the same name are an error. **A candidate's own GenBank that cannot be read is an error too** (T114): when a candidate names one (`RawBGC.gbk_path`: an antiSMASH region, the only tool that sets it), a file that is missing, malformed (Biopython's `ValueError`, `UnicodeDecodeError`) or holds no record stops the staging with `<tool>:<original id>: its GenBank file <path> cannot be staged for BiG-SCAPE (<error>)`, and consolidation stops with it (the run's other failures propagate the same way). It used to be swallowed and the span was sliced from the assembly instead. That is another record: BiG-SCAPE 2.0.3 bins by the product its `region` / `protocluster` features give (`comparison/binning.py`) and extends a comparison from the `gene_kind` core genes (`comparison/comparable_region.py`), none of which a slice of the assembly has, so with `--force-gbk` it is read as one artificial region of product `other`. A candidate with no GenBank of its own (every other tool, or an antiSMASH JSON without a region file) is still sliced from the assembly, as before. On the six real antiSMASH regions of NC_007199.1 the staged files are byte-identical before and after the change.
   - **Binning caveat (upstream behaviour)**: under `--classify category`/`class`, a non-antiSMASH record (read with `--force-gbk`: a full-length region with product `other` and no category) sits in upstream's `Categoryless` bin with no antiSMASH region, so it is compared only with other non-antiSMASH records and is usually culled as a singleton. Only `--mix` compares every record with every other; the web and consolidation paths do not use it.
   - **Output read**: one run and one cutoff only, `output_files/<label>_<YYYY-MM-DD_HH-MM-SS>_c<cutoff>/<bin>/<bin>_clustering_c<cutoff>.tsv` (`GBK` → `Family`) and `<bin>_c<cutoff>.network` (edges with `distance < cutoff`: `distance`, `jaccard`, `adjacency`, `dss`). Several runs share one output directory's `<dir>/<dir name>.db` (`consolidated/bigscape/bigscape.db` for the consolidation, `<sample results>/bigscape/bigscape.db` for the rule), where the same record has one family per run, cutoff and bin, so nothing is read by globbing. Records culled as singletons have no `gcf_id`, and since T451 no record of a one-genome run has one (below).
   - **Pfam and reference set** (T99): `-p` is the `Pfam-A.hmm` that `funsuite bigscape --pfam-path`, else `FUNSUITE_PFAM_PATH`, else `PFAM_PATH` names; that file is used alone, never replaced by another copy. Only when none is set does FunSuite search `~/.funsuite/pfam/Pfam-A.hmm`, then the antiSMASH databases' `pfam/<version>/Pfam-A.hmm` (newest first), which `funsuite setup` downloads and presses. `--reference-dir` (optional) is the directory `FUNSUITE_BIGSCAPE_REFERENCE_DIR` (or `run_bigscape(reference_dir=...)`) names, which must hold `*.gbk` files; unset, `~/.funsuite/bigscape/mibig` and then `<FUNSUITE_BIGSCAPE_ENV>/share/bigscape/mibig` are used when they hold `*.gbk` (those two directory names keep `mibig` from before T130, so an installation that already holds references there keeps them; what they hold is the same non-MIBiG reference set), and otherwise BiG-SCAPE runs without references. A named file or directory that is missing (or a reference directory without `*.gbk`) fails the `bigscape` pre-flight, `funsuite setup` / `bootstrap-bigscape` and every run with a message naming the flag or variable and the default it would otherwise have used; before T99 the next candidate was used silently (another Pfam release, or no references at all). `--pfam-path` is exported as `FUNSUITE_PFAM_PATH` before the pre-flight, so the gate checks that file (present and pressed), not the installed default. BiG-SCAPE 2.0.3 documents `--reference-dir` as *user defined, non-MIBiG* antiSMASH-processed reference BGCs; its own MIBiG set comes from `--mibig-version`, which every run passes since T451 (next bullet; the MIBiG *hits* of a BGC still come from the DIAMOND search above). The variable was called `FUNSUITE_BIGSCAPE_MIBIG` until T130, a name that promised that comparison; the old name is **refused**, never read as an alias: with it set (whatever it holds, and even beside the new one) the `bigscape` pre-flight, `funsuite setup` / `bootstrap-bigscape` and every run fail before any work with `FUNSUITE_BIGSCAPE_MIBIG is no longer read: it was renamed FUNSUITE_BIGSCAPE_REFERENCE_DIR, ...`; export `FUNSUITE_BIGSCAPE_REFERENCE_DIR` with the same directory, or unset the old one.
   - **MIBiG references and the reference family (T451, audit C12, decision 56 / Q9.3).** On one genome BiG-SCAPE's families are made of that genome's own tool predictions: on the Af293 run of the audit 25 of 25 pairs were the same locus seen by f-BGM and FunBGCeX, so a `gcf_id` there said nothing about a family. Since T451 every run passes BiG-SCAPE's own `--mibig-version 4.0`, so a family can hold MIBiG entries, and a consolidation of one genome (`genomes` 1: it reads one assembly) writes **no `gcf_id`**; each BGC reports instead `reference_family`, the MIBiG entries in the BiG-SCAPE family of its tool predictions at the run's cutoff (0.30, `TOOL_DEFAULTS["bigscape"]["cutoff"]`), with BiG-SCAPE's own pair distance (`distance < cutoff`; `null` where the entry is in the family through another record: families are connected components grouped by Affinity Propagation, not cliques) and family id, `method: upstream:big-scape@2.0.3` (data dictionary §1.I, §1.J). `metadata.bigscape` records `genomes`, `gcf_reported` (`false`), `gcf_reason`, `mibig_version`, `reference_set`, `bgcs_with_reference_family` and `reference_entries`. `gcf_id` is kept for a run of at least `bigscape.GCF_MIN_GENOMES` (2) genomes: the code path is `annotate_raw_bgcs_with_bigscape(report_gcf=True)`, and **no FunSuite command builds a multi-genome BiG-SCAPE run yet** (every path is one sample; the cohort card T472 was dropped by the user on 2026-10-29); a report written before T451 may hold a `gcf_id` from one genome and loads, and renders, as recorded. A reference family says that BiG-SCAPE finds a MIBiG entry similar in domain content, order and adjacency; it is not an identification and makes no novelty claim.
     - **Offline route.** `--mibig-version V` makes BiG-SCAPE 2.0.3 look for `<big_scape package>/MIBiG/mibig_antismash_<V>_gbk` and use it when it exists; only when it is missing does it scrape `dl.secondarymetabolites.org` and download (`file_input/load_files.py` `get_mibig`). A run must never download, so `funsuite setup --tools bigscape` installs the set (`bigscape.install_mibig_references`): `mibig_antismash_4.0_gbk_as8b1.tar.bz2` of the antiSMASH team's server (63.0 MiB, 2,632 `BGC*.gbk`, processed with antiSMASH 8 beta 1, pinned by size 66,068,532 and sha256 `cf7e2751...d3310`; only `BGC<7 digits>.gbk` regular files are extracted, never a path from the archive, and the set is built beside its place and moved in whole) into `third_party/bigscape` (`FUNSUITE_BIGSCAPE_DIR`) with `funsuite_mibig_manifest.json` (every file's size and sha256), and links BiG-SCAPE's package directory to it (`<big_scape>/MIBiG/mibig_antismash_4.0_gbk`; a real directory already there is refused, never replaced). The pre-flight (`bigscape.mibig_references_problem`: `funsuite bigscape`, consolidation, the web runner, `funsuite setup --check-only` and the Snakemake `onstart` gate) refuses a missing set, a manifest of another release or archive, a record that is gone or has another size, and a link that is not the installed set, each naming `funsuite setup --tools bigscape`; a `funsuite-bigscape` rebuilt from its spec has no link until setup runs again. MIBiG 4.0 is the release FunSuite pins everywhere else (the MIBiG Zenodo release is 4.0.1; the antiSMASH-processed set is 4.0); there is no antiSMASH-processed 5.0 (`mibig_json_5.0rc1` is JSON only). The user's own `--reference-dir` set stays a separate option. The cache key includes the MIBiG release and the sha256 of the manifest.
     - **Output read.** BiG-SCAPE writes the pairs of candidates and the pairs of a candidate and a MIBiG entry to the same network files and puts both in `<bin>_clustering_c<cutoff>.tsv` (`GBK` is the file stem: `BGC0000001` for an entry); a component made of references alone is removed by BiG-SCAPE, so every family holds a candidate. `bigscape.split_reference_edges` keeps `metadata.bigscape.edges` to the pairs without a MIBiG end, and `reference_family_members` reads a candidate's family members that are MIBiG entries (the distance is the pair BiG-SCAPE wrote, never computed). Under `--classify category` (the default) a record is compared only inside its bin, and a candidate that is not an antiSMASH region (read with `--force-gbk`) is in the `Categoryless` bin, so only a BGC with an antiSMASH region (and entries of the same antiSMASH category, or `Categoryless`) can get a reference family: the same limit as before (see the binning caveat above), now stated where it matters.
     - **Cost.** MIBiG's 2,632 entries are scanned with Pfam like the candidates (`hmmsearch` of 44,149 CDS, the bulk of the run): the 123 staged records of Af293 took 934 s at `--cores 4` (peak 2.9 GB resident; measured on the host with other jobs running) and a whole `funsuite consolidate --skip-mibig-blast --cpus 6` of the real Af293 Step 1 output 835 s (peak 2.7 GB), against about 15 s without references. BiG-SCAPE keeps that work in the run's own database, so a consolidation rerun on unchanged predictions is reused (`metadata.bigscape.reused`), but each sample pays it once; reusing the MIBiG part of the database between samples is not planned (card T472, dropped by the user on 2026-10-29).
   - **Cache**: a run is reused only when `<output dir>/funsuite_runs/<key>.json` matches the label, cutoff, classify mode, mix/singleton flags, Pfam and reference paths, BiG-SCAPE version, the fixed `PYTHONHASHSEED` (T111, below), numpy's fixed seed (T135, below) and the SHA-256 of every input `.gbk`, and `<output dir>/<dir name>.db` records that run as finished (`run.end_time`). The staged records are written byte-identically for the same candidates and assembly, so a consolidation rerun on unchanged predictions reuses its run (`metadata.bigscape.reused: true`). A run made before T111 (without the hash seed) or before T135 (without numpy's seed) has another key and is not reused. Reuse rests on this record and never on comparing outputs: BiG-SCAPE's own output is not byte-identical from run to run (edge order, timestamps, `FAM_` numbering unless seeded), and only the seeded launcher makes its families repeat (below).
   - **Reproducibility of a run (T111, T135)**: BiG-SCAPE 2.0.3 has no seed option and, given the same files, it did not give the same result twice. Measured on this host (macOS arm64; `funsuite-bigscape` with scikit-learn 1.9.1, numpy 2.4.6, scipy 1.17.1 and pyhmmer 0.12.3, which `workflow/envs/bigscape.yaml` left to the solver until T135 and pins since) on the real staged candidates of *A. fumigatus* Af293 (FunBGCeX 57 + antiSMASH 44 + icsbgc 4 = 105 records, 2011 compared pairs, `--classify category`, one run writing cutoffs 0.3 and 0.7), five fresh output directories per row, compared canonically (a pair as its two GenBank names, distances to 6 decimals, families as sets of names, so family numbers are not compared):

     | Variant (5 runs each) | Wall time | Distinct distance sets | Pairs whose distance changed | Edges at 0.7, per run | Distinct edge sets at 0.7 | Distinct family partitions at 0.7 |
     | --- | --- | --- | --- | --- | --- | --- |
     | random hash seed (T111's base), 10 cores | 16 s | 5 | 135 | 41, 41, 42, 41, 43 | 5 | 5 (13 or 15 families) |
     | random hash seed, 4 cores | 22 s | 5 | 141 | 41, 42, 43, 41, 41 | 5 | 5 |
     | random hash seed, `--cores 1` | 60 s | 5 | 138 | 43, 41, 41, 41, 43 | 5 | 5 |
     | `PYTHONHASHSEED=0`, 10 cores (what FunSuite runs) | 16 s | 1 | 0 | 41 in every run | 1 | 5 (13 or 14 families) |
     | `PYTHONHASHSEED=0`, 4 cores | 23 s | 1 | 0 | 41 in every run | 1 | 5 |
     | `PYTHONHASHSEED=0`, `--cores 1` | 59 s | 1 | 0 | 41 in every run | 1 | 5 |
     | `PYTHONHASHSEED=0`, the same files listed in another order (5 orders), 10 cores / 1 core | 16 s / 59 s | 2 | 1 | 41 in every run | 1 | 5 |
     | *(option checked)* `--alignment-mode global`, random seed, 10 cores | 18 s | 1 | 0 | 4 (and 0 at 0.3) | 1 | 1 |
     | *(option checked)* `--extend-strategy greedy`, random seed, 10 cores | 18 s | 5 | 91 | 33, 34, 33, 33, 33 | 3 | 5 |
     | *(T111's experiment, the launcher's origin, applied by T135)* `PYTHONHASHSEED=0` and numpy's RNG seeded before upstream's own `__main__` runs, 10 cores (3 runs at 1 core) | 18 s (66 s) | 1 | 0 | 41 in every run | 1 | 1 |

     At the default cutoff 0.3 the four GCFs and four edges were the same in every run of every row except `--alignment-mode global` (no edge at 0.3); only the `FAM_` numbers (which record is a family's centre) and the edge order changed, and with the seed fixed the edge order never did and the numbers did in 1 of 5 runs at 10 cores and at 1 core. The second input, the 40 slices of 60 kb of T100 (780 pairs), gave the same picture with a smaller effect: with a random seed 3 to 4 pairs changed at 10 and at 1 core (none near a cutoff, so no edge or family did) and the edge order changed; with `PYTHONHASHSEED=0` five runs at each of 10 and 1 core were identical (9 s and 36 s). T100's "two 1-core runs were identical" was chance: with a random seed a run at one core is no more reproducible than one at ten.

     **Seeded families (T135).** The same 105 records and 2011 pairs measured again through FunSuite's own code (`bigscape.run_bigscape`, so one cutoff per run, `PYTHONHASHSEED=0`, a fresh input and output directory per run), in an environment built from the pinned `workflow/envs/bigscape.yaml`, the runs of the two variants interleaved and compared as above (the T111 harness's `python -m big_scape` against the launcher; `--cores 2` and `--cores 1`, the machine being shared):

     | Variant | Cutoff | Cores | Runs | Wall time, mean (range) | Distinct distance sets | Distinct edge sets | Distinct family partitions | Distinct `FAM_` numberings |
     | --- | --- | --- | --- | --- | --- | --- | --- | --- |
     | `python -m big_scape` (T111 state) | 0.7 | 2 | 6 | 37.2 s (36.2–37.6) | 1 | 1 (41 edges) | 5 (12 or 13 families) | 5 |
     | `python -m big_scape` (T111 state) | 0.7 | 1 | 3 | 61.3 s (61.3–61.4) | 1 | 1 (41 edges) | 3 (13 families) | 3 |
     | **launcher (T135)** | 0.7 | 2 | 6 | 37.1 s (35.5–37.6) | 1 | 1 (41 edges) | **1** (13 families) | **1** |
     | **launcher (T135)** | 0.7 | 1 | 6 | 61.4 s (61.1–61.6) | 1 | 1 (41 edges) | **1** (the partition of the 2-core runs) | **1** |
     | `python -m big_scape` (T111 state) | 0.3 | 2 / 1 | 6 / 3 | 37.4 s / 61.3 s | 1 | 1 (4 edges) | 1 (4 families) | 1 |
     | launcher (T135) | 0.3 | 2 / 1 | 6 / 3 | 37.2 s / 61.3 s | 1 | 1 (4 edges) | 1 (4 families) | 1 |

     Pooling the two core counts, the 12 launcher runs at 0.7 gave one partition and one `FAM_` numbering, and the 9 runs of the T111 state gave eight partitions of the same 41 edges; at 0.3 (four distance-0.00 pairs) neither variant moved in these runs. The launcher costs no measurable time (37.1 s against 37.2 s at two cores, 61.4 s against 61.3 s at one). Another seed selects another outcome, not a better one: on the same 41 edges numpy seeds 0, 1, 2 and 3 gave 13, 14, 12 and 12 families in four different partitions (2 cores), and seed 1 twice gave the same one.
     - **Why the distances move** (read in the installed 2.0.3, `big_scape/`): the records are numbered by iterating a `set` of `GBK` objects whose hash is the hash of a string (`file_input/load_files.py:231-247`, called at `:397`; `genbank/gbk.py:846-847`), and `load_many` / `get_missing_gbks` / `save_all` keep that order (`genbank/gbk.py:371`, `data/partial_task.py:100-127`, `file_input/load_files.py:422-431`), so the record ids and the order of `combinations(self.source_records, 2)` (`comparison/binning.py:149`), which fixes which record of a pair is `a` and which is `b`, follow Python's per-process string-hash seed. In the default `glocal` mode the comparable region is found by a longest common subsequence of the two domain lists (`difflib.SequenceMatcher(None, a_domains, b_domains)`, `comparison/lcs.py:41`, with tie-breaks by position and by the middle of the shorter record, `:196`) and then extended, and the distance that results is not symmetric in `a` and `b` (measured, not derived from those lines): of 2009 pairs seen in both orientations in the 15 random-seed runs, 151 got different distances, and for every one of the 151 the value was a function of the orientation alone (a pair went from 0.857 to 0.665 with Jaccard 0.5 → 1.0). `--alignment-mode global`, which has no LCS, removes the differences, but it is another computation (0 edges at 0.3 instead of 4), so it is not a fix. The worker processes add float-accumulation noise of the last bits (sets of `HSP`, hashed by `hash(self.domain)`, `hmm/hsp.py:126-127`; summed in `distances/dss.py:161-171`; with `--alignment-mode global` 21 pairs differed only in the last bits); macOS starts the workers with Python's default `spawn` (upstream sends them whole records there, `comparison/workflow.py:144-149`, pool at `:180`), so each draws its own seed unless the variable is set.
     - **Why the families move**: `network/families.py:149-155` calls scikit-learn's `AffinityPropagation` without a `random_state`, whose default is `None` in the installed 1.9.1 (`sklearn/cluster/_affinity_propagation.py:475`); it adds noise drawn from numpy's global generator to break ties (`sklearn/cluster/_affinity_propagation.py:76-78`, `:531`) and nothing in `big_scape` seeds that generator (`random` is used only for temporary table names, `network/network.py:474`, `comparison/binning.py:42`, `genbank/gbk.py:55,110`); scikit-learn falls back to numpy's global `RandomState` when `random_state` is `None` (`check_random_state`, `sklearn/utils/validation.py`). It is called once per connected component of a bin at a cutoff, one after the other in the main process (`network/families.py:296-327`), and each call draws an n × n matrix of noise from that one generator, so a component's partition depends on the seed and on the components processed before it. With the hash seed fixed the 41 edges at 0.7 were one and the same set in all 33 runs, yet their 13 or 14 families changed from run to run at every core count; seeding numpy's generator in the process (T111's experiment, the last row of the first table) made families and FAM numbers identical in 5 of 5 runs, and T135 applies it (next bullet). The `get_random_edge` with `LIMIT 1` (`network/network.py:310-383`) is not a cause: nothing calls it in 2.0.3 (components are found with `DBAdjList` and `dfs`, `network/network.py:127-217`, `network/DBAdjList.py:37-48`). The domain hits (`hsp`) and their alignments were identical in all 78 runs (58 on Af293, 20 on the slices), so `hmmsearch` / `hmmalign` are not a source here; on Linux the scan takes the other branch (`hmm/hmmsearch.py:41`: `hmmsearch_multiprocess` feeds hits in worker-completion order to an order-dependent overlap filter, `hmm/hmmer.py:335`, `:575`, `genbank/cds.py:54-118`), which was **not measured** on this host.
     - **What FunSuite does** (T111, T135, decision 26): every BiG-SCAPE process gets `PYTHONHASHSEED=0` (`bigscape.BIGSCAPE_HASH_SEED`; the caller's value is replaced, so a shell that exports another one changes nothing) and numpy's global generator seeded with 0 (`bigscape.BIGSCAPE_NUMPY_SEED`), both recorded as `environment` in the manifest (`PYTHONHASHSEED`, `numpy.random.seed`) and part of the cache key. The command is `<python> -c "import runpy, numpy; numpy.random.seed(0); runpy.run_module('big_scape', run_name='__main__', alter_sys=True)" cluster ...` (`bigscape.BIGSCAPE_LAUNCHER`): it runs upstream's own `big_scape/__main__.py` as `python -m big_scape` does (`__name__` is `__main__`, `sys.argv[0]` is that file, every argument arrives as given, and click's exit code is the process's), which `tests/test_bigscape.py::TestSeedingLauncher` pins with a fake upstream package (argument and exit-code passthrough, numpy seeded before upstream's first draw, and a control run without the launcher that draws differently). The one generator seeded is the one scikit-learn's Affinity Propagation falls back to, in the BiG-SCAPE process only: Python's `random` (temporary table names), the worker processes (BiG-SCAPE has no other use of numpy's generator: `np.random`, `numpy.random` and `random_state` occur nowhere else in `big_scape/`) and every option, file and algorithm of BiG-SCAPE are untouched, and nothing is dropped, averaged or reimplemented. **The value 0 is FunSuite's reproducibility choice** (`AGENTS.md`: a fixed seed for every stochastic step), not a property of BiG-SCAPE: it selects one reproducible tie-breaking outcome among the equally valid ones upstream may draw, not a better family structure. Asking upstream to pass `random_state` to `AffinityPropagation` (an issue or pull request at `medema-group/BiG-SCAPE`) would make the launcher unnecessary; that is the maintainer's to send. The numeric stack that decides the partition is pinned in `workflow/envs/bigscape.yaml` (`numpy=2.4.6`, `scikit-learn=1.9.1`, `scipy=1.17.1`, `pyhmmer=0.12.3`: the versions all these measurements ran with, which the bioconda recipe allows; BiG-SCAPE's own `environment.yml` at v2.0.3 pins older ones, not measured here), because another scikit-learn may draw its noise differently. The launcher costs no measurable time and `--cores` is left alone (all cores by default, decision 17): the distances and the edges are identical at 1, 4 and 10 cores and the families at 1 and 2 (table above). `--cores 1` is not needed for reproducibility and costs about four times the wall time here (59 s against 16 s; 36 s against 9 s on T100's input).
     - **What still varies, and what to say about it**: (1) the families of a run over a different set of records. The seed makes one input reproducible, not the families invariant to the rest of the input: the noise is drawn component after component from one generator, so records that two runs share (an added candidate, another bin) can be grouped differently when the components before them differ, even when their own edges are the same; a `FAM_0000n` is the record id of a family's centre, so it repeats only for the same files listed in the same order, and a comparison between different inputs renames a family by its sorted members; (2) with the same files listed by the file system in another order (BiG-SCAPE lists them with `glob`, unsorted, and a set keeps the insertion order of colliding elements), 1 pair of 2011 changed here and no edge; on one file system a rerun lists the same files in the same order, which is why the same staged directory reproduces. (3) another scikit-learn or numpy than the pinned ones, another platform (Linux takes other branches in the scan, below) or another seed. The web GCF network (T64) draws the one run recorded in `metadata.bigscape` (its edges and cutoff) and computes nothing, so it always agrees with its own report; before T111 two consolidations of one sample could draw different edges near the cutoff, before T135 the same edges could be grouped into different families, and now two consolidations of the same predictions draw the same edges and the same families.
   - **Provenance and failure**: consolidation writes `metadata.bigscape` (`status`, `method: upstream:big-scape@<version>`, `run_label`, `cutoff`, `classify`, `mix`, `records_staged`, `cds_skipped`, `records_in_gcfs`, `gcf_count`, `edges` with `source_bgc`/`target_bgc` = the consolidated BGC holding each end, `reused`, `output_dir`) and the web job links the run's cutoff directory. A non-zero exit, a run without its output directory or an unfinished run raises and fails `funsuite consolidate`, `funsuite bgc-mining`, the `bgc_consolidation` rule and the web job (see §6, *Failure behaviour*); `--skip-bigscape` consolidates without GCFs and records `metadata.bigscape` as `skipped` with the reason (T431).
   - Standalone: `funsuite bigscape <dir with .gbk files> [--only <dir>[,<dir>...]] --output-dir <dir> --cutoff 0.3 --classify {category,class,legacy} --label <label>` (Snakemake `bigscape_clustering`: `bigscape.cutoff` / `bigscape.classify` in `config/config.yaml`).
   - **Input scope of `funsuite bigscape <dir>` and the `bigscape_clustering` rule** (T108; before, every `.gbk` under the directory): the command selects the files (`bigscape.select_bigscape_inputs`), copies them to `<output dir>/funsuite_input/` keeping their path relative to `<dir>` (`stage_sample_inputs`) and gives BiG-SCAPE that directory only, so what it reads is what is listed. BiG-SCAPE cannot skip a directory (`--include-gbk` / `--exclude-gbk` filter file names only), which is why the files are copied. Every `.gbk` below `<dir>` is selected except (1) files below a directory of another step or of consolidation, matched by name at any depth: `consolidated/`, `predicted_bgcs/`, `bigscape/`, `mibig_blast/`, `corefinder/`, `logs/`, `bgc_annotate/`, `chemical_structure/`, `chemical_classification/`, `bioactivity_properties/` and the last three's names before the five-step renumbering, `structures/`, `classification/`, `bioactivity/` (T252; `base.NON_MINING_RESULT_DIRS`, the same names `extract_predictions` skips), or below the output directory, (2) antiSMASH's combined GenBank, the annotated input with every record and region, in a directory of its `<record>.region<NNN>.gbk` files (recognised by what it is, T147, below), (3) files outside the directories `--only` names (below) and (4) a file whose bytes equal those of a file already selected (below). The second was checked in the installed 2.0.3, not assumed: `big_scape/genbank/gbk.py` (`GBK.parse_as5up`, `:682-689`) fails a file with more than one `region` feature with `GBK file contains more than one region`, which stops the whole run, and antiSMASH writes one `region` feature per region into that file; on the real antiSMASH 8 output of NC_007199.1 (six regions) the old `--include-gbk '*'` run over the sample failed for that reason, while BiG-SCAPE's own default `--include-gbk cluster,region` selects the region files only (it matches file names, `load_files.py` `is_included`, `:287-300`). The set is therefore the same before and after the sample was consolidated (fresh run and rerun read the same files and the same cache key) and never includes the rules' own outputs. The command reports how many files were selected and left out; the run's manifest (`funsuite_runs/<key>.json`, `input_files`) lists the selected files and their SHA-256 are in the cache key. Consolidation's own run is unaffected: it gives `run_bigscape` its staged `consolidated/predicted_bgcs/`, every file of which is read.
   - **The rule reads the directories it declares (`--only`, T133).** The `bigscape_clustering` rule declares the output directories of the active mining tools (`get_primary_mining_dirs`: those of `tools.bgc_mining`, `antismash` when none is listed), and its script (`workflow/scripts/run_bigscape.py`) now passes exactly those to the command: `funsuite bigscape results/<sample> --only antismash,funbgcex`, each name a directory below `<dir>` (a path relative to it, or an absolute path below it; a directory that is missing or outside `<dir>` is an error naming it, never skipped). A mining tool that left `tools.bgc_mining` but whose directory an earlier run left under `results/<sample>/` is therefore not read as a current result; the command counts the files it left out (`left out: N in directories the run does not declare (--only)`) and they are not in the manifest. Without `--only` (a directory or sample given alone, the CLI's default) every directory is read as before, and with every mining directory of a sample named the selection is the same as without it. Measured with the real tools (2026-09-30, Af293 `GCF_000002655.1`: real antiSMASH region files, FunBGCeX and icsBGC outputs from an earlier run, `tools.bgc_mining: [antismash, funbgcex, bigscape, consolidate]`, so `icsbgc/` is a leftover; real BiG-SCAPE 2.0.3, Snakemake `bigscape_clustering` from a scratch `-d`): the code before the change read 162 GenBank files (44 antiSMASH, 114 FunBGCeX, 4 icsBGC), the change 101 (44 and 57), the four icsBGC files of the leftover directory among those not read; with `icsbgc` declared (`--only antismash,funbgcex,icsbgc`) BiG-SCAPE's database held 105 records whose content hashes equal those of the run before the change. Consolidation had the same gap on that sample (the leftover `icsbgc/` gave 4 `icsbgc` candidates in its report); T146 closes it the same way for the `bgc_consolidation` rule, see §4.4.
   - **Each distinct GenBank file is read once (T133).** FunBGCeX 1.0.1 writes every BGC GenBank twice, byte-identical (`all_clusters/<organism>_BGCs/` and `results/<stem>_results/BGCs/`). BiG-SCAPE 2.0.3 drops such a duplicate itself (`load_files.py` `remove_duplicate_gbk`, which compares `GBK.hash`, the SHA-256 of the file's text, read in the installed package), so the clustering was never doubled; but both copies were staged, hashed into the cache key and listed as inputs (20 of the 26 files of a real NC_007199.1 run, 114 of 162 on Af293). Decision: `select_bigscape_inputs` now leaves out a file whose bytes equal those of a file already selected (the first in sorted path order is kept: `all_clusters/`, the one BiG-SCAPE kept too), reports the count (`N byte-identical copy(ies) of a selected file`, `BigscapeSelection.duplicates`) and never names a tool directory, so it covers any tool that repeats a file. The result is the same records in BiG-SCAPE's database (checked: identical set of content hashes, real NC_007199.1 and Af293 runs), and the manifest lists each record once (16 files instead of 26 on NC_007199.1, 101 instead of 162 on Af293). A rerun of a sample whose earlier `funsuite_runs/` manifest listed the twins has another cache key and runs BiG-SCAPE again once. Only a byte-identical file is dropped: BiG-SCAPE's own comparison reads the text with universal newlines, so a copy that differs only in its line endings stays in the manifest and BiG-SCAPE drops it.
   - **antiSMASH's combined GenBank is recognised by what it is, not by its name (T147).** antiSMASH writes the combined file as `<input file stem>.gbk` (`main.py`, `canonical_base_filename`; `--output-basename` changes it) from the unextracted records and one `<record id>.region<NNN>.gbk` per region (`common/secmet/features/region/structures.py`, `write_to_genbank`, read in 8.0.4). For a single-record input named after its record (NC_007199.1) the two names of T108 meet (`NC_007199.1.gbk` beside `NC_007199.1.region001.gbk`); for a multi-record input they do not: the real antiSMASH 8.0.4 output of Af293 (`GCF_000002655.1.gbff`, 8 records) is `GCF_000002655.1.gbk` (56 MB, 8 `LOCUS`, 44 `region` features) beside 44 files `NC_0071xx.1.regionNNN.gbk`, so the T108 rule left the combined file in and the `bigscape_clustering` rule failed (`GBK file contains more than one region`, then `InvalidGBKError`; measured with `python -m big_scape cluster` without `--quiet`, and through Snakemake with the code before T147: 102 files, exit 1). The condition is not only "more than one `region`": BiG-SCAPE reads the **first record** of a file only (`gbk.py` `GBK.parse`, `:511-518`, warning `GBK contains multiple sequence records! Only the first will be considered`), so a combined file whose first record has no region stops the run too (`GBK file does not contain an antiSMASH region feature`, `:722-726`; measured on a copy of the real file with the first record's regions removed) and one whose first record has exactly one region parses without error and is read as a second copy of that region (measured on copies of the real file; on a whole chromosome BiG-SCAPE's 500 kb length limit then drops the record, on a contig under 500 kb it stays). A count of `region` features would miss the last two. The rule therefore uses what antiSMASH itself writes: in a directory that holds region files (`<record>.region<NNN>.gbk`), a `.gbk` that is not one of them is left out when (a) it is `<record>.gbk` beside `<record>.region<NNN>.gbk` (the T108 rule, by name), or (b) its header carries the `##antiSMASH-Data-START##` comment block and that block has no `Orig. start` (`bigscape._is_antismash_annotated_input`, which reads the header of the first record up to `FEATURES`, never the 56 MB body). `Orig. start`, `Orig. end` and `NOTE :: This is a single region extracted from a larger record!` are added by antiSMASH to the region extracts only (`common/secmet/features/region/helpers.py`, `_build_annotations`; the combined file's block holds `Version` and `Run date` only, both measured in the real files), the same key `consolidation/parsers/antismash.py` reads for a region's span. The condition names no file: the combined file is left out whatever it is called, however many records and regions it holds. A directory without region files is not touched (`--no-region-gbks`, or another tool's directory): a file with several regions there is BiG-SCAPE's to refuse, and so is a file that antiSMASH did not write. Measured with the real tools (2026-09-30, Af293, antiSMASH 8.0.4 `--annotation-profile minimal`, real BiG-SCAPE 2.0.3, `--cores 2`): the selection of `--only antismash,funbgcex` is 101 files (44 region files, 57 FunBGCeX BGC files, each once) with `GCF_000002655.1.gbk` reported as left out; the Snakemake `bigscape_clustering` rule finishes (manifest 101 files, the combined file not listed); at the rule's cutoff 0.3 BiG-SCAPE finds 0 families (all 101 records singletons; 1777 distance rows), at 0.7 it finds 11 families holding 37 records; `bgc_consolidation` on the same tree is unchanged (44 antiSMASH and 57 FunBGCeX predictions, 54 consensus BGCs, same coordinates and tools as before the change; it never reads the combined file).

### 2.3 Post-Consolidation Annotation (CoreFinder - Optional)
- **CoreFinder** (ESM-2 + RoBERTa protein language model) is **not** a de novo cluster mining tool; it is an **optional post-consolidation token classifier**.
- It is **not executed by default**. To run CoreFinder post-consolidation across consolidated consensus BGCs, pass `--run-corefinder` (or include `corefinder` in `--tools`), or check the CoreFinder box in the web UI.
- When enabled, it classifies each gene across consolidated BGCs as a *core biosynthetic enzyme*, *tailoring enzyme*, *transporter*, or *regulator*.
- **Upstream, unmodified**: FunSuite runs BGC-Finder's own `main.py annotate` (Kang et al. 2025, bioRxiv [10.1101/2025.04.29.651206](https://doi.org/10.1101/2025.04.29.651206) v2) once per cluster GenBank through `python -m funsuite_bgc_np.corefinder_driver`, with the interpreter of the pinned `funsuite-corefinder` environment (`workflow/envs/corefinder.yaml`: `transformers==4.41.2`, the upstream freeze; `funsuite corefinder` refuses transformers ≥ 5). `funsuite setup` stores its prefix as `FUNSUITE_COREFINDER_ENV`, through which the consolidation of `funsuite bgc-mining` / `mine-consolidate` and the web runner run the driver from the root environment (T86); without the variable the running environment must carry CoreFinder. The `corefinder_annotation` Snakemake rule runs in Snakemake's copy of `corefinder.yaml`, so there the running environment is the CoreFinder one. The header comment of `workflow/envs/corefinder.yaml` ("run `funsuite corefinder` inside this env") predates T86 and no longer holds: from any funsuite environment `FUNSUITE_COREFINDER_ENV` is all the CLI needs. The driver loads the published classifier (`KangHuggingface/BGC-Finder`, commit `3fd913a`) and the ESM-2 embedder (`facebook/esm2_t33_650M_UR50D`, commit `08e4846`, prefetched by `funsuite setup` into `third_party/corefinder/huggingface/` and used with `HF_HUB_OFFLINE=1`) with `output_loading_info=True` and aborts on any missing, mismatched or unexpected weight (only ESM-2's unused masked-LM head `lm_head.*` is tolerated), so the executed network equals the published checkpoint. The checkout is never patched: the pooler-free embedder (`add_pooling_layer=False`) and the pinned revision are injected as run-time kwargs.
- **Input cap**: the classifier has `max_position_embeddings = 128` with relative position embeddings, and a cluster is one sequence of a CLS row plus one row per CDS, so an input with more than 127 CDS (or a CDS without `/locus_tag` or `/translation`) is rejected before the run. Nothing is truncated or split.
- **Output contract and provenance**: upstream writes `<input>_annotations.pkl` with `product` ∈ {Alkaloid, NRP, Other, Polyketide, RiPP, Saccharide, Terpene} and one of `biosynthetic`, `biosynthetic-additional`, `other`, `regulatory`, `transport` per CDS (labels only, no confidence). Any other content aborts the run instead of being defaulted. The run's `<sample>_corefinder_summary.json` records `method: upstream:bgc-finder@<source commit>` plus the model and ESM-2 revisions, and its `run` record (T105): `method`, `model_revision`, `model_dir`, `esm_revision`, `max_cds_per_input` and `inputs`, the name and SHA-256 of every GenBank file BGC-Finder read. Consolidation copies the label into the CoreFinder `ToolEvidence.method` and writes `metadata.corefinder = {status: completed | skipped | failed, ...}` into `fungi_bgc_consolidated.json`. Missing packages or assets fail the pre-flight (run `funsuite setup`); a failure of the upstream run, or a summary it wrote that cannot be read (T114: a truncated or corrupt `<sample>_corefinder_summary.json`, an empty or header-less TSV, a cut TSV row, a corrupt `*_annotations.pkl`: `CoreFinderSummaryError`, a `ValueError` naming the file and the parse error), is recorded as `failed` with its message and the consolidated output is written without CoreFinder evidence; it is never `completed` with `bgcs_enriched: 0`. `completed` with `0` now means CoreFinder's summary was read and none of its regions matched a consolidated BGC (a directory with no summary, or a summary that lists no region, warns `CoreFinder: nothing to integrate from <path>: <reason>`).
- **Where it runs and reuse** (T105): inside consolidation, CoreFinder reads `consolidated/clusters/*.gbk` and writes into `consolidated/corefinder/`, never into `<sample results>/corefinder/`, the output of `funsuite corefinder` and the `corefinder_annotation` rule, which annotates the sample's antiSMASH regions (or a genome GenBank). Before T105 consolidation wrote its run there and reused any completed run it found there (a `manifest.tsv` and a summary sufficed), whatever GenBank files that run had read. A completed run is now reused only when its summary's `run` record equals the run about to be made (same cluster files by name and SHA-256, same BGC-Finder commit, classifier revision and directory, ESM-2 revision): consolidation's own earlier run in `consolidated/corefinder/` first, then a run in `<sample results>/corefinder/`, which is only read. Any other completed run there is reported with the reason (`Not reusing the CoreFinder run in …: its run differs in inputs (it read 3 GenBank file(s), 0 of them identical to the 7 read here)`, or `it records no run (written before T105)`) and consolidation runs CoreFinder itself. `metadata.corefinder` names the run integrated in `output_dir` and, when it was reused, in `reused_from`. `funsuite corefinder` reuses a completed run in its own output directory under the same rule. `funsuite corefinder <sample results>` annotates the antiSMASH regions also when the sample was consolidated; before T105 it re-ran the whole consolidation (BiG-SCAPE, MIBiG, CoreFinder) into `consolidated/` in that case, so a rerun of the `corefinder_annotation` rule rewrote the `bgc_consolidation` output. CoreFinder over the consolidated clusters is `funsuite consolidate <sample results> --run-corefinder`.
- **The rule's output in consolidation is gene roles, never candidate BGCs** (T108): `<sample results>/corefinder/`, made by the `corefinder_annotation` rule or `funsuite corefinder`, holds one summary record per antiSMASH region with the role of each of its genes and no coordinates, so its records are annotations, not predictions (`RawBGC.has_span` is false for them). Consolidation's `extract_predictions` therefore does not read that directory (`corefinder` is one of `base.NON_MINING_RESULT_DIRS`); `extract_corefinder_annotations` reads it once and hands the records to the merger as `annotations`, which sets the role of a gene a consolidated BGC already holds (core, tailoring, transport, regulatory) and adds no BGC, no tier and no tool evidence to `tool_predictions`. The records never reach the MIBiG search or the BiG-SCAPE staging, and `metadata.total_raw_predictions` counts candidates only: a sample consolidated with and without the rule's `corefinder/` gives the same BGCs, spans, classes, tiers and tool evidence, and only the gene roles differ (before T108 the six regions of NC_007199.1 became six empty `CoreFinder_NC_007199.1_NC_007199.1_region00N.gbk` records staged for BiG-SCAPE, and their genes were MIBiG query proteins). This is the only way CoreFinder's roles reach the report in the Snakemake route: `run_consolidation.py` passes only `skip_corefinder` and `consolidate_sample` defaults to `run_corefinder=False`, so consolidation runs no CoreFinder there; `funsuite consolidate --run-corefinder` integrates its own run instead (`integrate_corefinder_results`, above). `CoreFinder` is listed in `tools_detected` when its gene roles reached a BGC, and not otherwise. Each gene's `origins` entry carries the `method` of the record it came from, CoreFinder's `upstream:bgc-finder@<commit>` read from the summary JSON (T269), which BGC Annotate's `context_ingest` cites (`docs/bgc_annotate.md` §13). A stale run is never read: the summary's `run.inputs` (name and SHA-256 of every antiSMASH region file it read) must equal the region files `<sample results>/antismash/` holds now (`corefinder.corefinder_annotation_problem`; no CoreFinder asset is needed for it); a run made from other files, whose inputs are gone, or that records no run (written before T105) is reported (`Not reading the CoreFinder annotation in …: its run differs in inputs (…)`) and skipped. Re-run `funsuite corefinder <sample results>` to refresh it. A prediction of a candidate tool without a span is not a candidate either: it is reported (`… prediction(s) carry no span and are not candidate BGCs`) and only its gene roles are used. The `corefinder_annotation` rule reads the antiSMASH region GenBank files (`results/<sample>/antismash/*.region*.gbk`), so `corefinder` in `tools.bgc_mining` without `antismash` stops the workflow when it is parsed, a dry run included (T118); before, it failed inside the corefinder job.
- **One rule writes the gene kind, whichever way CoreFinder runs** (T358, decision 42): `GeneFeature.function` and `is_core` follow `gene_kind_after_label` (`consolidation/merger.py`) whichever way CoreFinder's label reaches the gene: the merger reading the rule's summary (above; antiSMASH's `gene_kind` goes through the same rule), or the CoreFinder run of `funsuite consolidate --run-corefinder` (`integrate_corefinder_results`, after the merge). The labels are read in order (prediction by prediction its core genes then its labels; the rule's CoreFinder summary after the predictions that place a BGC; the in-consolidation run last): a core call makes the gene core and `biosynthetic`; a core gene keeps `biosynthetic`; otherwise a tailoring call gives `biosynthetic-additional` and a `transport` or `regulatory` label that kind, replacing an earlier tool's (a gene antiSMASH calls `regulatory` and CoreFinder tailoring is `biosynthetic-additional`); `other` changes nothing. The in-consolidation run also keeps `is_tailoring` and its labels as given (`annotations.corefinder_role`, `corefinder_function`). Until T358 that run wrote `function` for its core genes only, so a gene it called tailoring, transport or regulatory kept `other`: the BGC Mining role Unknown and `function=other` in the GFF3. Measured by re-running `funsuite consolidate --run-corefinder` on copies of the host's samples with the code before and after T358 (2026-10-21, CoreFinder run once per sample and reused by the second run): on NC_007199.1 (T269's tree, CoreFinder both ways) 2 of 177 genes changed, `other` to `biosynthetic-additional` (AFUA_6G07240) and to `transport` (AFUA_6G06730): the BGC Mining role Unknown 122 to 120, Tailoring 37 to 38, Transport 6 to 7; on GCF_000219625.1 21 of 751 genes, 15 `other` to `biosynthetic-additional`, 3 to `transport`, 1 to `regulatory`, and 2 that antiSMASH calls `regulatory` and CoreFinder tailoring (MYCGRDRAFT_98957, MYCGRDRAFT_42966) to `biosynthetic-additional`: Unknown 541 to 522, Tailoring 97 to 114, Transport 40 to 43, Regulator 6 to 5. Only `function` changed (the JSON otherwise, the TSV byte for byte, the GFF3 but for those genes' `function=`); GCF_000585535.1 was not re-measured.

---

## 3. Supported Input Formats & Metadata Extraction

FunSuite accepts any of the following input formats in `data/genomes/<sample>/` or passed via `--assembly`:
1. **Annotated GenBank assembly** (`.gbff`, `.gbk`, `.genbank`)
2. **FASTA sequence + GFF3 annotation** (`.fasta` / `.fa` / `.fna` + `.gff3` / `.gff`)

### 3.1 Taxonomic Metadata
The report header fields `organism`, `strain`, `taxonomy` and `tax_id` are resolved field by field, in this order, and propagated to every BGC:
1. **Explicit sample metadata**: the optional sample-sheet columns `organism`, `strain`, `taxonomy` (`;`-separated lineage) and `tax_id` (`taxon:NNN` or a bare integer) in the sample sheet `config/samples.tsv` (Snakemake; copy `config/samples.example.tsv`), or the flags `--organism`, `--strain`, `--taxonomy`, `--tax-id` of `funsuite bgc-mining` / `funsuite mine-consolidate` (CLI).
2. **Structured GenBank fields**: the `ORGANISM` header (name and lineage) and the `source` feature's `/organism`, `/strain` and `/db_xref="taxon:..."` of an annotated GenBank assembly.
3. Otherwise `null` (`[]` for the lineage).

Nothing is guessed from free text: FASTA description lines (`[organism=...]`), GFF3 pragmas (`##species`) and NCBI `*assembly_report.txt` files are not read. A FASTA+GFF3 sample therefore needs the sample-sheet columns or the CLI flags to carry organism metadata.

### 3.2 What a gene takes from the input file: identity only (decision 34, T261)
An input annotation file (a GenBank assembly, or the GFF3 of a FASTA + GFF3 pair) gives each gene its identity and its gene model, and nothing else:
1. **Identifiers**: the CDS's `/locus_tag` (the consolidated gene's key), and on the exported gene models `/old_locus_tag`, `/protein_id`, `/transcript_id` and a GFF3 `ID` / `Parent`.
2. **Labels**: `gene_name` (`/gene`, `/gene_name`, `/gene_synonym`, or the `Name` of the `gene` feature, on the CDS or its `gene` feature; a GFF3 `Name` counts only on a `gene` line, never on a `CDS` or `mRNA` line, whose `Name` is an accession: decision 47, T402 part 3, below) and `product` (`/product`, else a GFF3 `description`). They are identity labels (decision 38): nothing in the pipeline reads a role, a class or a domain from them.
3. **Coordinates and strand**: 1-based inclusive, the strand `1` / `-1`, or `0` (not recorded) for a CDS with no single strand or a GFF3 `.` / `?` (T176).
4. **Gene model and translation**: the exons, `/codon_start`, `/transl_table` and the declared `/translation`, else the one derived from the scaffold (§12 of the data dictionary). BGC Annotate reads a gene's protein from the GenBank the consolidation writes (`fungi_bgc_consolidated.gbk`).

The functional notes an annotator writes into the file (InterPro, Pfam, KEGG, eggNOG, COG, GO, EC, BUSCO, secreted / SignalP, transmembrane, MEROPS, CAZy, `db_xref`, and INSDC's `/function`) are **not read** (`consolidation/genome_io.py::extract_gene_identity`): the same gene used to carry annotations or not depending on who had annotated the input (4 of the 9 genomes of `data/genomes/` carry them genome-wide, 1 a few, 4 none). They reach no report, no export and no page: the consolidated GeneFeature has no field for them (data dictionary §3), and the exported GenBank files keep only the identity qualifiers of the input's `gene`, `mRNA` and `CDS` features (§12). Every functional annotation is computed by the pipeline, in BGC Annotate (`docs/bgc_annotate.md`).

**A GFF3 `Name` is a gene label only on a `gene` line (T402 part 3, decision 47, the user's answer of 2026-10-22).** GFF3 calls `Name` the display name of a feature, and an NCBI GFF3 gives every feature its own: the `gene` line has the locus tag (`Name=AFUA_1G00100`) or the symbol (`Name=farB2`, with `gene=farB2`), the `mRNA` line the transcript accession (`Name=XM_001481640.2`) and the `CDS` lines the protein accession (`Name=XP_077660621.1`). Reading the first `Name` found made an accession a gene symbol, and the two readers did not even agree: the FASTA + GFF3 synthesis merges the mRNA's attributes over the gene's, so **every one of Af293's 9,823 genes** got its mRNA accession as `gene_name` (`XM_749165.1` for `crmD`, a symbol the GenBank has), while `funsuite icsbgc` read the CDS line and wrote `/gene="XP_754260.1"` on 25 of the 36 genes of the four loci. Now both call one function, `consolidation/genome_io.py::gff3_gene_label`: the gene label is the `gene` attribute (an explicit symbol: NCBI writes it on the lines of a gene that has one; the CDS line, else its mRNA, else its gene), else the `Name` of the `gene` line the CDS belongs to (its `Parent` chain), **never the `Name` of a `CDS` or an `mRNA` line**, and a gene-line `Name` that only repeats the gene's own `locus_tag` or `ID` is no label (`name_repeats_identifier`: NCBI writes the locus tag as the `Name` of a gene with no symbol, 8,506 of Af293's 10,085 gene lines, and the GenBank of the same genome writes no `/gene` for them, T364: "no locus tag as a gene symbol"). The consolidation's `extract_gene_identity` applies the same rule to a GenBank record (the `Name` of the `gene` feature counts, the CDS's does not), the synthesis no longer copies a CDS or mRNA `Name` to the records it builds, and the icsbgc GenBank reader reads `/gene` alone. The identifier chains are not labels and are unchanged: `locus_tag`, else `ID`, else `Name` for icsbgc's locus tag of a CDS with neither, and the `locus_tag` / `gene` / `ID` / `Name` / `protein_id` order of CASSIS, SMIPS, starfish and InterProScan (`cassis._GFF_ID_ATTRIBUTES`, `_GENBANK_ID_QUALIFIERS`), which pick a gene's key, not its name. **Af293 (`GCF_000002655.1`, copies of the GenBank and of the FASTA + GFF3):** the synthesis's `gene_name` was an `XM_` accession for 9,823 of 9,823 genes and is now `null` for 8,422 and the symbol for 1,401, equal to the native GenBank's for 9,823 of 9,823 (the consolidated `fungi_bgc_consolidated.gbk` of the FASTA + GFF3 route had 19,646 `/gene="XM_..."` and 9,823 `/Name=` qualifiers and has 0 of each); `funsuite consolidate --only icsbgc` on the four loci gives the same 31 genes with the same names from the GenBank and from the FASTA + GFF3 (before: 31 of 31 differ, the 11 symbols among them lost); and the region GenBank, FASTA and GFF3 files and the summary that `funsuite icsbgc` writes from the two inputs, `--skip-cassis` and with `cassis.pl`, are the same feature by feature and qualifier by qualifier but for the sample name (before: 2 and 25 `/gene` accessions). The GenBank route is byte-identical to what it wrote before; the FASTA + GFF3 route differs only by the `/gene` of those genes.

**A GFF3 is read the same way by every tool (T402).** `consolidation/genome_io.py::read_gff3_gene_models` reads the `gene`, `mRNA` and `CDS` lines once for the FASTA + GFF3 synthesis and for `funsuite icsbgc`: the `CDS` lines of one coding sequence (the lines that share an `ID`, T409 below) are its parts (one location in transcript order, one protein), and every value is percent-decoded (`product=Pfs%2C NACHT` is `Pfs, NACHT`; GFF3 v1.26) after the split on commas, so the labels of §3.2 are the text the annotator wrote, not its escapes (on Af293, 169 `%2C` in 164 of the 19,646 features of the synthesis; nothing else of the synthesis changed).

**Which `CDS` lines are one CDS: the `ID` first (T409, decision 48, the user's answer of 2026-10-22).** The GFF3 specification (v1.26, `ID` of "Column 9: attributes") says that "all lines that share an ID must collectively represent a single feature", that an `ID` is "required for features ... that span multiple lines", and that `Parent` "can *only* be used to indicate a partof relationship"; upstream's `seqret` (`featGff3FromLine`, `ajfeatread.c`) makes the lines that share an `ID` one feature (a `join(...)`) and uses a `Parent` only to hang that feature under its parent. `read_gff3_gene_models` followed the other order until T409 (the `Parent` first, the rule the synthesis got in T309) and now follows theirs: **a group's key is the `CDS` line's `ID`, else its `Parent` (the first value), else its coordinates**, and the group is labelled by its first line (`seqret` also keeps the first line's attributes). What a FunSuite user gets in each case:

| the GFF3 | now (`ID` first) | before (`Parent` first) |
| --- | --- | --- |
| NCBI, funannotate, Fungal_ICSBGCs' `Cluster_1`: every exon line of a CDS carries the same `ID` and `Parent` | one protein per gene | one protein per gene: **the same groups** (Af293 30,114 lines, 9,823 CDS; *Pleurotus albidus* MPD161 86,760 lines, 13,836; `Cluster_1` 51 lines, 18) |
| the specification's canonical gene (Figure 1): `mRNA00003` has `cds00003` and `cds00004`, two translation starts | **two proteins** for that mRNA (four for the gene: the figure's four CDS) | one chimera of the two overlapping reading frames (three CDS for the gene) |
| one `ID` on two `Parent`s (a CDS shared by two transcripts, a writer that repeats an `ID`) | one protein, labelled by the first line | two fragments, one per `Parent` |
| an `ID` per exon under one `Parent` (`ID=T.CDS.1`, `ID=T.CDS.2`) | **one CDS per exon line, each translated alone**: a protein cut into fragments, PF05141 scanned on each, and `funsuite icsbgc` says how many transcripts are in that position | one protein |
| `CDS` lines with no `ID` | one CDS per `Parent` transcript (FunSuite's second key; `seqret` keeps each such line a feature of its own, which the specification allows for a single-line feature) | same |
| no `ID` and no `Parent` | one CDS per line (the coordinates) | same |

The third and fourth rows are the price of the specification's rule, which the user chose over keeping the `Parent` first (the recommendation of card T409, whose failure would have been a transcript that encodes two proteins). The reader cannot tell numbered exons from two reading frames, so it counts them: `Gff3GeneModels.transcripts_with_several_cds()` and, in `funsuite icsbgc`, one sentence of `GenomeData.notes` (the run log, the manifest and `metadata.tool_runs["icsbgc"].notes`): `N transcript(s) of the GFF3 have CDS lines with more than one ID (first: <transcript>): each ID was read as one CDS ... if those IDs only number the exons of one protein, the CDS lines of a protein must share one ID`. The fix for such a file is on its side (one `ID` for the `CDS` lines of a protein, which the specification asks for). The FASTA + GFF3 synthesis reads the same groups and has no notes channel; it gives the proteins of one gene its locus tag (taken from the mRNA's `Parent`, as for the isoforms of a gene) and, for the proteins of one mRNA, its `ID` too, so two such proteins differ by location and sequence alone. **Measured** (base = the tip of T402 part 3): on Af293 and on the funannotate GFF3 of *Pleurotus albidus* MPD161 the groups are identical to the base (same parts, same order), the synthesis makes the same 19,646 and 27,672 features to the qualifier, `funsuite icsbgc --skip-cassis` writes the same files byte for byte (Af293 from the GFF3 and from the GenBank), and the `Cluster_1` comparison with `seqret`'s own output still reads 18 of 18 equal; Af293 with the `CDS` lines stripped of their `ID` reads the same 9,823 CDS. The price, measured on Af293 rewritten with one `ID` per exon line (`ID=cds-XP_...1`, `.2`, ...): 30,114 CDS instead of 9,823, 9 PF05141 hits instead of 4, three of the four loci back to an exon's span (`AFUA_3G13690` 358 bp, score 108.8, where the gene is 1,742 bp, 318.6; `AFUA_4G01370` 361 bp, 83.6, where it is 1,914 bp, 196.9; `AFUA_5G02660` 1,523 bp, 181.2, where it is 2,336 bp, 310.7) and the note naming 7,918 transcripts.

The tools that read the same input files or records follow the same rule (T309): the FASTA + GFF3 synthesis (`genome_io.create_records_from_fasta_gff`) copies a GFF3's identity attributes only (`ID`, `Parent`, the gene label as `/gene`, `product`, `protein_id`, ... : `IDENTITY_QUALIFIERS`) onto the CDS it builds, never `Dbxref`, `Ontology_term`, `EC_number`, `note` or an annotator's own keys (KEGG, EggNog, ...), so the records the consolidation, the MIBiG search, BiG-SCAPE, CASSIS, SMIPS and starfish read carry no functional note (on *Pleurotus albidus*' funannotate GFF3, 13,836 CDS: every consumer reads the same identity, protein, gene table and gene models as before; `Dbxref`/`db_xref`, `note`, `Ontology_term` and `EC_number` were cut from 9,454, 10,096, 7,111 and 2,058 CDS); a BiG-SCAPE slice of the assembly keeps each gene model's identity only (§2.2: an input `/gene_kind` never marks a core gene); icsBGC flags a flanking gene from upstream's own Pfam-A search, not from the input's `PFxxxxx` tokens (§2.1, icsbgc); and Chemical Structure's RiPP precursor hunter reads antiSMASH's own annotation of a region's genes, not the input qualifiers antiSMASH copies into its region files (`docs/chemical_structure.md` §4.7).

---

## 4. Consolidation Mechanics (FunSuite Consensus Merger)

Candidate BGC predictions from heterogeneous tools have varying boundaries and naming schemes. FunSuite's own consensus merger (`consolidation/consolidator.py::sweep_consensus_windows`, driven by `consolidation/merger.py::ConsensusMerger`) harmonizes them using coordinate-space interval sweeping. No upstream consolidation tool is wrapped or run: the merge is FunSuite-internal code, and every `ConsolidatedBGC` it writes carries `method: funsuite-heuristic:consensus-sweep` (see `docs/data_dictionary.md` §0) so consumers never mistake the consensus boundaries for a third-party tool's output. In the web app the stage is reported as `consensus` ("FunSuite Consensus Merger").

### 4.0 The stages a consolidation reports (T153)

`consolidate_sample` runs, in this order, the MIBiG DIAMOND search, BiG-SCAPE, the consensus merge and (when asked for) CoreFinder, and tells its reporter about each one as it runs: `start_tool` right before the program starts and `complete_tool` right after it succeeded (`consolidation/etl.py::ConsolidationStages`; the names are `STAGE_MIBIG`, `STAGE_BIGSCAPE`, `STAGE_MERGE`, `STAGE_COREFINDER`). `funsuite consolidate` and `funsuite bgc-mining` therefore print a `Tool i/n` line per stage, and each stage has its own log in the run directory (`bgc_mining/tool_<i>_<name>.log`). The stages counted are the ones this consolidation runs (the options and the candidates decide which). `funsuite consolidate` (and the `bgc_consolidation` rule, which calls it) numbers them from 1, inside its own `Consensus Consolidation` tool; `funsuite bgc-mining` and the web job number them **after the mining tools** (T168: `discover_bgcs` tells the consolidation how many tools it ran through the reserved keyword `tools_before` of `consolidate_sample`, which is no option of `funsuite bgc-mining`): one antiSMASH run and a full consolidation print `Tool 1/1: ANTISMASH`, `Tool 2/5: MIBiG DIAMOND search (KnownClusterBlast scoring)`, `Tool 3/5: BiG-SCAPE Clustering`, `Tool 4/5: FunSuite consensus merge` and, when CoreFinder is asked for, `Tool 5/5: CoreFinder`; the total of a line is what is known when it prints (the mining lines cannot count stages whose existence depends on the candidates found), and with several genomes every genome's consolidation continues from the same mining tools. A stage that is skipped, reused (a BiG-SCAPE or CoreFinder run whose record matches) or that has nothing to run on is never started; a stage that fails is never completed (BiG-SCAPE and the MIBiG search end the consolidation with their error, CoreFinder's failure is recorded in `metadata.corefinder`). The outputs are unchanged. The web job maps the names to its cards (`JobPipelineReporter._map_tool_id`): the MIBiG search (`mibig_blast`, T168), BiG-SCAPE, FunSuite Consensus Merger and CoreFinder cards are `running` only while their own stage runs and `completed` with that stage's time, so one BGC Mining card is running whenever the job is busy; a skipped search is `bypassed` from the start and a consolidation with no candidate leaves the card `bypassed` with that reason.

### 4.1 Reciprocal Overlap & Clustering
- Candidate predictions on the same scaffold with base-pair overlap ($\ge 1\text{ bp}$) are clustered into a single consensus locus.
- The consensus boundaries are defined by the maximal spanning coordinate interval $[\min(\text{start}), \max(\text{end})]$.
- If a CASSIS evidence record is part of the cluster, its span (the start of the first and the end of the last gene of the cluster `cassis.pl` reported, read from `CLUSTER/<first>_to_<last>/` and the wrapper's `annotation.tsv`; T33; since T369 an anchor's one `CASSIS` record is its cluster with the most genes) is recorded in `cassis_boundaries`; `null` otherwise. `cassis.pl` runs only for the anchor genes given to `funsuite cassis`, so most clusters carry `null`.
- Every CASSIS prediction that came with the cluster's records, antiSMASH's own (`--cassis`, the subregions of its regions, kept or dropped by its containment filter) and each `cassis.pl` cluster, is listed in `cassis_boundary_evidence` (T259, §2.1 "Reading antiSMASH 8 output"), sorted by start, end, anchor and method, the `cassis.pl` clusters that are not their anchor's `CASSIS` record included (T369). The list is evidence: it adds no tool to the tier count and moves no consensus boundary, and nothing in it is chosen over another prediction of the same anchor. The BGC page shows it in a collapsible "CASSIS boundaries" card under the track (T318): the predictions somebody kept (antiSMASH in its region, FunSuite by its most-genes rule where the tool predictions record it) with a span strip each, the others behind a disclosure per anchor, in the record's words, with no ranking of the two implementations (`web/src/utils/cassisBoundaries.ts`).

### 4.1.1 Scaffold names: one spelling per assembly record (T107)

The merger groups candidates by the exact scaffold string, so every tool's name for a record must reach it as the same string. Tools spell one record differently: antiSMASH and icsBGC write the record id (`NC_007199.1`, the GenBank `VERSION` line), while FunBGCeX writes the LOCUS name (`NC_007199`; upstream `SeqHandling.py` takes `record.name`), which NCBI files leave unversioned. `consolidate` therefore resolves every name against the assembly's **record ids**, never against the keys of the loaded record dictionary (`load_or_synthesize_genome_records` also keys each versioned record under its unversioned name so that lookups such as a GFF3 `seqid` work; that alias is not a scaffold name):

- `known_scaffolds` is `assembly_record_ids(records)` (`{rec.id for rec in records.values()}`). `standardize_scaffold_name` returns a name equal to a record id as is, else the one record whose id without the version equals the name's, so `NC_007199` becomes `NC_007199.1` for every parser. Ids without a dot (`scaffold_1`) are unchanged.
- `ConsolidationEngine.extract_predictions` applies that rule to every raw BGC's `scaffold` and every starfish captain's `contig` after the parsers ran, so no parser, present or future, can leave a second spelling of one record behind. Consequences: one locus found by FunBGCeX and antiSMASH is one BGC, the nearest-captain lookup (§4.3, which only counts captains on the BGC's own contig) works for FunBGCeX rows, and `consolidated_id`, the staged BiG-SCAPE record names and the TSV/GFF3/GenBank exports carry the versioned name for FunBGCeX rows too.
- Ambiguity is never resolved by guessing. When several records share a name without their version (`NC_007199.1` and `NC_007199.2`), the unversioned name gets no lookup alias, a warning names the candidates, and the tool's name is kept, so its BGCs stay apart from both records.
- The unversioned alias stays a lookup key only where a name given without the version must still find a record: the loaded record dictionary, the GenBank export and the cluster export. Reports written before T107 hold FunBGCeX rows under the unversioned name; they still load (`scaffold` is a free string) and Chemical Structure and Chemical Classification still find the antiSMASH region of such a record (`locate_antismash_region` compares the record id without its version). Consolidating again writes the record id.

### 4.2 Agreement Tiers
Each consensus cluster is assigned an agreement tier based on multi-tool consensus:
- **High Tier**: Supported by $\ge 4$ distinct tools (highest confidence).
- **Medium Tier**: Supported by $2$ or $3$ distinct tools.
- **Low Tier**: Detected by only $1$ tool (singleton / tool-specific candidate).

Only detecting tools are counted (T447): CoreFinder, BiG-SCAPE and the MIBiG search annotate a BGC and never add to the count or the tier (`models.ANNOTATOR_TOOL_KEYS`; one helper, `detector_tool_names`, serves the JSON and the TSV, GFF3 and GenBank exports).

The two limits are `consolidator.CONSENSUS_TIER_MIN_TOOLS` (`{"High": 4, "Medium": 2}`); no option changes them, and a web job records them with its other thresholds (below).

### 4.2.1 Per-gene detector support (T443 part a, board decision 56)

The consensus envelope is the union of every overlapping prediction (§4.1), and the tier above counts tools. Neither says how many *independent kinds of evidence* put a given gene in the cluster: a gene may lie in antiSMASH's region and in no other tool's prediction, while the next one is in all four. Card T443 (audit C02, C11, C21) builds on that in four parts: (a) record, for every gene, which detectors predicted it and of which type (this section); (b) a **core extent** inside the envelope, which Chemical Structure, Chemical Classification and Bioactivity & Properties read, with a switch back to the envelope; (c) splitting a component with more than one independent core anchor (fumagillin, pseurotin and fumitremorgin are one BGC today); (d) tiers by evidence type. Part (a) changes nothing else: the envelope, `consensus_tier`, `tool_count`, `is_core`, the gene list of a BGC and the TSV, GFF3 and GenBank exports are what they were (measured, below).

**Detector types** (`consolidation/detector_support.py`; `models.DetectorType`; provisional values, the PI may revise them, and `metadata.gene_support.rule_version` changes with them):

| Type | Tool | What its evidence is |
| :--- | :--- | :--- |
| `rule_hmm` | antiSMASH | the profile-HMM rules of the tool |
| `curated_homology` | FunBGCeX | homology to the curated fungal clusters of the FunBGCs database |
| `learned` | f-BGM | a model trained on fungal clusters, over the genome's proteins |
| `promoter` | CASSIS (`cassis.pl` and antiSMASH's own `--cassis`) | co-regulation: shared promoter motifs around an anchor gene |
| `anchor` | icsbgc | one PF05141 anchor gene (an isocyanide synthase), delimited by CASSIS when it can be |

CoreFinder (gene roles), BiG-SCAPE (families) and the MIBiG search (hits) annotate a BGC and are not detectors (T447); starfish calls no BGC (candidate captains only). None is a type. A BGC Mining tool the table does not know is recorded with a `null` type and counted nowhere, never given one by guess. SMIPS is not a BGC Mining tool any more (decision 41).

**CASSIS is a type for boundaries only.** antiSMASH seeds its own CASSIS runs, so for a *tier* `promoter` is folded into `rule_hmm`. Each gene records both: `support_types` (what a boundary counts, `promoter` included) and `tier_types` (what a tier would count); the fold is in `metadata.gene_support.tier_fold`. The CASSIS predictions that count are the ones somebody kept: the `CASSIS` record of `cassis.pl` (the anchor's one prediction, §2.1, T369) and the subregions antiSMASH kept in its regions (`CassisBoundaryEvidence.in_antismash_region`). The other `cassis.pl` clusters of an anchor and the subregions antiSMASH's containment filter dropped stay boundary evidence (`cassis_boundary_evidence`) and add no support.

**A gene is inside a prediction** when the tool lists it (`all_genes` or `core_genes` of the record) **or** the gene lies wholly inside the prediction's 1-based inclusive span. Both are needed. FunBGCeX writes only the first and last locus tag of a cluster (`allBGCs.csv`; §2.1 "Reading FunBGCeX output"), so its interior genes are inside by span alone, and an antiSMASH region whose GenBank is missing lists no gene while its span is known. Each detector entry names how (`membership`: `listed`, `span` or both), so a tool whose list and coordinates disagree shows. A gene that merely overlaps the edge of a prediction is not inside it. On the Af293 run the alternative rule (any 1-bp overlap) differs for 30 of 1,066 genes: the 28 genes below, which it would credit to antiSMASH although antiSMASH's own region file does not list them, and 2 that gain a second type.

**Where it lives.** `GeneFeature.detector_support` (`GeneSupport`: `method`, `support_types`, `tier_types`, `detectors`; each `GeneDetector` has `tool_name`, `detector_type`, `prediction_ids`, `membership`), written by `ConsensusMerger` for every gene it makes, and `metadata.gene_support` (`GeneSupportMetadata`: `rule_version`, `method`, `detector_types`, `tier_fold`, `membership`), written by `consolidate_sample`; `docs/data_dictionary.md` §1.G, §3, §3.A and §3.A2. `null` on a gene is *not recorded* (a report written before T443 loads unchanged); a gene of the envelope that no detector predicted has empty lists. The vector itself is a record of detectors; since part (b) the same record carries `in_core` and `core_basis` (§4.2.2), and no export (TSV, GFF3, GenBank) carries the vector.

**Measured on the real Af293 run** (`results/GCF_000002655.1`: antiSMASH 8.0.4 `full`, f-BGM, FunBGCeX, icsbgc; 53 BGCs, 1,066 genes; `funsuite consolidate --skip-bigscape --skip-mibig-blast` with `origin/main` and with T443 a on a copy of the tool outputs): the JSON is the base's byte for byte once the new keys are removed (`indent=2` text equal, key order equal), and the TSV, GFF3 and both GenBank files are byte-identical; the vector adds 0.44 MB to the compact JSON (1.02 to 1.46 MB, 416 bytes per gene). Genes by number of distinct types (types counted for a boundary): 28 with none, 329 with one, 363 with two and 346 with three or more; by the types a tier counts: 28, 616, 298 and 124. The 28 genes with none each overlap the edge of an antiSMASH region, and so of the envelope, without being in the region's GenBank file (the envelope takes a gene that overlaps it by 1 bp, unchanged by part a); `docs/remediation/tasks/T443-core-extent-envelope-split-and-evidence-tiers.md` has the per-BGC table and the fumagillin, pseurotin and fumitremorgin BGC (`BGC_050_NC_007201.1`, 58 genes) gene by gene.

### 4.2.2 The core extent and the envelope (T443 part b, board decisions 56 and 57)

The envelope (§4.1) is the union of every overlapping prediction. On *A. fumigatus* Af293 its gene-level Jaccard against the 19 boundary-defined characterised clusters is antiSMASH's, median 0.259 (audit C02), and every step after BGC Mining ran on gene sets 3 to 4 times too large. Part (b) records, beside it, a **core extent** (`ConsolidatedBGC.core`, `consolidation/core_extent.py`, `method` `funsuite-heuristic:core-extent`) and the envelope said as an extent (`ConsolidatedBGC.envelope`), writes `in_core` and `core_basis` on every gene's `detector_support`, and lets the steps after BGC Mining read the core with a switch back to the envelope (Chemical Structure: `docs/chemical_structure.md` §4.13). BGC Annotate keeps annotating the envelope. The rule and its numbers are **provisional** (decision 56): they live in `TOOL_DEFAULTS["core_extent"]` (`min_detector_types` 2, `run_gap_genes` 2, `backbone_in_core` true; a `FIXED_SECTIONS` entry, so no flag, no config key and no web option: a run cannot vary them and the principal investigator revises a number by editing the table), the rule's own revision is `CORE_RULE_VERSION`, and `core_rule_version()` (`1:k2g2b1`) joins the two and is recorded with every core and in `metadata.core_extent`, so a revised number is a revised version. The calibration is the held-out genomes' (T441), never Af293, which is the regression fixture (`tests/test_af293_regression.py`, `TestCoreExtent`).

**The rule.** A gene of the BGC is in the core when it meets any of three clauses:

1. **`detector_types`.** It has at least `min_detector_types` distinct detector types (§4.2.1), counted as a *tier* counts them (`GeneSupport.tier_types`: CASSIS folded into antiSMASH's `rule_hmm`, board decision 57 of 2026-10-28). Counting CASSIS apart would make 709 Af293 genes qualify, 422 do with the fold: 287 genes are antiSMASH plus antiSMASH's own CASSIS and nothing else.
2. **The tightest prediction that holds a backbone gene.** A *backbone gene* is a gene a detector calls a core gene: a `core_genes` entry of a detector's prediction (antiSMASH's `biosynthetic` gene kind, FunBGCeX's core enzymes, f-BGM's putative core enzymes, icsbgc's anchors, a CASSIS anchor) or a `gene_annotations` entry with `is_core`, read from what the consolidation already holds and never guessed; an annotator's call (CoreFinder, T447) is not read. For each backbone gene the sources are tried in this order and the first that holds it wins: the **tightest FunBGCeX prediction** that contains the gene (fewest genes of the BGC, ties to the shorter span, then the earlier start); else the **CASSIS prediction antiSMASH kept** around the gene as its anchor (`in_antismash_region`; subregions antiSMASH's containment filter dropped and subregions anchored on another gene are not used; of several, antiSMASH's own best, the highest abundance and then the lowest motif score, as its `cluster_prediction.py` orders them); else the **best `cassis.pl` prediction** around it as upstream's `CassisToClusters.py` reads it. That last reading was verified on 2026-10-28 against `ReproducipleScripts.md` of `gnick18/Fungal_ICSBGCs` (commit `a03dc79`, lines 1188 and 1189): the **first row** of `<anchor>_all_predictions.csv` ("the best hit"), its first gene `split('+')[0]` and its last gene `split('+')[-1]`, so a promoter shared by two divergent genes is cut to the outer gene, as `parsers/cassis.py` and `icsbgc.py` already do. It is never the widest or the narrowest prediction of the anchor: the `CASSIS` record the consolidation keeps for an anchor is the cluster with the most genes (T369), which is not the first row. An icsbgc locus that `cassis.pl` delimited (`boundary_method` `upstream:cassis@...`) is that same first-row prediction; one antiSMASH's CASSIS delimited is read through antiSMASH's own record. A `cassis.pl` prediction that names a gene outside the BGC, or records no prediction table, is not placed and a note says so (`CoreExtent.notes`).
3. **`backbone_gene`.** It is a backbone gene. The decision's text names clauses 1 and 2 only. Without this clause a BGC whose only evidence is one detector, with no FunBGCeX or CASSIS prediction around the backbone gene (an antiSMASH run without `--cassis`, an f-BGM-only BGC), has an empty core: on *Rickiella edulis*, which has no CASSIS and no f-BGM, 5 of 39 BGCs would. It changes no gene of Af293, where every backbone gene is already in the core through clause 1 or 2. `backbone_in_core` switches it off.

The rule is then applied **per contiguous run**. Take the BGC's genes in coordinate order; a gene that meets none of the clauses is *unsupported*. Two core genes with no more than `run_gap_genes` unsupported genes between them are one run and those genes join the core (basis `gap_bridge`); a larger gap starts a new run. `core.runs` lists the runs; a BGC whose core has several runs stays one BGC here (§4.2.3 cuts a BGC between independent anchors). A BGC with no gene that meets a clause has an **empty** core with its reason (`status` `empty`): never the envelope. How a step reads an empty core, and a BGC that records none (a report written before part b), is the step's own rule and is recorded (`docs/chemical_structure.md` §4.13). Starship captains (`starfish`) are flagged (`CoreExtent.starship_captain_genes`: the genes of the BGC starfish called candidate captains) and never excluded by any clause. `contig_edge` (the extent touches an end of its contig) is recorded for the envelope, the core and each run, `null` where the contig's length is not known (no assembly record) and the extent starts after base 1.

**Where it lives.** `ConsolidatedBGC.core` (`CoreExtent`: `rule_version`, `status`, `reason`, `start`, `end`, `gene_count`, `contig_edge`, `runs`, `backbone_genes`, `boundary_sources`, `starship_captain_genes`, `notes`; `CoreRun`, `CoreBoundarySource`), `ConsolidatedBGC.envelope` (`EnvelopeExtent`), `GeneSupport.in_core` / `core_basis` (the words `detector_types`, `funbgcex_prediction`, `antismash_cassis`, `cassis_pl`, `backbone_gene`, `gap_bridge`) and `metadata.core_extent` (`CoreExtentMetadata`: the rule version, the constants, the source order, what each word means), written by `ConsensusMerger` and `consolidate_sample`; `docs/data_dictionary.md` §1.H and §2.B to §2.F. Every field is additive: a report written before part (b) loads, and `null` is *not recorded*, never an empty core. The consolidated TSV (and BGC Annotate's annotated TSV) append six columns after the captain's, only for a report that records a core (`core_status`, `core_start`, `core_end`, `core_gene_count`, `core_runs`, `core_rule_version`; dictionary §2.F); the GFF3 and GenBank exports are the envelope's and are byte-identical (a per-gene `in_core` attribute is card T467's, with the web column).

**Measured on the real Af293 run** (53 BGCs, 1,066 genes; the same tool outputs as §4.2.1, `funsuite consolidate`; in-sample: Af293 is in MIBiG, FunBGCs and f-BGM's training data, so this is the regression fixture and not a calibration). The core holds 484 of the 1,066 genes (median 8 genes a BGC against 22 for the envelope); 51 BGCs have one run and two have two (`BGC_050`, which still holds fumagillin, pseurotin and fumitremorgin, and `BGC_002`); no core touches a contig end (3 envelopes do). The median Jaccard of each characterised cluster with its best core is **0.600** (the envelope's is 0.259), the 21 clusters' backbone genes are all in a core, and 4 of the 158 genes of the clusters are missing from their best core (2.5 %: one of trypacidin, three of sartorypyrone, antiSMASH-only genes outside every prediction around the backbone). The clauses overlap almost entirely on this genome: of the 484 genes, 418 meet clauses 1 and 2, 39 clause 2 alone (FunBGCeX's prediction around a backbone gene of a FunBGCeX-only BGC), 21 come through antiSMASH's CASSIS around the backbone gene of an antiSMASH-only BGC, 4 meet clause 1 alone and 2 are bridged; no gene is in the core by clause 3 alone. A variation of the numbers (`min_detector_types` 3; `run_gap_genes` 0, 1 or 3) leaves the median at 0.600; `min_detector_types` 1 gives 1,038 genes and the envelope's median 0.259. `docs/remediation/tasks/T443-core-extent-envelope-split-and-evidence-tiers.md` has the per-cluster values and the sources of the extent of every backbone gene.

### 4.2.3 Splitting a consensus BGC that holds several independent core anchors (T443 part c, board decisions 56 and 57)

The consensus joins every prediction that overlaps another by 1 bp, so one consensus BGC can hold the backbones of several clusters: on Af293 `BGC_050` held the fumitremorgin, fumagillin and pseurotin clusters (audit C02) and `BGC_044` the gliotoxin NRPS and an unrelated terpene synthase (CHEM-03). Part (c) cuts such a BGC (`consolidation/split.py`, `method` `funsuite-heuristic:split-independent-anchors`, the module docstring has the whole text). Nothing downstream is special-cased: a part is a BGC with its own genes, envelope, core, tier, class, predictions and id.

**Anchors.** An anchor is a core gene (a gene a detector calls a core gene, §4.2.2) of a scaffold-forming class in the user-approved routing mapping (`routing_mapping.py`, T226: NRPS, PKS, terpene synthase, isocyanide synthase ...), or a DMATS when no core gene of the BGC forms a scaffold (`sole_core`); a tailoring core (a prenyltransferase, a terpene precursor synthase) is never an anchor. A gene's classes come from the labels the detectors wrote (FunBGCeX's per-protein calls, f-BGM's putative core enzymes, icsBGC's anchors, and the rule of the antiSMASH protocluster whose core holds it); a label the mapping has no row for gives no class and a note.

**Which anchors are one BGC.** Two anchors are one group when (1) one antiSMASH **protocluster** holds both (their core locations), (2) one antiSMASH **candidate cluster of a hybrid kind** holds a protocluster of each, (3) one **curated entry** (MIBiG, through antiSMASH's KnownClusterBlast) paired genes of its own with both, (4) they are fewer than `min_anchor_gene_distance` genes apart, (5) their groups' gene ranges interleave, (6) a prediction of a detector type listed in `prevented_by_types` holds both, or (7) no anchor of either group lies in an antiSMASH protocluster (antiSMASH's protoclusters are the rule's candidate split points, so without antiSMASH nothing splits). **What the candidate kinds mean** (antiSMASH 8.0.4, `common/secmet/features/candidate_cluster/__init__.py`): `chemical_hybrid`, protoclusters that share a cluster-defining CDS (the pseurotin NRPS and T1PKS protoclusters share `AFUA_8G00540`); `interleaved`, protoclusters whose core locations overlap and share none; `neighbouring`, protoclusters whose neighbourhoods overlap and nothing else (what every cluster of a crowded region has: Af293's `region001` of NC_007201.1 is one); `single`. `chemical_hybrid` and `interleaved` count as "one hybrid rule" (their cores are one unit; `hybrid_candidate_kinds`), `neighbouring` does not. antiSMASH is judged at the **protocluster** level, not the region's: the region always holds every anchor of the BGC.

**What does not keep two anchors together (decision 57).** A FunBGCeX cluster that holds both anchors does not (the decision, against the recommendation: fumagillin and pseurotin are two BGCs although FunBGCeX's `BGC53` holds both). Measured on Af293 and Rickiella, an f-BGM prediction, a CASSIS prediction (antiSMASH's per-anchor window or a `cassis.pl` cluster) or an icsBGC locus that holds both does not either, by default (`prevented_by_types: []`): f-BGM's `BGC_18` holds the fumagillin terpene cyclase `AFUA_8G00520` and the pseurotin synthase `AFUA_8G00540`, f-BGM's `BGC_12` holds gliP and the terpene synthase `AFUA_6G09770`, and the CASSIS windows of both ends of the `AFUA_8G00520` / `AFUA_8G00540` pair hold both, so letting any of them prevent a split leaves the supercluster whole and gliotoxin mixed. Each reading is a one-line change of `TOOL_DEFAULTS["split_rule"]["prevented_by_types"]` (the numbers are in the card's Outcome).

**"A gap of 2 or more genes".** The rule's sentence is read as the **index distance from one anchor gene to the next** (`min_anchor_gene_distance` 2 means one gene may lie between them). Read as two genes *between* them, the fumagillin terpene cyclase and the pseurotin synthase (one gene, `AFUA_8G00530`, between them) would be one BGC, which decision 57 does not want; the principal investigator may set 3. On Af293 that changes `BGC_050` (two parts, fumagillin and pseurotin one) and on Rickiella `BGC_014` (a RiPP precursor and a PKS two genes apart).

**The cut.** Between two groups, at the midpoint between the end of the left group's last anchor gene and the start of the right group's first anchor gene; each gene in between goes to the side of its own midpoint (contiguously). A part's envelope spans its genes (the first part from the BGC's start, the last to its end); its predictions are the ones that overlap it (a prediction that spans the cut is in each part's `tool_predictions`); its core is computed by §4.2.2's rule on its own genes. Ids: a whole BGC keeps `BGC_<NNN>_<scaffold>` and the counter counts consensus BGCs, so no other id moves; the parts are `BGC_<NNN>a_<scaffold>`, `BGC_<NNN>b_...` in coordinate order, each with `split_from` the id the whole would have had.

**Where it lives.** `ConsolidatedBGC.split_from`, `split_rule_version` and `anchors` (`BgcAnchor`: its classes, detectors, antiSMASH protoclusters, hybrid candidates and curated entries), `metadata.split_rule` (`SplitRuleMetadata`: the version, the constants, the rule in words and one `SplitDecision` for every BGC that held two or more anchors, split or not: the groups, what joined each pair, the cuts, the parts), `RawBGC.antismash_structure` (the protoclusters, candidate clusters and KnownClusterBlast pairings the antiSMASH parser reads from the JSON, `parsers/antismash.area_structure`; not copied into `ToolEvidence`); `docs/data_dictionary.md` §1.K and §2.G, §2.H. Every field is additive (`null` is "not recorded"). The numbers are `TOOL_DEFAULTS["split_rule"]` (a `FIXED_SECTIONS` constant: no flag, config key or web option) and move `split_rule_version`. **What it does not do:** it reads antiSMASH's KnownClusterBlast pairings only (the consolidation's own MIBiG search runs on the merged BGCs afterwards), a region read without its JSON has no protoclusters (so nothing in it splits), `consensus_class` of a part is the synthesis of the classes of the predictions that overlap it (so the three parts of `BGC_050` are all "Hybrid PKS-NRPS"), and BiG-SCAPE's edges name the first part a prediction overlaps. **BiG-SCAPE's reference family and family of a part** (T451): BiG-SCAPE puts a *record* in a family, so a part's `reference_family` is made of the entries reached through the records that lie wholly inside it, plus the entries reached through a record that spans the cut when antiSMASH's KnownClusterBlast paired the entry with a gene of the part; an entry no pairing places is left out of every part and listed in `metadata.reference_family_unplaced`. A part's `gcf_id` is the family of its own records first, else that of a spanning record, said in `metadata.gcf_id_from` (the other parts share it). Unchecked on real data: no Af293 run with the MIBiG references was made (it costs about 15 minutes); the rule is pinned on synthetic BGCs. Steps that read the envelope of a part (`--gene-scope envelope`, BGC Annotate) read the part's own genes. Chemical Structure routes each part on its own (`BGC_044a`, gliotoxin, is `A_ASSEMBLE`; the terpene synthase beside it is `BGC_044b`, `B_CLASS`).

**Measured on the real Af293 run** (53 consensus BGCs, 1,066 genes; the tool outputs of §4.2.1; in-sample, so the regression fixture and not a calibration): seven BGCs hold two or more anchors in different protoclusters and are cut into 15, so the report has **61 BGCs** and the same 1,066 genes, each in exactly one BGC (`BGC_002`, `013`, `016`, `020`, `044`, `047` into two, `BGC_050` into three); six more hold several anchors that one protocluster or one curated entry joins. No characterised cluster is split and none is merged. The envelope's median Jaccard rises from 0.259 to **0.333** and the core's from 0.600 to **0.722**: fumagillin 0.259 to 0.714 (core 0.341 to 1.000), pseurotin 0.103 to 0.352 (0.136 to 0.545), fumitremorgin 0.155 to 0.450 (0.205 to 0.500), gliotoxin 0.351 to 0.419 (0.650 to 0.722), neosartoricin 0.194 to 0.500, fumivaline 0.125 to 0.210. On *Rickiella edulis* (39 BGCs) two are cut (`BGC_006`, a terpene synthase and a PKS 8 genes apart, and `BGC_014`, a RiPP precursor and a PKS two genes apart): 41 BGCs.

### 4.3 Mobilome: starfish candidate captains (single genome)

starfish delimits a Starship by aligning its flanks against the same site left empty in *another* genome; `starfish insert` skips the captain's own genome (`main/insert:1455-1458`, clone `37a0544`). FunSuite analyses one genome per sample, so it has candidate captains and no elements (decision 7, `docs/remediation/README.md`). Consolidation (T77) does three things with a starfish run:

- **Report.** Every candidate captain goes into `ConsolidatedSampleReport.starfish_captains`, as `StarfishParser.parse_candidate_captains()` read it (T31). The upstream values keep `method: upstream:starfish@<version>`, and every record has `boundaries: null`, `boundary_method: not_computed` and `scope: single-genome`.
- **Proximity.** Each consensus BGC gets `mobilome.nearest_captain` from `nearest_captain_proximity` (`consolidation/consolidator.py`), labelled `funsuite-heuristic:captain-proximity`.
  - Only captains on the BGC's own contig count, and only those within `captain_max_distance_bp` of the BGC (T192; default **1000 bp**, inclusive: a captain exactly at the threshold is kept, `0` keeps only overlapping and touching ones). Set it with `funsuite consolidate --captain-max-distance-bp BP`, `funsuite bgc-mining --captain-max-distance-bp BP` or `consolidation.captain_max_distance_bp` in `config/config.yaml`; the web job runs the default (decision 21). A BGC with no captain within it has `nearest_captain: null`; every captain stays in `starfish_captains`, and the report's `metadata.captain_max_distance_bp` says which threshold applied. The log of the consolidation says how many BGCs have one. Before T192 there was no cutoff: a BGC hundreds of kb from the nearest captain still reported it (on the demo genome, every BGC did, at 56 kb to 3.2 Mb). A value larger than the contig gives that behaviour again. The threshold is the user's choice, not an upstream rule: starfish needs a second genome to place an element, so it gives no distance.
  - `distance_bp` is `0` on overlap, and otherwise the gap between the 1-based inclusive intervals (`max(starts) - min(ends) - 1`), so adjacent intervals give `0`.
  - `bgc_side` is `overlaps`, `3prime` or `5prime`, relative to the captain's strand. The starfish README describes "a 'captain' gene with zero or more 'cargo' genes downstream of its 3' end", so `3prime` is where cargo would lie *if* an element existed.
  - **Orientation against the BGC's first gene (T192).** The record also says whether the captain is oriented like the BGC's first gene: `captain_strand`, `first_gene_id`, `first_gene_strand` and `strand_relation` (`same`, `opposite`, `undetermined`). The first gene is the one the captain meets first walking from the captain into the BGC: the consolidated gene nearest the captain (for a captain left of the BGC its lowest-start gene, for one on the right the gene that ends last; ties to the lower start, then the locus tag; the captain's own gene never counts; `first_bgc_gene`). The genes searched are every CDS of the assembly that overlaps the consensus span, whatever the tools said about it, and the span is the union of the tools' predictions, so an edge gene can be an unclaimed flanking gene that no tool lists as part of the BGC: **this is the user's choice (2026-10-07, T196, option A), not a bug**; reading only the genes some tool lists would change the first gene of 4 of the 10 demo BGC / captain pairs and flip the relation on each. `undetermined` when the BGC has no gene record or the first gene's strand is not recorded (never read as forward). It is recorded beside `bgc_side`, not combined with it. A captain oriented like the first gene is more consistent with the BGC being the cargo of an element, if one existed; this is the user's criterion and a FunSuite heuristic on one genome, not a probability.
  - It is a distance and an orientation, nothing more. No "linked" verdict is made, because the element's extent is unknown: `starfish insert` accepts elements from 15 kb to 800 kb by default (`--length 15000-800000`).
- **No element fields.** A captain inside a BGC is still a distance of `0`, never a link: a single-genome run delimits no element, so `mobilome` holds `nearest_captain` and nothing else. The report has no element list, the consolidated GenBank has no `mobile_element` feature, and the consolidation has no element-linking code or distance setting (all removed in T90). T127 removed the five element fields that stayed behind as constants (always unlinked, `null` or `-1`) from the model, the web type and the exports, and with them the TSV's three element columns, the always-`False` element attribute of every GFF3 `gene_cluster` line and the GenBank writer's branch for Starship and captain qualifiers, which no input could reach.
  - **TSV columns.** `fungi_bgc_consolidated.tsv` has 17 columns where it had 20 (19 in a report written before T134 added `funbgcs_similar_bgc`): the three constant element columns (always `False`, `None` and `-1`; they stood between `core_genes` and `cassis_refined_bounds`) are gone. Whoever reads the TSV by position must shift the columns after `core_genes` left by three; a reader that looks columns up by header name is unaffected.
  - **The captain in the TSV, GFF3 and GenBank (T195, the user's decision of 2026-10-07).** The three flat exports carry what `mobilome.nearest_captain` records, so a BGC can be filtered on it without parsing the JSON: `nearest_captain` (the captain's gene ID), `captain_distance_bp`, `captain_side` (`overlaps` / `3prime` / `5prime`), `captain_strand_relation` (`same` / `opposite` / `undetermined`) and `captain_first_gene` (the first gene's locus tag). They are TSV columns 18 to 22, appended after the original 17 (which are byte-identical to the ones written before), attributes on the BGC's `gene_cluster` line in the GFF3 and qualifiers on its `region` feature in the GenBank. A BGC with no captain within `--captain-max-distance-bp` has empty cells (never `0`) and no attribute or qualifier, and so does a fact the record does not hold (an orientation in a report written before T192). A distance and an orientation, not a link: no "Starship" word, no new feature, and the threshold stays in the JSON (`metadata.captain_max_distance_bp`). Names, escaping rules and the one qualifier name past the INSDC length limit: data dictionary §4.C. To see them on the demo genome, whose nearest captain is 56,506 bp from a BGC, widen the threshold: `funsuite consolidate results/NC_007199.1 --captain-max-distance-bp 100000000 ...`.
  - **Old reports.** A report written before T127 holds the five constant keys in every `mobilome` object. It still loads: `MobilomeContext` ignores them (data dictionary §4), and re-running the consolidation writes none. A report written before T192 has none of the orientation fields and no `metadata.captain_max_distance_bp`; it loads, and its orientation is not recorded (never "same"): `captain_strand` is `null` only in such a record. Re-run `funsuite consolidate` to have them (a Snakemake run re-consolidates by itself: the rule gained a parameter).

Outputs of the removed heuristic engine (`starfish_elements.tsv`, `starfish_summary.json`) are not read. Element files of `summarize`, `insert` or `flank` in a starfish directory without a single-genome manifest stop the consolidation with "multi-genome starfish element calls are outside FunSuite's single-genome scope".

### 4.4 Consolidation under Snakemake: the configured strategy (T96)

The `bgc_consolidation` rule does not call the consolidation itself: like Chemical Structure, Chemical Classification and Bioactivity & Properties it runs a strategy that `workflow/scripts/run_consolidation.py` obtains from `StrategyFactory.get_mining_strategy`, named by `consolidation.strategy` in `config/config.yaml` (`consensus`, the only registered value; any other name, or a `null`, stops the workflow when it is parsed, naming the key and the choices). `ConsensusMiningStrategy` runs `funsuite consolidate results/<sample> --output-dir results/<sample>/consolidated` with `--cpus` from the rule's `threads`, `--timeout-min` from `timeouts.consolidation`, and each of the following only when the config sets it: `consolidation.min_overlap_bp` / `min_overlap_fraction` / `skip_bigscape` / `skip_mibig_blast` / `skip_corefinder`, `bigscape.cutoff` / `classify`, `mibig_blast.evalue` / `database_dir`, and the sample sheet's `organism` / `strain` / `taxonomy` / `tax_id` (`--organism` ... `--tax-id`). What is not set is not passed, so the command's own defaults (`src/funsuite_bgc_np/defaults.py`) apply. The report is therefore the one `funsuite consolidate` writes; the same run on the Af293 gliotoxin-region sample (antiSMASH region + FunBGCeX, real DIAMOND and BiG-SCAPE) gave the same JSON, TSV, GFF3 and GenBank as the in-process call the rule made before, apart from `created_at` and the run's own paths (BiG-SCAPE 2.0.3 numbers its families differently from one run to the next). `funsuite consolidate`, `funsuite bgc-mining` and the web runner are unchanged: they call `consolidate_sample` directly and never import a strategy. The rule script is also a command, which takes the same path with `--strategy`:

```bash
python workflow/scripts/run_consolidation.py results/NC_007199.1 --strategy consensus \
  --assembly data/genomes/NC_007199.1/NC_007199.1.gbk --threads 4 --skip-bigscape
```

**The rule consolidates the directories it declares (`funsuite consolidate --only`, T146).** `bgc_consolidation` declares the output directories of the active BGC Mining tools (`get_sample_mining_dirs`: the mining tools of `tools.bgc_mining`, `antismash` when none is listed, plus `corefinder/`, `mibig_blast/` and `bigscape/` when those are active), and `run_consolidation.py` now passes the names of exactly those directories below `results/<sample>/` to the command: `funsuite consolidate results/<sample> --only antismash,funbgcex,bigscape ...`. `--only DIR[,DIR...]` has the meaning it has on `funsuite bigscape` (T133): each entry is a directory name below the sample (or a path relative to it, or an absolute path below it), only those directories and, as without `--only`, their immediate subdirectories are searched for tool outputs (`ConsolidationEngine.extract_predictions(only=)`), and a directory that is missing or lies outside the sample is an error naming it (`consolidate --only: 'fbgm' is not a directory under ...`), raised before the reporter, any pre-flight or anything written. `funsuite bigscape`, `funsuite consolidate` and, since T148, `funsuite mibig-blast` share one reading of the option (`base.declared_directories`, and `adapters/base.py: declared_subdirectories` / `only_options` in the workflow). A tool that is no longer in `tools.bgc_mining` but whose directory an earlier run left under the sample is therefore not read as a current result, and it no longer reaches the MIBiG search, the staged BiG-SCAPE records or the merge. The directories of other steps and of consolidation itself (`base.NON_MINING_RESULT_DIRS`: `corefinder/`, `mibig_blast/`, `bigscape/`, `consolidated/`, `predicted_bgcs/`, ...) stay excluded from the predictions whether named or not (T108), which is why the rule can name every directory it declares; `<sample>/corefinder/` is still read as gene roles by `extract_corefinder_annotations`, independent of `--only`, and only while its run record matches the current antiSMASH regions. The report records the scope: `metadata.only` lists the names as given (`["antismash", "funbgcex", "bigscape"]`), and `tools_detected` the tools whose predictions were read; without `--only` the key is absent, as in every report written before T146, which load unchanged.

Without `--only` every tool directory present is read, as before: `funsuite consolidate <dir>` by hand, `funsuite bgc-mining` and the web runner (`discover_bgcs` passes no `only`). That is deliberate and a decision for the maintainer, not a side effect of this card: interactive use is often incremental (mine with antiSMASH, later with FunBGCeX, then consolidate both), so restricting `bgc-mining` and the web runner to the tools of the invocation would change what a consolidation contains. Whoever wants that can pass `--only` by hand; making it the default for `mine` is a separate change to propose, not made here.

Measured with the real tools (2026-09-30, Af293 `GCF_000002655.1`, real antiSMASH region files, real FunBGCeX output and the real icsBGC output of an earlier run left in `icsbgc/`; `tools.bgc_mining: [antismash, funbgcex, bigscape, consolidate]`, so `icsbgc/` is a leftover; the Snakemake `bgc_consolidation` rule from a scratch `-d`, `--cores 2`, MIBiG search skipped, real BiG-SCAPE 2.0.3; `bigscape_clustering` runs first): the code before the change logged `Parsed 44 prediction(s) from antiSMASH_8`, `Parsed 57 ... FunBGCeX`, `Parsed 4 ... icsbgc`, staged 105 records for BiG-SCAPE, reported `tools_detected: [FunBGCeX, antiSMASH_8, icsbgc]`, and BiG-SCAPE placed 8 of them in 4 GCFs, three consolidated BGCs carrying an `icsbgc` evidence; with the change the log has no `icsbgc` line, 101 records were staged, the command line was `--only antismash,funbgcex,bigscape` and `tools_detected` is `[FunBGCeX, antiSMASH_8]`. The same sample without the `icsbgc/` directory gave, on both versions, 101 records, no GCF, and TSV, GFF3 and GenBank files whose SHA-256 equal those of the changed code's run on the sample that has the leftover; the JSON of the three runs differs only in `created_at`, `metadata.only` and the BiG-SCAPE record's `output_dir` and `run_label` (6 leaf values of the whole report).

**The sample directory must exist (T160).** `funsuite consolidate`, `funsuite bigscape` and `funsuite mibig-blast` check their sample directory first, before `--only`, the reporter, the pre-flight and any work: a path that does not exist (a mistyped sample name) or is not a directory is a usage error, exit 2, `funsuite: error: Input path does not exist: <absolute path>` or `Input path is not a directory: <absolute path>` (the wording of `funsuite chemical-structure`, `classify` and `bioactivity`, T136), and nothing is made: no `logs/` in the current directory, no `<sample>/logs/`, no `<sample>/consolidated/`. Before, `consolidate` made the directory, wrote an empty `consolidated/` set, reported "Consolidated 0 BGC(s) across 0 tool(s)." and exited 0, while `bigscape` and `mibig-blast` ran their pre-flight and ended in a `FileNotFoundError` traceback (exit 1), each leaving a `logs/` in the current directory. A directory that exists reaches the `--only` check unchanged (its messages are those of T133, T146 and T148). The Snakemake rules never hit the check: each declares the tool directories below `results/<sample>/` as inputs and passes them as `--only`, so `results/<sample>` exists before the command starts; `funsuite bgc-mining` and the web runner consolidate in-process (`discover_bgcs`, only for a sample directory that exists) and never go through these handlers.

**The `mibig_blast` rule searches the directories it declares too (`funsuite mibig-blast --only`, T148).** The third command that reads the tools' predictions, `funsuite mibig-blast` (`ConsolidationEngine.mibig_blast_sample`, the `mibig_blast` rule, which declares `get_primary_mining_dirs`: the mining tools of `tools.bgc_mining`), called `extract_predictions` without `only`, so a leftover `icsbgc/` was searched against MIBiG as a current result and its ranking written into `results/<sample>/mibig_blast/`; and since T146 consolidation leaves that directory out, so the rule's summary no longer recorded the search consolidation asks for (`queries_sha256` differed) and consolidation searched again. `funsuite mibig-blast <dir> --only DIR[,DIR...]` has the meaning it has on `funsuite consolidate` (one reading of it, `base.declared_directories`; the CLI checks it through `_only_argument`, label `mibig-blast --only`, before the reporter and the pre-flight; `mibig_blast_sample` checks it before the genome is loaded); `run_mibig_blast.py` passes `declared_subdirectories(sample, smk.input)` through the adapter's `only` key (`only_options`), and its standalone form takes `--only`. Without `--only`, `funsuite mibig-blast <dir>` reads every tool directory present, as before. The summary records the scope as `search.only` (names relative to the sample; absent without `--only` and in every older summary, which stay reusable: the reuse key is the queries, not the directories, §2.2). `mibig_blast_sample` also searches only the predictions that carry a span, as consolidation does (T108): a record without one contributed its core genes to `queries_sha256` although it had no query protein, which would have kept the two summaries from matching.

Measured with the real tools (2026-09-30, the same Af293 `GCF_000002655.1` sample as above: 44 real antiSMASH regions, real FunBGCeX output and a leftover `icsbgc/` with 4 loci; `tools.bgc_mining: [antismash, funbgcex, mibig_blast, consolidate]`; the Snakemake `mibig_blast` then `bgc_consolidation` from a scratch `-d`, `--cores 2`, real DIAMOND 2.1 and the KnownClusterBlast 4.0 database, BiG-SCAPE skipped): the code before the change, in the rule, logged `Parsed 44 ... antiSMASH_8`, `Parsed 57 ... FunBGCeX`, `Parsed 4 ... icsbgc` and searched 105 BGCs (1362 proteins); consolidation (T146, `--only antismash,funbgcex,mibig_blast`) then logged `Not reusing the MIBiG search of …: its search differs in queries_sha256` and ran DIAMOND again for 101 BGCs (1358 proteins). With the change the rule's command is `funsuite mibig-blast results/<sample> --output-dir … --only antismash,funbgcex`, its log has no `icsbgc` line, it searches 101 BGCs (1358 proteins, `search.only: [antismash, funbgcex]`) and consolidation logs `Reused the MIBiG search of …: same 1358 query proteins, KnownClusterBlast database 4.0 and E-value 1e-05; DIAMOND not run again` (`reused_from` set). The same sample without `icsbgc/` gives the same 101 / 1358 and the same reuse; the consolidated TSV, GFF3 and `consolidated/<sample>_mibig_blast.tsv` of the three runs (stale before, stale after, clean after) have equal SHA-256 and the `bgcs` rankings of the consolidated summaries are equal. A rule summary from which `search.only` was removed is reused as well. By hand, on the stale sample, `funsuite mibig-blast` without `--only` still reads the `icsbgc` candidates (105 searched), `--only antismash,funbgcex` searches 101, and `--only antismash,fbgm` is a usage error naming `fbgm` that creates no log directory.

---

### 4.5 What each tool produced: `metadata.tool_runs` (T141)

`tools_detected` lists every tool whose output the consolidation found and parsed, which includes a tool that **ran and predicted nothing** (CASSIS for an anchor that gave no cluster, starfish, which calls no BGC in a single genome). A name alone cannot tell the two apart, so `ConsolidationEngine.extract_predictions(..., tool_runs=...)` also records, per parser that ran, `{"predictions": <number of raw predictions it returned>, "notes": [<sentence>, ...]}` in `ConsolidatedSampleReport.metadata["tool_runs"]` (data dictionary §1.D). The counts are taken from what the parsers returned; nothing is estimated.

- `predictions` is `0` for a tool that ran and called nothing. It counts raw predictions, before they are merged into consolidated BGCs.
- `notes` is what a parser says about input it did not turn into a prediction (`BaseParser.run_notes()`; a parser with nothing to say returns `[]`). The CASSIS parser notes each anchor whose `<anchor>_all_predictions.csv` holds only its header (`anchor <anchor>: no cluster prediction (...); the run's own log, <cluster>/cassis.log, says why (no motif, small contig, ...)`: the wrapper's own words, `cassis.pl`'s log holds the cause) and each cluster skipped because its promoters span contigs; the antiSMASH parser names each JSON report or region GenBank it could not read, with the error and what it cost (T149, §2.1: a BGC kept without genes, a region dropped, or the fallback to the region GenBanks); the icsbgc parser notes a scan that wrote an empty summary (no PF05141 anchor gene, so `cassis.pl` had no locus to delimit: the real default run on Af293 chromosome 6), a summary it could not read and a record that is not a prediction (T166, §2.1); the FunBGCeX parser notes each `allBGCs.csv` row it could not turn into a prediction (T166, §2.1); the consolidation notes how many candidate captains the starfish run gave.
- A tool that only annotates (CoreFinder) has no entry. With `funsuite consolidate --only` only the directories read are listed. A report written before T141 has no `tool_runs` and loads unchanged.
- The web app shows it on the zero-BGC notice (every page) and, since T431, in the Dashboard's statement of the BGC Mining tools (§4.6): `CASSIS: ran, 0 predictions` with its notes, instead of the bare name.

To see it on a sample: `jq '.metadata.tool_runs' results/<sample>/consolidated/fungi_bgc_consolidated.json`.

### 4.6 What the dataset says about every tool, and what the web does with it (T431, decision 52)

The user's rule of 2026-10-22: *when a tool is not able to run, this information must be shown in the web interface; do not show empty frontend components*. BGC Mining says it from the dataset, in `web/src/utils/toolStates.ts` (`miningStates`, the one reader; `miningStates.test.mjs` over eight real datasets), for nine tools: antiSMASH, FunBGCeX, f-BGM, CASSIS, ICSBGC, starfish, CoreFinder, the MIBiG search and BiG-SCAPE. Each is in one of seven states, with the sentence the producer recorded:

| State | Word | Read from |
| :--- | :--- | :--- |
| `ran` / `ran_empty` | Ran / Ran, called nothing | `metadata.tool_runs` (§4.5), `starfish_captains`, `metadata.bigscape` (completed), `metadata.mibig_blast` (completed: the search's own sentence), `metadata.corefinder` (completed) |
| `failed` | Failed | `metadata.corefinder` (`status: failed`, the upstream error). BGC Mining otherwise stops on a failure: no dataset is written. |
| `skipped` | Skipped | `metadata.bigscape` / `metadata.mibig_blast` (`status: skipped` and the reason: `... was skipped on request (--skip-bigscape)`, `(--skip-mibig-blast)`, `no candidate BGCs to ...`), `metadata.corefinder` (skipped), and, for a web job, `metadata.parameters.bgc_mining.<tool>.run` = false |
| `not_found` | No output | a web job's `parameters.bgc_mining.mining_tools` (or `.corefinder.run` / `.bigscape.run`) asks for the tool and the report holds nothing of it |
| `not_requested` | Not requested | the same parameters do not ask for it |
| `not_in_report` | Not in this report | the report holds nothing of the tool and has no job parameters (the command line and Snakemake write none): the report cannot say whether the run asked for it, so the web never says "not run" |

Since T431 the consolidation records what it knows itself: `metadata.mibig_blast` (data dictionary §1.E: `completed` with `summary`, the sentence `describe_mibig_search` prints, `outcome` and the counts, or `skipped` with the reason), `metadata.bigscape` for a run skipped by `--skip-bigscape` (§1.A), and `metadata.corefinder` typed (§1.F); a report written before has none of them and its tools are `not_in_report`. A BGC with no `mibig_top_hit` is a "Novel candidate" only when the search was made (or the report cannot say, which keeps the definition of novelty it always had); with the search skipped the Dashboard's tile computes no novelty rate and a cell says `Search skipped`.

The pages, by that state: the Dashboard says it once (`MiningStatesPanel`: a row for each tool that ran, failed, was skipped or was asked for and gave nothing, then one plain line for the tools not requested and one for the tools not in the report), the candidate-captain tile, chart, Explorer column and Track 2 are drawn only when starfish gave captains, the GCF ID column only when BiG-SCAPE ran, the QED and Top Bioactivity columns only when some cluster has a value (the Explorer's note names the tool and the reason for each column it does not draw), the GCF network with no family is its statement and nothing else, the MIBiG score slider needs a hit score, a BGC with no gene record has no gene table, mini-map or Track 1, the Tool Consensus tab lists the tools that ran and gave the cluster no prediction, the starfish tab with no captain is one statement, and the Synteny tab's no-hit card says what the search did (made, skipped, not recorded) instead of asserting a DIAMOND search. To read the record of a dataset: `jq '.metadata | {tool_runs, mibig_blast, bigscape, corefinder, parameters: .parameters.bgc_mining}' results/<sample>/consolidated/fungi_bgc_consolidated.json`.

## 5. MIBiG KnownClusterBlast Scoring

`src/funsuite_bgc_np/mibig_blast.py` runs the real DIAMOND and reimplements only antiSMASH's KnownClusterBlast **scoring**, line by line from antiSMASH 8.0.4 (`antismash/modules/clusterblast/core.py` and `data_structures.py`; the module docstring cites the line ranges). Every hit it writes carries `method: upstream:antismash-kcb-algorithm@8.0.4`: it names the upstream algorithm, not an antiSMASH run, whose hits read from antiSMASH's JSON carry `upstream:antiSMASH@<version>`. Both carry the same fields ([`docs/data_dictionary.md` §5](data_dictionary.md#5-sub-entity-mibighit)).

**Database.** The KnownClusterBlast directory (`proteins.dmnd`, `clusters.txt`) that `download-antismash-databases` installs. An explicit directory is used alone and never replaced by a default: `--mibig-dir`, else `FUNSUITE_MIBIG_DIR` (which the Snakemake `onstart` block sets from the `mibig_blast.database_dir` workflow key, so the pre-flight gate checks that directory; the `mibig_blast` rule also receives it as `--mibig-dir`, and `bgc_consolidation` as its `mibig_db_dir` param, `funsuite consolidate --mibig-dir`). A directory without the database fails the pre-flight, naming it. Without an explicit directory, `~/.funsuite/mibig` and then the antiSMASH database root that `funsuite setup` fills (`third_party/antismash/databases`, or `FUNSUITE_ANTISMASH_DIR`) are searched. Nothing is downloaded. That root lies outside every environment, so the `funsuite-mibig-blast` environment, which has no antiSMASH, finds it too. Each location may be the version directory itself or an antiSMASH `--databases` root, in which case the newest `knownclusterblast/<X.Y>` is used, as antiSMASH does. The version is recorded in every hit as `data_version`. DIAMOND comes from the `funsuite-mibig-blast` environment (`workflow/envs/mibig_blast.yaml`), named by `FUNSUITE_MIBIG_BLAST_ENV` wherever FunSuite runs; the root environment carries no DIAMOND.

**Search.** `diamond blastp --compress 0 --max-target-seqs 10000 --evalue 1e-05 --outfmt 6 --ignore-warnings`, with `--threads` from `--cpus`. A missing `diamond` is an error; there is no NCBI blastp fallback, since another aligner would find other hits.

**Scoring.** `clusters.txt` columns are `accession, description, cluster_label, type, tags, proteins`: `tags` lists the reference locus tags that DIAMOND subjects name, `proteins` the protein ids. Subject ids read `ACCESSION|cN|start-end|strand|locus_tag|annotation|name`, with an optional `linearised<start>-<end>` field that shifts the later fields by one (`no_locus_tag` takes the name instead). Then, per candidate BGC:

1. Of several DIAMOND rows for one query/subject pair, only the first is kept; it counts if its identity, rounded to an integer, is above 45 and its alignment covers more than 40 % of the query.
2. Per reference cluster, each query gene hitting a reference gene listed in `tags` is a hit; `blast_score` sums the rounded bit scores of the scored pairs, `core_gene_hits` counts the hits on the tool's own core genes, and
   $$\text{similarity} = \left\lfloor 100 \times \frac{N_{\text{reference genes hit}}}{N_{\text{tags}}} \right\rfloor$$
3. `synteny_score` walks the scored pairs in order: two consecutive pairs whose query and reference positions both step by the same distance (< 2) add 1, and 1 more if either is a core gene; each query and each reference gene is scored once. Query positions count only the query genes with a hit.
4. $$\text{score} = \text{hits} + \text{core\_bonus} + \text{core\_gene\_hits} + \text{synteny\_score}, \qquad \text{core\_bonus} = 3 \text{ if core\_gene\_hits} > 0$$
5. A reference is kept only with more than one hit on two different reference genes, unless it holds a single protein. References are ranked by `(score, blast_score)`, highest first; ties keep the order in which DIAMOND first reported them.

*Example* (the gliotoxin region of *A. fumigatus* Af293, `tests/fixtures/mibig/`): BGC0002162.3 is hit by 2 query genes, one of them core, adjacent in both clusters: `score` = 2 + 3 + 1 + 2 = 8 and `similarity` = ⌊100 × 2/2⌋ = 100. BGC0001609.4 has 7 hits but no core gene and no synteny: `score` = 7, so it ranks third, behind BGC0002272.2 (8).

**Verification.** On the same DIAMOND hits the scores equal antiSMASH's. `tests/test_mibig_blast.py` compares the gliotoxin region with antiSMASH 8.0.4's own recorded ranking (all 10 references, every score part and every scored pair) and runs antiSMASH's own functions on that region and on synthetic edge cases. Run end to end on all 44 antiSMASH regions of Af293 (GCF_000002655.1), with real DIAMOND 2.2.6 and KnownClusterBlast 4.0, it reproduced antiSMASH's ranking for every region. The one input that can differ from an antiSMASH run is the core-gene list of a non-antiSMASH tool, which is that tool's own call.

### 5.1 Reading a search that found nothing (T109)

`search.diagnostics` in `<sample>_mibig_blast.json` (the block is produced by `mibig_blast.mibig_search_diagnostics`; the scoring functions only count while they rank, they do not change the ranking):

| Field | Meaning |
| :--- | :--- |
| `outcome` | Where the search ended: `nothing_queried` (no protein was sent to DIAMOND), `diamond_returned_no_rows`, `all_rows_filtered` (rows, but none passes the identity/coverage thresholds), `all_references_dropped` (rows passed, but no reference passed the hit-count and subject rules), `ranked`, or `not_recorded` (the search was reused from a summary written before T109) |
| `thresholds` | The values in force: `evalue`, `max_target_seqs`, `min_perc_identity_exclusive` (45), `min_seq_coverage_exclusive` (40.0), `min_query_hits_multi_gene_reference` (2), `min_query_protein_length` (10) and `reference_hits_kept_per_bgc` (10), read from the constants the code uses |
| `bgcs` | `seen`; `skipped_parser_hit` (`count`, `ids`: a BGC whose tool already set a MIBiG `mibig_top_hit`, i.e. antiSMASH's own KnownClusterBlast hit, is not searched; a FunBGCeX BGC is never one, T134); `no_query_proteins` (`count`, `ids`); `region_gbk_unreadable` (`count`, `ids`: BGCs whose region GenBank could not be used, T114, below); `searched`; `ranked` (BGCs that received a ranking) |
| `query_proteins` | `queried` (proteins sent to DIAMOND) and `dropped_no_translation`, `dropped_too_short`, `dropped_duplicate_name` (counted over every source tried for a BGC) |
| `diamond` | `status` (`ran`, `nothing_queried`, `not_recorded`) and, when `ran`: `raw_rows`; `queries_with_raw_rows`; `duplicate_rows` (a repeated query/subject pair: only the first row counts, before filtering); `removed_by_identity`, `removed_by_coverage`, `removed_by_both`; `rows_kept`; `queries_with_rows_kept`; `references_with_rows`; the references dropped by rule (`references_dropped_no_scored_pairing`, `references_dropped_single_query_hit`, `references_dropped_subject_rule`); `references_ranked`. Rows add up: `raw_rows` = `duplicate_rows` + the three `removed_by_*` + `rows_kept`, and `references_with_rows` = the three `references_dropped_*` + `references_ranked` |
| `per_bgc` | One row per BGC: `bgc_key`, `tool`, `scaffold`, `start`, `end`, `status` (`searched`, `skipped_parser_hit`, `no_query_proteins`), `parser_hit_accession`, `protein_source` (`region_gbk`, `assembly`; `null` when neither gave a protein), `query_proteins`, the three `dropped_*` counts, `untranslatable_cds` (T114: one `{cds, source, reason}` per CDS counted in `dropped_no_translation`; `null` for a skipped BGC), `region_gbk_problem` (T114: `"<file>: <error>"` when the BGC names a region GenBank that could not be used, else `null`) and its own `diamond` counts (`null` for a BGC that was not searched) |

Query proteins are all the CDS of each raw, pre-merge BGC: from the region's own GenBank file (antiSMASH), else the CDS of the assembly that overlap the span; a BGC with neither has no query protein (`no_query_proteins`). The parsers' `gene_annotations` are no source (T366): antiSMASH and CoreFinder fill them with gene roles only (`is_core`, `is_tailoring`, `function`), never a protein, so the third source read before T366 never gave one: `protein_source` was never `gene_annotations` in a real run, and when the two real sources gave nothing it only listed those genes in `untranslatable_cds` (reason `no translation in the parser's gene annotation`), which a summary written before T366 can still hold. A CDS without `/translation` is translated to the first stop; proteins shorter than 10 aa are dropped. What could not be used is shown, not swallowed (T114). A CDS whose translation cannot be derived (no `/translation`, and its nucleotides fail: `TranslationError` for a codon that is no nucleotide triplet, `ValueError` for a location that references another sequence or an undefined sequence, `TypeError` for an unknown position, a stop codon first, or, since T176, a part of the CDS that is on neither strand: `SeqFeature.extract` would read it forward, so it is refused with `strand unknown`; a CDS whose parts lie on both strands is still read part by part) is listed in the BGC's `untranslatable_cds` with its source and reason and warned once per BGC (`<bgc>: N CDS without a derivable translation not searched: <cds> (<reason>); …`, the first three named). A region GenBank the BGC names that is missing, malformed, not UTF-8, or holds no CDS is not silently replaced: the warning names the file, the error and the source that took its place (`<bgc>: its region GenBank cannot be used (<file>: <error>); the query proteins come from the CDS of the assembly that overlap its span instead`), `region_gbk_problem` holds the same, and nothing read from the failed file before the error is kept next to the replacement's proteins (the old code mixed the two). The one-line run summary adds `, N whose region GenBank could not be read (proteins from another source)`. Unlike BiG-SCAPE staging, the fallback stays here: the query is a set of proteins of the same span, and it is recorded.

**Is "0 MIBiG hits" on Af293 expected? It was, under the rules of T109, and the number hid a gap that T134 closed.** Measured on 2026-09-30 on *A. fumigatus* Af293 (`GCF_000002655.1`), real DIAMOND 2.2.6, KnownClusterBlast 4.0, E-value 1e-5, tools run for real: antiSMASH 8.0.4 (`--annotation-profile minimal`, which does not run KnownClusterBlast, so its 44 regions carry no hit of their own), FunBGCeX 1.0.1 (57 BGCs) and icsbgc `--skip-cassis` (4 anchors).

| Sample | BGCs seen | Skipped (parser hit) | Searched | Proteins | DIAMOND rows | Removed: identity / coverage / both | Rows kept | References with a row | Dropped: single query hit | Ranked |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | ---: |
| FunBGCeX + icsbgc (the T62 sample) | 61 | 43 | 18 | 51 | 4 318 | 1 060 / 2 / 3 246 | 10 | 10 | 10 | **0** |
| antiSMASH + FunBGCeX + icsbgc | 105 | 43 | 62 | 952 | 59 969 | 31 189 / 96 / 27 983 | 701 | 412 | 290 | 122 (25 BGCs) |
| **After T134:** FunBGCeX + icsbgc | 61 | **0** | 61 | 461 | 55 164 | | 631 | 350 | | **119 (27 BGCs)** |
| **After T134:** antiSMASH + FunBGCeX + icsbgc | 105 | **0** | 105 | 1 362 | 110 815 | 59 587 / 171 / 49 735 | 1 322 | 752 | 511 | **241 (52 BGCs)** |

- **What was queried in the 0-hit sample.** 14 FunBGCeX BGCs (1 to 8 proteins each, 47 in all, read from the assembly) and 4 icsbgc anchors (one protein each). The other 43 FunBGCeX BGCs were not searched: FunBGCeX had already set a "Similar BGC" on them.
- **What DIAMOND returned.** 4 318 rows for 30 of the 51 proteins (two BGCs account for 4 128 of them: 2 290 rows for 8 proteins and 1 838 for 5, none of which passes the thresholds). DIAMOND itself answered; nothing was lost before the filters.
- **Which filter removed them.** Identity > 45 % removed almost everything (4 306 of 4 318 rows fail it, 3 246 of them coverage too); 10 rows from 2 proteins passed. Those 10 rows hit 10 different multi-protein references, each with one query protein, so all 10 were dropped by "a reference needs more than one query hit" (`references_dropped_single_query_hit`). With BGCs of 1 to 8 proteins, most of them without a close MIBiG homologue, two proteins of one BGC matching the same reference above 45 % identity and 40 % coverage is rare.
- **It is what antiSMASH's algorithm gives.** The same raw rows were scored with antiSMASH 8.0.4's own `parse_all_clusters` and `score_clusterblast_output` (run in the `funsuite-antismash` environment, the harness of `tests/test_mibig_blast.py`): 0 ranked BGCs for the FunBGCeX rows and for the icsbgc rows, and 25 of the 44 antiSMASH regions, with identical scores in every part. FunSuite's TSV and JSON `bgcs` are identical to those of the code before T109 on both samples. No defect in the search or its filters.
- **The gap (closed by T134, decision 25).** The 43 skipped FunBGCeX BGCs carried `FBGC#####` (41) or `FPROT#####` (2) accessions: FunBGCeX's "Similar BGC" is an entry of the FunBGCs database (its HTML report links every one to `staffweb1.cityu.edu.hk/ymatsuda/funbgcs/funbgcs/<id>.html`), not of MIBiG, yet the parser stored it as `mibig_top_hit` and the search treated it as "already has a MIBiG hit". Searched anyway (a scratch run that cleared those hits), 27 of the 43 received a MIBiG ranking, for example BGC11 (fumigaclavine C, BGC0000811.3, similarity 100), BGC16 (hexadehydroastechrome, BGC0000372.5, 100) and BGC48 (pyripyropene A, BGC0000129.3, 100).
- **After T134** (the same real FunBGCeX + icsbgc inputs, real DIAMOND, `funsuite mibig-blast`): the parser writes the entry into `funbgcs_similar_bgc` and leaves `mibig_top_hit` empty, so all 61 BGCs are searched (461 proteins, 55 164 DIAMOND rows, 631 kept), `bgcs.skipped_parser_hit.count` is 0 and **27 BGCs are ranked** (119 references), the 27 of the scratch run; with antiSMASH's 44 regions in the sample the 25 regions of before are still ranked and the total is 52 BGCs (241 references). After a consolidation of the FunBGCeX + icsbgc sample (57 BGCs), 27 BGCs hold a MIBiG `mibig_top_hit`, 30 hold none, and all 43 FunBGCs entries are in `funbgcs_similar_bgc` with the accession, metabolite, score and `method` FunBGCeX wrote (27 BGCs have both a MIBiG hit and a FunBGCs entry, 16 only the entry). The web app and Chemical Classification read them as such (dictionary §5.A): the dashboard's novelty count is `30 with no MIBiG hit` instead of 14, because a FunBGCs entry is no longer a MIBiG hit, and each entry is shown beside the MIBiG hit. A report written before T134 still loads: its FunBGCs-shaped `mibig_top_hit` is read as the FunBGCs entry it is (not rewritten); consolidating the sample again gives the new layout.

---

## 6. Output Files Specification

Every tool writes `results/<sample>/<tool>/`; BGC Mining writes no InterProScan run since decision 41 (BGC Annotate writes the
run of the BGC proteins in `results/<sample>/bgc_annotate/interproscan/`, and only the standalone `funsuite interproscan` writes
`results/<sample>/interproscan/`; §2.1.2, files and record in `docs/data_dictionary.md` §0d). All BGC Mining consolidated outputs are saved in
`results/<sample>/consolidated/`:

| File | Format | Purpose |
| --- | --- | --- |
| `fungi_bgc_consolidated.json` | JSON | Validated Pydantic database with full cluster and gene models |
| `fungi_bgc_consolidated.tsv` | TSV | Tabular summary: cluster IDs, classes, tiers, GCFs, MIBiG hit (`top_mibig_hit`), FunBGCeX's FunBGCs entry (`funbgcs_similar_bgc`, T134), then the nearest candidate captain's `nearest_captain`, `captain_distance_bp`, `captain_side`, `captain_strand_relation`, `captain_first_gene` (T195, §4.3; empty without a captain within the threshold); 22 columns, the original 17 first, none on a Starship element (T127); since T443 part b six more after the captain's (columns 23 to 28), `core_status`, `core_start`, `core_end`, `core_gene_count`, `core_runs`, `core_rule_version` (§4.2.2, dictionary §2.F), written only for a report that records a core; since T503 one more, `mibig_known_cluster` (`curated_match` when the hit in `top_mibig_hit` may name the BGC, `weak_similarity` when it is kept as evidence only; empty for a BGC with no hit), written only when some top hit records a status; the GFF3 `mibig_known_cluster` attribute and the GenBank `/mibig_known_cluster` qualifier say the same beside `mibig_hit` |
| `fungi_bgc_consolidated.gff3` | GFF3 | Standard GFF3 tracks with `gene_cluster` parents and enriched `CDS` children; a `CDS` is `+` or `-` as the report's gene `strand` says and `.` (not stranded) when the report does not record one (`strand` `0`, T176); a `gene_cluster` line with a nearest captain ends with the five captain attributes of §4.3 (T195) |
| `fungi_bgc_consolidated.gbk` | GenBank | Full genomic assembly augmented with `region` and `cand_cluster` features; a `region` with a nearest captain carries the `/nearest_captain`, `/captain_distance_bp`, `/captain_side`, `/captain_strand_relation` and `/captain_first_gene` qualifiers (T195, §4.3) |
| `<sample>_mibig_blast.tsv` / `.json` | TSV / JSON | The MIBiG search behind the consolidated hits (§2.2, T98): top hit per BGC (TSV) and every ranking with the `search` record (with its `diagnostics`, §5.1) and `reused_from` (JSON). Absent with `--skip-mibig-blast` |
| `clusters/<sample>_BGCxxx.gbk` | GenBank | Regional GenBank record per consensus BGC, the CoreFinder input: every CDS carries a genuine `/translation` (declared upstream or derived from the sequence with exon order and `/codon_start` honoured); CDS without one are dropped and listed in `COMMENT`. Written only when CoreFinder runs inside the consolidation (`--run-corefinder`). The DEFINITION names the BGC (`Consolidated BGC <id> on <scaffold>:<start>-<end> (<class>, <tier> tier)`), which is how Chemical Classification accepts a file as that BGC's region (T108). `clusters/` and `clusters_excluded/` are consolidation's own: an export removes the `*.gbk` files an earlier one left directly in them (ids are renumbered on every run), so they hold exactly the last export; nothing else in them or outside them is touched |
| `clusters_excluded/<sample>_BGCxxx.gbk` | GenBank | BGCs that cannot feed CoreFinder/BiG-SCAPE: scaffold sequence missing (all-`N` `/note="synthetic placeholder: …"` record, CDS `/pseudo`) or no translatable CDS. Inspection only |

**Failure behaviour.** A consolidation error (MIBiG search, BiG-SCAPE, a tool-output parser) fails the run; it never ends as a warning.

- `funsuite consolidate` and the `bgc_consolidation` rule raise it directly.
- `funsuite bgc-mining` (`discover_bgcs(consolidate=True)`) reports it, still consolidates any other genome of the call, then raises one `RuntimeError` naming every failed sample and its message.
- The web job ends `failed` with that message and never starts Chemical Structure. It carries into Chemical Structure, Chemical Classification and Bioactivity & Properties only `results/<sample>/consolidated/fungi_bgc_consolidated.json` written by its own BGC Mining: when that file is missing or unchanged after consolidation, the job fails instead of loading an older run's dataset for the same sample or another sample's. Older files stay on disk untouched.

---

## 7. Interactive FungiBGC-View Visualizer

Launch the web visualizer directly from the CLI:

```bash
# Launch visualizer for a specific sample
funsuite view results/GCA_014839625.1

# Or specify custom port
funsuite view results/GCA_014839625.1 --port 9000
```

### Dashboard Features:
1. **Header Banner & Taxonomy Badge**: Displays sample accession, organism, strain, and taxonomic hierarchy.
2. **Multi-Track Synteny Canvas**:
   - **Track 1**: Query BGC consensus genes colored by role with their locus tags written on the arrows that have room for one (a gene whose arrow body is under 8 px has none, selected or not: hover or Tab onto it for its popover, select it to open it in the gene panel, or zoom in, T207). The colour is the role the gene table shows (item 3; T371, decision 42): BGC Annotate's role (the 13 roles of its vocabulary, each its own fill, T281) where BGC Annotate has a summary of the gene from a run in which an annotator ran, and the BGC Mining tools' role otherwise (Core Biosynthetic, Additional / Tailoring, Transport / Efflux, Regulator / TF, Unknown, T353), each named with its source: the arrow's accessible name and its popover say "Regulation (BGC Annotate)" or "Unknown (BGC Mining tools)" ("Role from: ..."), and the legend lists the roles the cluster's genes are shown with, each with its source. Beside a BGC Annotate summary, "Colour by" in the legend switches to "BGC Mining tools only" (two pressed / unpressed buttons: "Role", the default, and "BGC Mining tools only", which draws what those tools record and lists their five roles); a cluster BGC Annotate gives no role says "Coloured by the role the BGC Mining tools record: BGC Annotate gives this cluster's genes no role (no summary, or no annotator ran)". The minimap and the export's legend follow the choice. A gene the cluster's summary does not list (a report written for another BGC Mining result) takes the BGC Mining tools' role, said so; the arrows of the Unknown and Unknown, conserved genes carry no locus tag, as the BGC Mining "Unknown" ones never did.
   - The **selected gene** (click, or Enter on a keyboard-focused arrow) is outlined in a neutral that holds 3:1 on the canvas of each theme, slate-900 on the white canvas and white on the dark one (T174; the outline was slate-900 in both themes, 1.12:1 on the dark canvas, where only a faint cyan glow told it), with the glow kept. The outline keeps its width in CSS pixels at every figure scale (T181): it is a 4 px stroke painted under the arrow's opaque fill, so what shows is a 2 px band outside the arrow and the arrow keeps all of its height (drawn in the figure's units it was 0.9 px wide at 390 px, where the figure is drawn at 0.36, and at a device pixel ratio of 1 the selected gene could not be told from its neighbours; centred on the edge, a 2.5 px outline left about 4 px of role colour in an arrow that is 8 px high there). A **keyboard-focused selected gene** shows both its outline and its focus ring: the ring (three strokes, T200: a keyline in the canvas colour, 9 px wide, under a 5 px neutral stroke under a 2.5 px cyan one) is the arrow pushed outwards, its keyline starting 1.25 px beyond the outline's outer edge, so it no longer sits on the arrow's own edge, where it covered the outline. The keyline is white on the light canvas and `#06090e` on the dark one, so it is invisible over the plain canvas and gives the ring an edge of 3:1 or more over a neighbouring gene of any colour (the neutral stroke alone read 2.15 to 2.54:1 on an amber, cyan or green gene in the dark theme). The ring of any keyboard-focused gene is drawn in a layer after every arrow, not inside the gene's own group, so the genes drawn after it cannot paint over the side they touch (T186; a neighbour that abutted the focused gene used to cover that side of the ring, and the selected gene's wider ring lost more); a gene focused with the mouse has no ring until a key is pressed on it, and the ring follows its arrow through a pan or a zoom. The figure's SVG/PNG export always carries the slate-900 outline on its white sheet, with its width in the file's own units (the export drops `vector-effect`, which kept the outline 2 px wide however large the file was shown). The focus ring is state-only: a click on the export button moves the focus off the gene, so the export has no ring (a figure exported while a gene still holds the keyboard focus carries it with its light-theme colours, the same file from either theme). The minimap's viewport window is drawn in cyan-700 (dark: cyan-500), 1.5 CSS px wide.
   - **Keyboard shortcuts of the track (T189, T206; WCAG 2.2 SC 2.1.1 and 2.1.4)**: `+` / `=` zoom in, `-` / `_` zoom out, `0` resets the view and Left / Right open the previous / next BGC, and they act only while the focus is inside the track's card: a gene arrow, one of the card's buttons, or the card itself, which takes the focus when you click or drag on the track. With nothing focused, after a page load, or with the focus anywhere else on the page, they do nothing: click the track or Tab into it first (the line under the track says so). They never act on a control outside the card (an inspector tab, Prev / Next BGC, a table row, a scroll region) and never on a field that uses the key (a text box, a select, a slider; for the arrows also a tab, a radio, a menu item, an option, a grid cell), whose own use of it is kept. A key with Ctrl, Meta or Alt is never read: Ctrl / Cmd + `=`, `-`, `0` are the browser's own page zoom and leave the track alone. Space and Enter are not track keys: a focused button, tab or gene arrow activates with either (before T189 the track's window handler took Space from every focused button of the page, so an inspector tab did not select and a zoom button reset the view instead of zooming), and Space scrolls the page as it does anywhere; the reset key is `0` and the Reset button (`Reset Zoom (0)`). One rule decides all of it, the pure `trackKeyAction` of `web/src/utils/trackKeys.ts` (tested against a table of places and with mutants in `web/src/tests/trackKeys.test.mjs`), and the canvas's one window key listener asks it and does nothing else with the key. SC 2.1.4 (a character key shortcut is active only while its component has the focus) is met by this: there is no body case and no switch. The card shows no focus outline of its own when a click focuses it (it is no control; a gene or a button inside keeps its ring); before T206 a click on the track moved the focus to the page's `<main>` landmark, outside the card, and the keys did nothing after a click.
   - **MIBiG Synteny tab** (T159, T164): the top MIBiG hit's gene pairs, one row per pair in KnownClusterBlast scoring order (`synteny_genes`, numbered): the query gene as an arrow in its own strand with its real coordinates, a connector with the DIAMOND percent identity, and the reference gene. Since T164 each pair also records where upstream puts its reference gene: `target_start` / `target_end` (1-based inclusive) and `target_strand` (`1` / `-1`), taken from antiSMASH's `pairings[].subject.start/end/strand` or from the `start-end|strand` of the DIAMOND subject id (`mibig_blast.parse_kcb_subject`; `mibig_blast.kcb_pair_record` writes both producers' pairs, converting upstream's `+` / `-` once). **The frame is the reference cluster's own, not the MIBiG record's**: the KnownClusterBlast database rebases every reference cluster so that its first gene starts at 1 (verified on BGC0002162.3: `NFIA_055490` is `complement(<7013..>8841)` in `BGC0002162.3.gbk` and `1-1829|-` in the database, `NFIA_055500` `10001..12477` and `2989-5465|+`, a constant offset of 7012), so the positions are consistent within one reference cluster, are never MIBiG GenBank coordinates and cannot be compared with the query gene's position on the scaffold. When the report records a complete position for **every** pair of the hit, the tab draws each matched reference gene at its recorded position, as an arrow in its recorded strand, on a lane with its own ruler (bases of the reference cluster, from the first drawn gene to the last; the lane is scaled by `utils/syntenyPairs.ts::referenceX`, a function of `target_start` / `target_end` and of the span of the drawn genes only), and its caption, figure label and export say that only the reference genes that matched a query gene are drawn (never the rest of the reference cluster, whose unmatched genes the report does not hold) and that the query and reference scales differ. A report written before T164 (no `target_*` field), and a hit in which only some pairs have a position, keep the T159 ladder (the reference locus tag in one fixed column, not to scale; the caption says which): the figure is never half placed. A pair whose `source_locus` is not the locus tag of a gene of the BGC is listed as "Query Gene Not in This BGC" (with its reference position when the report records it) and is never drawn against another gene; a hit with no recorded pairs (a report written before T41) says so. A query gene is filled with the role the gene table shows (item 3, T371), and its role and source are said in words: in the pair's name, in the figure's accessible name, and in a legend under the figure (`Query gene: Regulation (BGC Annotate)`), the same as the export's. A MIBiG search summary written before T164 records no `search.record_format`, so it is not reused (`Not reusing the MIBiG search of …: its search differs in record_format (written before T164: its gene pairs hold no reference gene positions)`) and the DIAMOND search runs again for the positions. FunBGCeX's own "Similar BGC" (an entry of the FunBGCs database, T134) is a separate card under it, linked to its FunBGCs page and labelled "not a MIBiG hit"; the dashboard's, the explorer's and the network's novelty count is "no MIBiG hit" (`web/src/utils/novelty.ts`), so a BGC with only a FunBGCs entry counts as a novel candidate and shows the entry beside that label. Since T503 the tab's header also says the hit's known-cluster status (a chip, the sentence of the status and the checks the rule found, from `utils/knownCluster.ts`) and names the compound only for a hit that may name the BGC (`curated_match`); a `weak_similarity` hit is drawn by its accession as evidence.
   - **CASSIS boundaries card** (T318, between the track card and the tab strip, only for a BGC that has `cassis_boundary_evidence`): collapsed until opened, it lists the CASSIS predictions of the BGC's borders of both implementations, antiSMASH's own (solid bar) and `cassis.pl` (dashed outline), grouped by anchor gene, the kept ones visible with a span strip on the BGC's span, the rest behind "N other predictions for <anchor>"; where the two implementations name different border genes it says so and ranks neither. The island of Track 1 (the first `cassis.pl` prediction, `cassis_boundaries`) and Track 3 are unchanged.
3. **Consolidated Gene Table** (the BGC page's "Gene & Domain Features" tab):
   - Columns: Locus Tag / Name, Role (Source), Level, Coordinates (Strand), Product: the gene's identity as the input file gives it, the role the pipeline's evidence gives it with its source under it, and BGC Annotate's evidence level (E1 to E5). **The role combines the pipeline's evidence (T371, decision 42, the user's note on C353: "transcription factor gliZ must stay as Regulator. TCDB + DeepTMHMM2 hits are transporters")**: where BGC Annotate has a summary of the gene (a run in which an annotator ran), the role is BGC Annotate's, which its reconciliation decides from every annotator's evidence and the BGC Mining tools' gene kinds and core calls (`docs/bgc_annotate.md` §6; T279), and the level is its level; otherwise the role is the BGC Mining tools' (below) and the level cell says "Not computed" ("Not in the summary" for a gene the cluster's summary does not list). One helper decides it for the gene table, the gene panel, the MIBiG Synteny tab and the track (`web/src/utils/geneColour.ts` `geneRole`), names its source in words (BGC Annotate, BGC Mining tools), and never weighs the evidence a second time in the browser. Measured on Af293 chromosomes 6 and 5 (every default annotator, cached runs of T342 and T371): reconciliation gives the gliotoxin regulator gliZ (`AFUA_6G09630`) `regulation` at E1 and every gene with a TCDB family and DeepTMHMM2 helices `transport`, where the BGC Mining tools record `other` for most of them; the genes whose role changes from the BGC Mining tools' to BGC Annotate's are listed in the card's Outcome (`docs/remediation/tasks/T371-*.md`). Until T371 the table had two role columns, "BGC Mining Role" first (gliZ "Unknown") and "BGC Annotate Role". **The BGC Mining tools' role is what they record, never the product (T353, decisions 34 and 38)**: Core Biosynthetic for a gene any BGC Mining tool names as a core gene (`is_core`), otherwise the gene kind the consolidation records in `function`, antiSMASH's own vocabulary (its region GenBank's `gene_kind`), which CoreFinder's labels share: `biosynthetic` Core Biosynthetic, `biosynthetic-additional` Additional / Tailoring, `transport` Transport / Efflux, `regulatory` Regulator / TF, `resistance` Resistance (a kind the merger does not carry today), and `other`, no kind, or a value outside that vocabulary Unknown (`web/src/utils/colorScales.ts` `getGeneRoleColor`, `BGC_MINING_ROLE_BY_GENE_KIND`). It is the role shown where BGC Annotate gives a gene none, and the track's "BGC Mining tools only" colouring. Until T353 the role also read the input file's `product` label for the letters `p450`, `methyl`, `oxygenase` (Tailoring), `mfs`, `abc` (Transport) and `transcription`, `zinc`, `tf` (Regulator), anywhere in it, so a gene's role depended on how its submitter named it: on the host's reports 19 of the 177 genes of NC_007199.1 changed role (12 Regulator and 6 Tailoring became Unknown, among them the gliotoxin regulator gliZ and the methyltransferase gliN, and the zinc metallopeptidase AFUA_6G09600, which antiSMASH calls tailoring, was a Regulator and is Tailoring), 16 of 167 on NC_007198.1 (11 Regulator and 3 Transport became Unknown, two zinc-binding alcohol dehydrogenases went from Regulator to Tailoring), 7 of 488 on *Rickiella edulis*, 2 of 675 on GCF_000585535.1 and 7 of 769 on GCF_000219625.1 (the two Af293 chromosomes measured in the running app, the same genes in the gene table, the track and the MIBiG Synteny tab; the other three computed with the two versions of the helper). A transcription factor that the BGC Mining tools do not call regulatory (antiSMASH's `gene_kind` `other`) is Unknown in their role; the role shown is BGC Annotate's wherever it has a summary of the gene (T371), which calls such a factor a regulator when the TF annotator finds its DNA-binding domain or a known regulator. CoreFinder's kinds reach `function` both ways it runs, by one rule (T358, decision 42, §2.3): read by the merger from the `corefinder_annotation` rule's output, and from its own run in `funsuite consolidate --run-corefinder`, which until T358 wrote `function` for its core genes only, so a gene it called tailoring, transport or regulatory was Unknown here. A sentence above the table says what the role is built from (both sources), that each role names its source, that the identity is never read for a role, and that no functional annotation is read from the input file (decision 34, T261: the KEGG, orthology, GO, Pfam, InterPro and "Features & Topology" columns that showed the input's notes are gone). Where the loaded dataset holds no BGC Annotate summary for the cluster, every role is the BGC Mining tools', the level cell says "Not computed" and a sentence above the table says why ("Roles from the BGC Mining tools: BGC Annotate's role and level are not computed." and the reason: BGC Annotate has not run on the sample or is still running beside Chemical Structure, its run made no summary, its report was written for another BGC Mining result, or it ran no annotator); a gene the summary does not list says "Not in the summary". Its search reads the locus tag, the gene name and the product. **A gene the input file gives no product says "No product recorded" (T310, decisions 34 and 38)**, in the same words in its Product cell (and the cell's tooltip), its row's accessible name, the gene panel, the track's popover and the arrow's accessible name (`web/src/utils/geneProduct.ts` `NO_PRODUCT_RECORDED`): until T310 these said "Uncharacterized protein", a UniProt naming convention no input recorded. A gene is still named by its gene name, else its locus tag. A label the input gives, such as NCBI's own `uncharacterized protein` on NC_007199.1, is the input's and is shown as given.
4. **BiG-SCAPE GCF Network Graph** (`#/gcf-network`):
   - The Gene Cluster Families of the consolidation's BiG-SCAPE run (`gcf_id`), one halo per family, in orbit or grid layout; singletons (`gcf_id: null`) are not drawn. **A single genome has none (T451):** the page then says why in the producer's words (`metadata.bigscape.gcf_reason`) and lists the BGCs that share a BiG-SCAPE family with a MIBiG entry (`components/network/ReferenceFamilyTable.tsx`: BGC, entry, BiG-SCAPE's distance, family, the tool prediction it was found through), or says that none does; the Explorer's "GCF ID" column becomes "MIBiG reference family" (`ReferenceFamilyCell`: the first two entries with their distance and family, then a count), with the note above the table saying why the GCF column is not drawn; the dashboard tile counts the BGCs with a reference family. A report written before T451 draws its `gcf_id` families as recorded.
   - Edges are the run's own distances (`metadata.bigscape.edges`, data dictionary §1.A-B): record pairs collapsed to one edge per pair of consolidated BGCs, keeping the smallest distance; a dashed edge joins BGCs of two different families. Nothing is drawn where BiG-SCAPE recorded no pair, and the page says so (T64).
   - The caption reads the run's `cutoff` with BiG-SCAPE's `distance < cutoff` rule, and shows no cutoff when the run recorded none.
   - A **selected node** (click or Enter) is larger, carries its BGC id, opens a details drawer and is ringed by a halo, with the active family's circle, glows and edges drawn in the same cyan: cyan-700 on the light canvas (5.12:1) and cyan-500 on the dark one (8.2:1) instead of the cyan-500 hex that read 2.32:1 on the light canvas (T174); an export from either theme carries the cyan-700 ring on its white sheet. These strokes keep a width in CSS pixels at every figure scale (T181): 2 px for the halo's ring, the glow and the family circle, 2.5 px for an active edge (in the figure's units the halo ring was 0.5 px wide at 390 px, where the network is drawn at 0.27), and the keyboard focus ring of a selected node, three strokes like the track's (T200), is drawn outside its halo by a distance in pixels, divided by the measured scale of the figure. The keyboard focus ring of any node is the last layer of the figure (T199), set by a keyboard focus only, after the nodes and the labels, so no later node's glow and no label hides it (before T199 it lay inside its own node and every node drawn after it painted over part of it: at 390 px with a node selected, a ray with no ring at all at 80 of 126 node-states of the verification samples). At 390 px the details drawer can lie over the selected node (in the demo's network it does: 282 x 474 px over a figure 300 x 245 px); the drawer is then what carries the selection: it is open exactly while a node is selected, it is named by the node (`Details of <BGC id>`, with the id first), and the node says so to assistive technology (`aria-expanded`, `aria-controls`). **A drawer that a key opened takes the focus (T215, WCAG 2.2 SC 2.4.11)**: Enter or Space on a node moves the keyboard focus into the drawer (the region itself, drawn with its own focus ring, not its Close button), so the focus is never left on a node the drawer covers (at 390 px every node of the verification samples: 108 of 108 node-states before, 0 of 180 after); Escape closes the drawer and puts the focus back on the node with its ring; a click opens it and leaves the focus on the node (a pointer gives the node no ring). The drawer is a non-modal region, not a dialog: Tab moves through its controls and on, Shift+Tab goes back to the figure, nothing is made inert. **A node that takes a keyboard focus the open drawer covers closes it (T225)**: Shift+Tab out of the drawer, an arrow after a click opened it (or Home / End, or an arrow at the edge of the graph) and Tab into the figure all put a keyboard focus on a node, and the drawer, a 282 x 473 px overlay on a phone, closed the node's ring from view. The check reads the page when the focus arrives: the disc of the node's ring (its centre, the ring's radius at the focused size and its keyline, outside the halo for the selected node) against the drawer's measured box; on an overlap the drawer closes as Escape does (the focus stays on the node, which shows its ring and its id label; the halo goes with the selection, Enter opens the drawer again). A node the drawer does not cover keeps it open: at 1280 px no drawer closes, at 768 and 1024 px only the covered nodes close it, at 390 and 320 px every node does (504 node-states of the verification samples, light and dark: the ring under the open drawer in 0 of 504 against 36 / 36 at 390 px on the base, 0 / 36 at 1280 px). A click on a node is not a keyboard focus and still opens the drawer, Tab out of a node the pointer focused still reaches Close, and Escape and Close are unchanged. Left, measured equal to the base: a key that does nothing on a node the pointer focused (a letter, Shift) turns its ring on under the drawer until the next key, and a window resized after the focus arrived.
   - **Texts are 12.33 CSS px at any width, and placed (T187).** The network is drawn in a 1100 x 900 `viewBox` inside a `width="100%"` SVG (scale 0.78 at 1280 px, 0.27 at 390), so a font written in drawing units shrinks with it (9.62 px at 1280 px, 3.34 at 390, measured before T187). The family labels (`GCF` ids) and the BGC id of the selected, hovered or focused node are drawn at `12.33 / scale` units (`web/src/utils/svgText.ts`, from the figure's measured scale), and each label is placed by `web/src/utils/labelPlacement.ts`: around its family's circle, outwards first, clear of every node and every other label and inside the visible canvas, so the placement depends on the width, the zoom, the filters and the layout and never on the pointer. A family with no room for its label at the current size has none: the canvas says how many family labels were left out, and the list under the graph, the node drawer, the node's accessible name and the label that appears when the family is pointed at give its name; zooming in makes room. The id of an active node stands outside its halo and focus ring (up to three lines away when its 19 characters need room) and is drawn over what lies under it only when nothing is free. **The export does not follow the window (T202).** The SVG / PNG export of the network is drawn at one reference scale, 1 CSS px per drawing unit, in the `viewBox` of the page's zoom (1100 x 900 at 100 %), from a second instance of the figure that the export mounts off screen for one synchronous task (`web/src/components/common/ReferenceFrame.tsx`, `web/src/utils/exportFrame.ts`): the labels are 12.33 units in the file, placed for that scale, whether the page was 1280 or 390 px wide (the page's own labels, 15.81 units at 1280 px and 45.51 at 390, are not what the file carries), and the file shown at 100 % shows 12.33 px text.
5. **Selected gene card** (the gene panel, under the table): the selected gene's locus tag, name, role with its source ("role from BGC Annotate" with its level, or "role from BGC Mining tools": item 3, T371), product, coordinates, strand and length. It shows no annotation of the input file (T261). Under them, BGC Annotate's template summary of the gene and a button that opens its evidence on the BGC page's "Step 2: BGC Annotate" tab (T281; that tab is described in `docs/bgc_annotate.md` §2.7), or "BGC Annotate: not computed." with the reason.

---

## 8. CLI Reference

Every CPU-bound command takes `--cpus N` (`--threads` for `funsuite starfish`), and its default is every available CPU (T100: `os.sched_getaffinity` and cgroup quotas honoured); the value reaches the tool's own parallelism option (antiSMASH `--cpus`, f-BGM `--n_thread_hmmer`/`--n_thread_augustus`, `cassis.pl --num-cpus`, InterProScan `--max-workers`, starfish `-T`/`--cpu`, DIAMOND `--threads`, BiG-SCAPE `--cores`) or the OpenMP/BLAS pools of the torch-based tools (f-BGM, CoreFinder). FunBGCeX runs one genome per process (`-w 1`, T74) and takes no count. The examples below cap the count explicitly; leave `--cpus` out to use the whole machine. See `config/README.md`, "Threads", for the per-tool table and the memory advice.

```bash
# Run an explicit set of mining tools on a genome folder (CoreFinder is optional, off by default).
# `--tools all` includes `starfish`, which needs the egluckthaler::starfish toolkit env (FUNSUITE_STARFISH_ENV, T79), and `cassis`,
# which needs anchor genes (--cassis-anchor) and MEME 4.11.2 (FUNSUITE_MEME_DIR); a missing piece, or another MEME, fails at
# pre-flight. InterProScan and SMIPS are no BGC Mining tools (decision 41): `--tools interproscan` / `smips` is refused, and
# `funsuite bgc-annotate` runs them on the proteins of the consolidated BGCs.
# `icsbgc` delimits its PF05141 anchors with cassis.pl too (same MEME location, --cassis-meme-bin-dir);
# --icsbgc-skip-cassis runs its anchor scan alone; --icsbgc-evalue is its PF05141 threshold (default 1e-4, as
# `funsuite icsbgc --evalue`; T104).
funsuite bgc-mining data/genomes/GCA_014839625.1 --tools antismash,fbgm,funbgcex,icsbgc

# icsbgc alone: PF05141 anchor scan, then the upstream cassis.pl around every anchor (funsuite-icsbgc env,
# FUNSUITE_MEME_DIR or --meme-bin-dir pointing at the funsuite-meme bin/); --skip-cassis for the scan alone.
funsuite icsbgc data/genomes/NC_007198.1 --output-dir results --cpus 8
# ... after antiSMASH (profile `full`) on the same sample: cassis.pl skips the anchors antiSMASH's CASSIS
# delimited (its core genes) and their loci take antiSMASH's borders (T260; `funsuite bgc-mining` with
# antismash in --tools, the Snakemake rule and a web job name the antiSMASH output themselves)
funsuite icsbgc data/genomes/NC_007198.1 --output-dir results --cpus 8 --antismash-dir results/NC_007198.1/antismash
# ... after a standalone CASSIS run on the same sample (T321, decision 42): an ICS anchor that run already gave to
# cassis.pl with the same cut-offs is read from its table instead of being run again (`funsuite bgc-mining --tools
# cassis,icsbgc`, the Snakemake rule and a web job name the standalone output themselves)
funsuite cassis data/genomes/GCF_000585535.1 --output-dir results --anchor A1O5_05364 --cpus 4
funsuite icsbgc data/genomes/GCF_000585535.1 --output-dir results --cpus 4 \
    --standalone-cassis-dir results/GCF_000585535.1/cassis
jq '.skipped_anchors, .standalone_cassis.reused_anchors' results/GCF_000585535.1/icsbgc/funsuite_icsbgc_run.json

# CASSIS alone: the upstream cassis.pl around one or more anchor genes (locus tags of the annotation), 2 CPUs.
# Runs from any funsuite env: the perl of funsuite-cassis through FUNSUITE_CASSIS_ENV and MEME 4.11.2 through
# FUNSUITE_MEME_DIR (or --meme-bin-dir), both stored by `funsuite setup`.
funsuite cassis data/genomes/NC_007199.1 --output-dir results --anchor AFUA_6G09660 --cpus 2

# Standalone (no pipeline step runs them since decision 41, T316: BGC Annotate runs InterProScan and SMIPS on the BGC
# proteins). InterProScan over a genome's proteome (T256, §2.1.2): every protein, every member the install holds, GO terms
# and pathways, JSON + TSV in results/<sample>/interproscan/ (Nextflow 26.04.3 and Java 17 of funsuite-smips through
# FUNSUITE_SMIPS_ENV; the container engine `funsuite setup` pulled the images with, which must answer).
# --cpus is both --cpus and --max-workers; --skip-deep-learning leaves out DeepTMHMM2 and SignalP 6 (TMbed is not run: T329).
funsuite interproscan data/genomes/NC_007199.1 --output-dir results --cpus 4
# SMIPS on that run (the rows of its five members; no InterProScan starts)
funsuite smips data/genomes/NC_007199.1 --output-dir results --interproscan-run
# SMIPS alone: InterProScan 6 on its five members, then the upstream smips.pl. The install that
# `funsuite setup --tools interproscan` made in third_party/interproscan-6.0.3.0/ is found without a flag; --interproscan (or
# FUNSUITE_INTERPROSCAN_DIR) names another install made by `funsuite setup`. --cpus is --max-workers.
funsuite smips data/genomes/NC_007199.1 --output-dir results --cpus 8
# ... or smips.pl on an InterProScan TSV computed elsewhere for the same proteins (no InterProScan needed)
funsuite smips data/genomes/NC_007199.1 --output-dir results --interproscan-tsv tests/fixtures/smips/NC_007199.1_interproscan.tsv
# A standalone SMIPS run's anchors -> standalone CASSIS: the wrapper lists the anchor genes smips2cassis.pl would forward
funsuite cassis data/genomes/NC_007199.1 --output-dir results --anchors-from-smips --cpus 8
# ... minus the antiSMASH core genes antiSMASH's own CASSIS already delimited (T260; recorded in
# results/NC_007199.1/cassis/NC_007199.1_cassis_runs.json, `skipped_anchors`)
funsuite cassis data/genomes/NC_007199.1 --output-dir results --anchors-from-smips --cpus 8 \
    --antismash-dir results/NC_007199.1/antismash
# ... or in BGC Mining, from the root env (the two perl stacks cannot share an env): antiSMASH runs first, then cassis on
# the anchors you give that are not antiSMASH core genes
funsuite bgc-mining data/genomes/NC_007199.1 --tools antismash,cassis --cassis-anchor AFUA_6G07240 --cpus 8
# ... with icsbgc too: cassis runs first, and icsbgc reads its run for an ICS anchor both list (T321)
funsuite bgc-mining data/genomes/GCF_000585535.1 --tools cassis,icsbgc --cassis-anchor A1O5_05364 --cpus 4 \
    --skip-mibig-blast --skip-bigscape

# starfish alone: candidate Starship captains, their family hmmsearch and sketch neighbourhoods in one
# genome; no element boundaries. The egluckthaler::starfish 1.1.0 package lives in the helper env
# workflow/envs/starfish_toolkit.yaml (on macOS, where the package has no build, starfish_toolkit_macos.yaml
# replays its recipe on the same commit); FUNSUITE_STARFISH_ENV names it (prefix or bin/), and the wrapper
# puts its bin/ first on PATH for every chain command (T79).
funsuite setup --tools starfish     # creates the toolkit env and stores FUNSUITE_STARFISH_ENV
funsuite starfish data/genomes/GCF_000002655.1 --output-dir results --threads 8 --sketch-merge-bp 10000
jq '.toolkit, .scope, .element_finder, .candidate_captains' results/GCF_000002655.1/starfish/funsuite_starfish_run.json
# ... or inside `bgc-mining` (threads from --cpus)
funsuite bgc-mining data/genomes/GCF_000002655.1 --tools antismash,starfish --cpus 8 --starfish-sketch-merge-bp 10000
# ... or the Snakemake rule `starfish_mining` (the variable survives its adapter's PATH rebuild)
snakemake results/GCF_000002655.1/starfish --use-conda --cores 8 --configfile config/config.yaml

# Enable optional CoreFinder post-consolidation analysis
funsuite bgc-mining data/genomes/GCA_014839625.1 --tools antismash,funbgcex,icsbgc --run-corefinder
# or:
funsuite bgc-mining data/genomes/GCA_014839625.1 --tools antismash,funbgcex,corefinder

# Run specific mining tools
funsuite bgc-mining data/genomes/GCA_014839625.1 --tools antismash,fbgm,funbgcex

# Run antiSMASH on its own. This single-tool command runs the tool only: it does not
# consolidate, and therefore does not run MIBiG BLAST or BiG-SCAPE either. Use
# `funsuite bgc-mining` or `funsuite consolidate` for the consensus merge. The default profile,
# `full` (T258, T379), runs 10 of the 13 analysis toggles of antiSMASH 8.0.4 (not the bacterial-only
# --cb-subclusters, --rre and --tfbs) with --hmmdetection-strictness
# relaxed and CASSIS on the MEME Suite 4.11.2 of FUNSUITE_MEME_DIR (the run log shows the command).
funsuite antismash data/genomes/GCA_014839625.1 --output-dir results --cpus 8
# ... or one of the older profiles, which run no CASSIS and need no MEME
funsuite antismash data/genomes/GCA_014839625.1 \
  --output-dir results --cpus 8 --annotation-profile comprehensive

# MIBiG DIAMOND search (antiSMASH KnownClusterBlast scoring) on its own: writes only
# NC_007199.1_mibig_blast.tsv/.json into --output-dir (default <sample>/mibig_blast), no consolidated/
# set; --mibig-dir names the KnownClusterBlast database (used alone), default the antiSMASH databases
# `funsuite setup` downloaded. A MIBiG error exits non-zero.
funsuite mibig-blast results/NC_007199.1 --output-dir results/NC_007199.1/mibig_blast --cpus 4

# Search only the predictions of these tool directories of the sample (what the mibig_blast rule does with the
# directories it declares, T148): a leftover results/NC_007199.1/icsbgc/ of an earlier run is not searched. Without
# --only every tool directory present is read. A directory that does not exist is an error; the names are
# recorded in search.only of the summary
funsuite mibig-blast results/NC_007199.1 --only antismash,funbgcex --cpus 4

# Consolidation then reuses that summary when it records the same search (same database, E-value
# and predictions), writes its own under consolidated/ and never touches mibig_blast/ (T98)
funsuite consolidate results/NC_007199.1 --mibig-dir third_party/antismash/databases --skip-bigscape

# Re-run consolidation on existing mining tool outputs (CoreFinder off by default)
funsuite consolidate results/GCA_014839625.1 \
  --assembly data/genomes/GCA_014839625.1/GCA_014839625.1_genomic.gbff

# Re-run consolidation with optional CoreFinder
funsuite consolidate results/GCA_014839625.1 \
  --assembly data/genomes/GCA_014839625.1/GCA_014839625.1_genomic.gbff \
  --run-corefinder

# Fast re-consolidation (skipping re-BLAST, re-clustering, and CoreFinder)
funsuite consolidate results/GCA_014839625.1 \
  --assembly data/genomes/GCA_014839625.1/GCA_014839625.1_genomic.gbff \
  --skip-bigscape --skip-corefinder --skip-mibig-blast

# Read only these tool directories of the sample (what the bgc_consolidation rule does with the directories
# it declares, T146): a leftover results/GCA_014839625.1/icsbgc/ of an earlier run is not read. Without
# --only every tool directory present is read. A directory that does not exist is an error; the names are
# recorded in metadata.only of the report
funsuite consolidate results/GCA_014839625.1 --only antismash,funbgcex \
  --assembly data/genomes/GCA_014839625.1/GCA_014839625.1_genomic.gbff

# Consolidation with 8 cores for its BiG-SCAPE run and DIAMOND search (default 4; `funsuite bgc-mining
# --cpus` and the web job's CPUs reach them too) and a 12 h limit for everything it runs (T88)
funsuite consolidate results/GCA_014839625.1 \
  --assembly data/genomes/GCA_014839625.1/GCA_014839625.1_genomic.gbff --cpus 8 --timeout-min 720

# Time limits (T88): every command that runs an external program takes --timeout-min (minutes; defaults
# in src/funsuite_bgc_np/defaults.py, the `timeouts:` section of config/config.yaml for Snakemake).
# Past it the program and every process it started are killed and the command fails naming the limit.
funsuite antismash data/genomes/GCA_014839625.1 --output-dir results --cpus 8 --timeout-min 4320

# `funsuite bgc-mining` takes it too (T117) and applies it to each tool run: every BGC Mining tool it runs and each of
# the consolidation's DIAMOND, BiG-SCAPE and CoreFinder runs may take 12 h, it is not 12 h for the whole command;
# without it each tool keeps its own default
funsuite bgc-mining data/genomes/GCA_014839625.1 --tools antismash,funbgcex --output-dir results --timeout-min 720

# Launch interactive web platform & discovery studio
funsuite server
# or specify results directory and port:
funsuite server results/GCA_014839625.1 --port 8000
```

The web launcher sets no threshold (decision 21, T126): a web job runs every tool on its documented default (`defaults.TOOL_DEFAULTS` and the constants each tool reads, as `funsuite bgc-mining` does when no flag is given) and records the values it ran with. They are logged once the pre-flight has passed (the `[parameters]` lines) and written into the dataset BGC Mining produces as `metadata.parameters` of `results/<sample>/consolidated/fungi_bgc_consolidated.json` (`docs/data_dictionary.md` §1.C), before Chemical Structure starts. For another value, run `funsuite bgc-mining ... --bigscape-cutoff 0.5 --mibig-evalue 1e-10` (or Snakemake) and open the results with `funsuite view results`.

In the web launcher, CASSIS (T70) is selectable when the server's own pre-flight passes (`GET /api/tools/availability`:
`check_tool_health("cassis")`) and starts only with the anchor gene IDs you type; the job's BGC Mining pre-flight matches the
CLI, and CASSIS without anchors fails before any tool runs. SMIPS and InterProScan have no card since decision 41 (T316): every
job's BGC Annotate runs them on the proteins of the consolidated BGCs, and the launcher's BGC Annotate note says whether this
server can (`GET /api/tools/availability`'s `bgc_annotate`: `check_tool_health("interproscan")` and `check_tool_health("smips")`),
blocking the start when it cannot; `POST /api/upload/interproscan-tsv` (SMIPS on an uploaded TSV) went with SMIPS's card. icsBGC (selected by
default) has an explicit **Anchor scan only (no cassis.pl)** toggle (T71), off by default and sent as
the JSON boolean `icsbgc_skip_cassis`: with it the job verifies only the PF05141 assets
(`prepare_icsbgc(skip_cassis=True)`, as `funsuite bgc-mining --icsbgc-skip-cassis`) and every locus keeps
`boundary_method = not_computed`; without it `check_tool_health("icsbgc")`, which requires the CASSIS
stack and the antiSMASH databases' pressed Pfam-A.hmm (the flanking genes' search, T309), gates the job, and the launcher blocks the start when `GET /api/tools/availability` reports that
mode not ready (`icsbgc.delimit_ready` / `icsbgc.anchor_scan_ready`). The Home page asks for
`GET /api/tools/availability` when it opens (T140), not after a genome is staged, so every card
already shows its readiness at the first paint of the configuration view; a request that failed is
asked again when a genome is staged, and the error text of a failure is unchanged. The checks are the
job pre-flight's own (seven health checks, one with a Docker/Nextflow probe) and took 1.2 to 3.7 s on
a fully installed Apple-silicon host, so `server/pipeline_runner.cached_launcher_tool_availability`
reuses one run for 30 s (concurrent requests share it, a failed run is never kept); the JSON the
endpoint returns is unchanged. A tool installed or repaired meanwhile shows on the first ask after
those 30 s, and `funsuite setup` still needs the server restarted, as its stored variables only reach
a fresh process. The icsBGC progress card counts
the loci of `<sample>_ics_summary.json` per `boundary_method`, and the Tool Consensus Matrix labels each
evidence `Delimited` (with its `boundary_method`) or `Not computed` (the anchor gene alone). The BGC
Visualizer's Track 3 draws an anchor-only span as what it is (T125): a dashed marker on the anchor gene
with a diamond and the words "anchor gene only", whose text alternative reads "anchor gene only: no
cluster boundary computed", while a span the tool or `cassis.pl` computed stays a filled bar. The words
sit at the marker's right or, when another mark of the row is in the way, at its left (T158,
`web/src/utils/trackLabels.ts`): a label never covers another mark of the row, another label or the tool's
name, and a marker with no room on either side (two markers a few pixels apart) is drawn without them, its
text alternative and the legend line still saying what it is. The tool names own the left of Track 3 (T169,
`web/src/utils/trackLayout.ts`): the marks of a row are cut at the data area's edge, right of the longest
tool name of the BGC's rows (`toolDataStart`: name x + 8 px a character + an 8 px gap), and at the canvas's
right edge, so a name is never drawn under a bar; the default view's left buffer is at least that wide
(`leftBufferBp`, the one coordinate mapping of every track, only the window grows by up to ~20 px of the
980) so the bars of a cluster that begins at its start are not cut in it; the class text of a bar is
centred on the part of the bar in the data area and left out, never shortened, when it does not fit there
with 2 px on each side (`placeBarText`: the bar's text alternative still carries the class); and the
CASSIS island's dashed box on Track 1 starts below the Track 1 title with its caption under the box, centred
on the part of the island in the canvas (`islandGeometry`, `placeIslandCaption`). The ruler and Tracks 1 and 2
stay inside the canvas whatever the zoom or the pan (T178, `web/src/utils/trackLayout.ts` and
`coordinateMath.ts`): the tick step starts at the 1, 2 or 5 times a power of ten near an eighth of the view
and goes up to the next one for as long as two neighbouring labels would come closer than 8 px
(`layoutRuler`, 8 px a character); a label carries the decimals it needs to name its tick and never repeats
within a ruler (`tickLabels`: a tick at 2,325,000 is `2.325 Mb`, not `2.33 Mb`; `formatBp` prints what it
always printed for every other caller); a label that would come within 4 px of the canvas's edge is moved
inwards, and left out, its tick kept, when that would put it within the gap of its neighbour, so none is cut.
The gene arrows, the captain markers and the island's box are cut at the canvas's edge by a clip path in the
canvas's own `<defs>` (the export copies it), the locus tag of an arrow is laid out in the part of its body
that is in view (`placeLocusTag`: an arrow wholly in view keeps its tag, one wholly out of view has none; T207: a body, or the part of it in view, narrower than `TAG_MIN_ROOM`, 8 px, has none either, whether the gene is selected, hovered or keyboard-focused or not, where T178 kept the tag of such a gene squeezed to 8 px over its neighbours; the body is read by `tagBodyOf` from the width the outline really spans, and the gene is still named by its outline and ring, its popover, its accessible name, the gene panel that a selection opens and the gene table) and
the labels under the captain markers are placed as a row (`placeCaptainLabels`, T184: centred under the marker, as before, and moved inwards rather than leave the canvas; held to the start or the end of the marker, or left out with the marker's tooltip and accessible name carrying the words, when the centred one would cover a neighbour's). A gene that takes the keyboard focus outside the view (Tab into the track, Left / Right / Home / End) pans the track to it, keeping the zoom (`revealGene`, T184: 24 canvas px inside the nearer edge; none when it is already inside, centred when it is longer than the view; the mouse never pans). The `+` / `=` / `-` / `_` zoom keys keep a gene that holds the keyboard focus in the view too (`zoomKeepingGene`, T185: the zoom about the midpoint the keys always made, then the least pan that puts the gene inside with the same margin; with no gene focused the view is the zoom's alone). The Track's canvas is as wide as its card, up to 980 units (T197, `web/src/utils/useElementWidth.ts` and `canvasWidthFor`): it was always 980 units drawn in a `width="100%"` SVG, so below 980 px every text shrank with the page (3.95-4.27 px at 390 px, 8.43-9.12 at 768), and now one unit is one CSS px at every width and every text is 13.33 px (12.33 for a locus tag), sized through `svgTextMetrics` like the GCF network's. What does not fit a narrow canvas is wrapped or left out, never shrunk or drawn over a mark: the three titles and Track 2's message wrap (`wrapLines`, one `<text>` a line, the rows under them move down by one `TRACK_LINE` for each extra line: `trackRows`), the CASSIS island's caption has a short wording, the counts of the captains out of view (`◀ 30`, `12 ▶`) are placed clear of the markers and labels or left out (`placeEdgeCounters`), and the labels of the helpers above are left out when they have no room, their words carried by the tooltip, the accessible name and the Mobilome tab. The default view follows the width of the canvas until the person zooms or pans. The The export draws the Track at 980 units, the width it was always drawn at, from every window (T202: a second instance of the canvas, off screen, at scale 1 and at `TRACK_REFERENCE_WIDTH`; the page's default view is the reference canvas's default view, a zoomed or panned view keeps its bp range, and the export's legend names the captain marker when the view it draws shows one).
explorer grid and the dashboard table add `Anchor gene only` under the coordinates of a BGC whose every
tool is anchor-only, and the consensus badge says how many of its counted tools are. The icsBGC score
(`anchor_score`) is `pyhmmer`'s `Hit.score`, the PF05141 anchor's HMM bit score: the matrix shows it as
`318.6 bits` under that caption, never as a confidence.
`POST /api/pipeline/start` refuses `interproscan` and `smips` among the BGC Mining `tools` (`400`, naming decision 41) and a
`cassis_anchor_source` other than `ids`, and any field that names a tool location or a server path
(`smips_interproscan`, `interproscan_tsv`, `cassis_anchors_file`, `cassis_meme_bin_dir`,
`icsbgc_meme_bin_dir`, ...): InterProScan, MEME and the perl environments come only from the server's
installation. Its `input_folder` must be a genome that `POST /api/upload` staged
and its `sample_name` a plain name (T61; the README's web-platform **Security** notes list every guard).

---

## 9. Mandatory Setup & Runtime Verification

In strict accordance with project rules:
- **All downloads and configurations occur during `funsuite setup`**.
- At runtime, FunSuite performs strictly **pre-flight verification** without initiating background downloads.
- If any required model weights, database files, or binary executables are missing, FunSuite fails upfront with actionable diagnostics instructing the user to run `funsuite setup`.

**The antiSMASH databases are downloaded once (T137).** `funsuite setup` fills `third_party/antismash/databases` (or `FUNSUITE_ANTISMASH_DIR`) with `download-antismash-databases`, which always fetches `antismash.js` first (an unconditional request: without a network it stops there) and then sha256-checks every database file (about 15 s on the complete 9 GB tree). A rerun therefore asks antiSMASH itself before calling it (`mining.setup_antismash` / `antismash_databases_complete`): `antismash --check-prereqs --databases <dir>` (`antismash/main.py`, antiSMASH 8.0.4: exit status 0 and "All prerequisites satisfied" when every module's binaries and database files are in place; status 1 with "Some module prerequisites not satisfied", or a traceback, when one is missing) and upstream's own lookup of `antismash.js` (`find_local_antismash_js_path`, run in antiSMASH's interpreter, because `--check-prereqs` does not look at it). When both pass the downloader is skipped (`antiSMASH databases complete in <dir> (...); nothing to download`), so a second setup on a complete host needs no network for antiSMASH and does not block `mibig_blast` and `bigscape`, which require the `antismash` step. Anything else (an absent or empty directory, an incomplete one, a check that fails, crashes or cannot start) runs the downloader as before, after printing why. `funsuite setup --tools antismash` names the tool and always runs it, which is the way to re-verify the files: `--check-prereqs` compares nothing with a checksum, and it does not notice a CompaRiPPson database that is missing altogether (antiSMASH's own enumeration, which a run shares). `--check-prereqs` is not read-only (upstream: "preparing data files where possible": a missing or outdated DIAMOND or BLAST index or pressed HMM is rebuilt), so it runs at installation only and never in the pre-flight below.

The gate is `check_tool_health` (`src/funsuite_bgc_np/setup_tools.py`), shared by `funsuite setup --check-only`, every CLI command, the web runner (before each step) and the Snakemake `onstart` pre-flight. A tool reports `ready` only with its real binaries, packages and weights present:

| Tool / step name | Ready only when |
|---|---|
| `starfish` | `starfish`, `metaeuk`, `hmmsearch` and `bedtools` (what `starfish annotate` checks for, `main/annotate:85`; all from the `egluckthaler::starfish` 1.1.0 package on linux-64, or from its recipe replayed on macOS) in the helper env named by `FUNSUITE_STARFISH_ENV` (`workflow/envs/starfish_toolkit.yaml`, `starfish_toolkit_macos.yaml` on macOS; all four must be there, `PATH` is not searched and a missing one names the variable), else on `PATH` + `YRsuperfams.p1-512.hmm` and `YRsuperfamRefs.faa` + `biopython`. `cnef` (only `flank`) and `blastn` (only `insert`/`extend`) are not checked: those commands are out of the single-genome scope |
| `cassis` | `perl` loading every module `cassis.pl` / `cassis_meme.pl` import (`workflow/envs/cassis.yaml` + `cassis.post-deploy.sh`; the perl of the env `FUNSUITE_CASSIS_ENV` names when set, strictly, else the one on `PATH`) + the clone with both scripts (`third_party/cassis/`, or the directory `FUNSUITE_CASSIS_CLONE_DIR` names, strictly; a set `FUNSUITE_CASSIS_DIR`, removed in T131, is refused) + `meme` and `fimo` (MEME Suite 4.11.2, `workflow/envs/meme.yaml`, on `PATH` or in `FUNSUITE_MEME_DIR`; since T257 `meme -version` must print exactly 4.11.2, antiSMASH 8.0.4's rule, and `fimo --version` a version from 4.11.2 up to, not including, 5, whose `fimo.txt` `cassis.pl` reads; any other is refused with the remedy, and `funsuite setup --check-only` prints the versions it verified) + `biopython` |
| `smips` | `perl` < 5.24 loading every module `smips.pl` imports and compiling it (`perl -c`; `workflow/envs/smips.yaml` + `smips.post-deploy.sh`; with `nextflow`, from the env `FUNSUITE_SMIPS_ENV` names when set, strictly, else from `PATH`) + the clone `third_party/smips/smips.pl` (or in the directory `FUNSUITE_SMIPS_CLONE_DIR` names, strictly) + `biopython` + InterProScan 6 (T80, T255): the install (`--interproscan` / `smips.interproscan`, then `FUNSUITE_INTERPROSCAN_DIR`, then `third_party/interproscan-6.0.3.0/`) at pipeline release **6.0.3.0**, every data directory the pipeline would otherwise download for the requested member databases (`data/interpro/110.0/databases.json`, then `<db>/<version>/` of PROSITE-patterns, SUPERFAMILY, Pfam, SMART, NCBIFAM), every member-tool image present at its pinned digest in the container engine `funsuite setup` used, and `nextflow` >= 25.10.4 whose launcher accepts the Java on the host (Nextflow 26.04.3 + openjdk 17 in `workflow/envs/smips.yaml`). A member database outside the installed set is refused. Without a usable container engine `funsuite setup` downloads nothing and reports it (T144): every engine of Docker, Podman, Apptainer and SingularityCE with its own reason (`'docker' not found on PATH` for one that is not installed, `'docker info' failed: <daemon error>` for one that does not answer), whether the pipeline and data of an existing install are intact, and the remedy of the platform (macOS `open -a Docker`, Linux `sudo systemctl start docker`, `podman machine start` for Podman on macOS); the pre-flight of an install whose recorded engine is down gives the same remedy. The pipeline and data are checked without the engine, the images only with it. `funsuite smips --interproscan-tsv <file>` (or `smips.interproscan_tsv`) needs no InterProScan, Nextflow or container engine: its pre-flight verifies perl, the clone and the TSV instead. In `funsuite bgc-mining`, Snakemake and a web job SMIPS reads the genome-wide run of the `interproscan` tool (`--interproscan-run`, T256), so its pre-flight is perl and the clone alone; the run is checked when SMIPS starts (finished, made on this genome's proteome, with SMIPS's members) |
| `interproscan` | the InterProScan 6.0.3.0 install (T255; section "InterProScan 6.0.3.0: the member set installed at setup"): `FUNSUITE_INTERPROSCAN_DIR`, else `third_party/interproscan-6.0.3.0/`, at pipeline release 6.0.3.0, with a `funsuite_install.json` that records exactly the pinned set (applications, archives, image digests), every `FIND_DATABASES` directory of the 19 free members FunSuite runs (TMbed is not one since T329), every member image at its pinned digest in the recorded engine, a `licensed.conf` that matches the licensed copies installed (SignalP 6 through `signalp6`), and Nextflow >= 25.10.4. A licensed member without the user's copy is a note ("not installed (licensed, optional until T306)"), never a failure (decision 39) |
| `icsbgc` | setup assets (`PF05141.hmm`, `pfam_biosynthetic.txt` downloaded at a pinned commit and sha256-checked, T65) + packages (`pyhmmer`, `biopython`, `pandas`, `numpy`) + the CASSIS stack of the `cassis` row (`workflow/envs/icsbgc.yaml` + `icsbgc.post-deploy.sh`; `meme`/`fimo` via `FUNSUITE_MEME_DIR` / `--meme-bin-dir`), because `cassis.pl` delimits every anchor (T36), + the pressed `Pfam-A.hmm` of the antiSMASH databases (`<database root>/pfam/<release>/`, newest release with its four press files), whose search flags the flanking genes (T309; the `icsbgc` setup step therefore requires `antismash`); `hmmpress` is reported, not required. `funsuite icsbgc --skip-cassis` (`icsbgc.skip_cassis: true`, honoured by the `onstart` gate) needs only the assets and packages (a locus is then its anchor alone, with no flanking gene to search) and leaves `boundary_method = not_computed` |
| `funbgcex` | `diamond`, `hmmscan`, `hmmfetch`, `hmmpress` in the `bin/` of the env `FUNSUITE_FUNBGCEX_ENV` names (`funsuite-funbgcex`, `workflow/envs/funbgcex.yaml`; strictly, else on `PATH`) + probed in that env's interpreter: `funbgcex` exactly 1.0.1 with every requirement it declares met, `biopython`, `pandas`, `natsort`, `tensorflow`, the funsuite package (its launcher) and the wheel's `funbgcex/data` files (T86) |
| `corefinder` | probed in the interpreter of the env `FUNSUITE_COREFINDER_ENV` names (`funsuite-corefinder`, `workflow/envs/corefinder.yaml`; else the running one): `torch`, `transformers` < 5, `huggingface_hub`, `tqdm`, `biopython`, `pandas`, `setuptools<81` and the funsuite package (its driver) (T86) + the clone `third_party/corefinder/source/main.py`, the classifier checkpoint and the ESM-2 snapshot |
| `mibig_blast` | `diamond` binary + `proteins.dmnd` / `clusters.txt` (`blastp` is reported, not sufficient) |
| `bigscape` | `big-scape` 2.x and SQLAlchemy `>=2.0.2,<2.1` (T118) importable by the interpreter of `FUNSUITE_BIGSCAPE_ENV` (`funsuite-bigscape`, else the running env) + a pressed `Pfam-A.hmm` (T99) |
| `stachelhaus_nn` | the Stachelhaus-NN A-domain reference table `funsuite setup` downloads, `third_party/stachelhaus_nn/adomain_context_training_data.tsv` (or `FUNSUITE_STACHELHAUS_NN_DIR`), with the pinned sha256 (MASPR's table at `bf975f7`, 2293 rows) and 21 fields per row; no packages or weights |
| `maspr` | upstream clone `third_party/maspr/` (or `FUNSUITE_MASPR_DIR`) at the pinned commit, `maspr_model.pt`, the platform `aden_predict` binary, ESM-2 650M in the torch hub cache, and the `funsuite-maspr` helper env (`FUNSUITE_MASPR_ENV`) whose packages are probed there (T37) |
| `raichu` | `raichu`, `pikachu-chem`, `timeout-decorator` packages |
| `bgc_mac_map` | upstream clone at its pinned commit (T297), BGC-MAC / BGC-MAP checkpoints, ESM-2 650M weights, packages |
| `chemical_structure` (Chemical Structure) | `stachelhaus_nn` + `raichu` + `bgc_mac_map` (ensemble engine); `chemical_structure.engine: maspr` gates `maspr` alone |
| `chemical_classification` (Chemical Classification) | `bgc_mac_map` + `npclassifier` + `classyfire` (+ `chamois` only when asked); the Snakemake gate leaves out a tool the config disables (`npclassifier.enabled: false`, `classyfire.enabled: false`, T118); `npclassifier` is verified as a local install (T191: clone, models, `funsuite-npclassifier`), `classyfire` with its settings |
| `bioactivity_properties` (Bioactivity & Properties) | `pikachu-chem` package |
| `consolidate` | `biopython`, `pydantic` packages |

- **Containerized rules (T81, T103).** With `use_container: true` and an image in `containers:` for `starfish` (the only tool with a container route since T103: `cassis` and `icsbgc` always run from their conda envs, and a `containers.cassis` / `containers.icsbgc` entry stops the workflow at parse time), the Snakemake `onstart` gate splits starfish's row in two. The host part is checked with `check_tool_health("starfish", host_only=True)`: the assets (the starfish HMMs) and the packages of the environment Snakemake runs in. The image part is checked by `check_image_health`, which runs the local `.sif` once as Snakemake runs the job (`apptainer exec --home <workdir> <--apptainer-args> <image> sh -c <probe>`, or `singularity`), with the environment the job inherits: `starfish`, `metaeuk`, `hmmsearch` and `bedtools` in `$FUNSUITE_STARFISH_ENV/bin` (the image must export it, as `starfish.def` does). Nothing is pulled or built. A `docker://` entry or a missing `.sif` stops the workflow when it is parsed (dry runs too); no `apptainer`/`singularity` on the host, an image that does not start or lacks a program, and `use_container: true` without `--use-apptainer` stop it in `onstart`. The host's own toolkit is never checked in place of the image. The image built from `workflow/containers/starfish.def` is unverified pending a Linux host with Apptainer (README, "Container for starfish").
- `funsuite setup` (installation) runs in the root env, which holds no third-party tool: neither antiSMASH, DIAMOND, BiG-SCAPE, f-BGM, FunBGCeX and CoreFinder, nor the `cassis.pl` / `smips.pl` Perl modules and MEME 4.11.2. It follows the dependency graph `SETUP_STEPS` (`src/funsuite_bgc_np/setup_tools.py`): it creates the tool environments first (`funsuite-antismash`, `funsuite-mibig-blast`, `funsuite-bigscape`, `funsuite-fbgm`, `funsuite-funbgcex`, `funsuite-corefinder`, `funsuite-meme`, `funsuite-cassis`, `funsuite-icsbgc`, `funsuite-smips`, ... with their post-deploy scripts, the variables that locate them such as `FUNSUITE_ANTISMASH_ENV`, `FUNSUITE_FUNBGCEX_ENV`, `FUNSUITE_COREFINDER_ENV`, `FUNSUITE_CASSIS_ENV`, `FUNSUITE_SMIPS_ENV` and `FUNSUITE_MEME_DIR` stored in them), installs the assets in dependency order (`cassis`, which clones CASSIS, before `icsbgc`, which requires it; `antismash` before the tools that read its Pfam-A.hmm), pre-builds Snakemake's rule environments and checks every tool inside the environment it runs in. On Apple silicon `funsuite-meme`, `funsuite-smips`, `funsuite-antismash` and `funsuite-starfish-toolkit` (and the rule environments of `antismash.yaml` and `smips.yaml`) are built for osx-64 and run under Rosetta 2, because a pinned package (MEME 4.11.2, perl < 5.24, antiSMASH's `nrpys`, the starfish package's pins) has no working osx-arm64 build. An environment built from an earlier version of its spec, or for the wrong platform, is rebuilt. A failed tool blocks only the tools that require it; setup ends with a summary and exits 1 when anything is not ready (README, “What `funsuite setup` does”).
- Unknown names in the `tools:` lists of `config/config.yaml` abort the pre-flight.
- Python packages come from the base `funsuite-bgc-np` package plus the extras declared in `pyproject.toml`: `ml` (f-BGM, BGC-MAC/MAP; only in `workflow/envs/fbgm.yaml` and `workflow/envs/bgc_mac_map.yaml`, never in the root environment), `bgcmac` (BGC-MAC/MAP, only in `workflow/envs/bgc_mac_map.yaml`, T85), `corefinder` (CoreFinder, pinned to the upstream transformers 4.41.2 freeze and installed only by `workflow/envs/corefinder.yaml`), `structure` (RAIChU / PIKAChU) and `web` (f-BGM plots). Each `workflow/envs/<tool>.yaml` installs `-e ../..` with the extra its rule needs, so `funsuite <tool>` resolves inside the rule's env (README, “Optional dependency groups”).
- A BGC Mining tool module that fails to import is recorded as `tool_unavailable` (`funsuite_bgc_np.mining.TOOL_UNAVAILABLE`); `funsuite bgc-mining --tools all` and the web runner refuse to run a silently shorter list, and an explicit request for that tool fails with the recorded import error.
- `mining.discover_bgcs` (`funsuite bgc-mining`, the web runner) hands one set of options to every BGC Mining tool; each tool picks the ones it names (`BaseTool.run_options`: the `_ICSBGC_KWARG_MAP` / `_CASSIS_KWARG_MAP` keys (`_SMIPS_KWARG_MAP` went with SMIPS's place in BGC Mining, T316), `STARFISH_RUN_OPTIONS`, and the parameters of `run_antismash`, `run_fbgm` and `run_funbgcex`) and the consolidation the ones `consolidate_sample` names (`CONSOLIDATE_SAMPLE_OPTIONS`, T97). A key that none of them takes, or one `discover_bgcs` sets itself (`log_file`, `assembly_path`, ...), is a `TypeError` raised before any tool runs, naming the key and the closest valid option (T104). Every tool's set includes `timeout_min` (the icsbgc, CASSIS, SMIPS and starfish maps dropped it before T104); `funsuite bgc-mining --timeout-min N` (T117) passes N as that `timeout_min`, so each tool run and the consolidation get N minutes each (no value: each keeps its own `TOOL_TIMEOUTS_MIN` limit). `run_funbgcex` has no `auto_download` option since T117: it was accepted and never read, so `discover_bgcs(auto_download=True)` is a `TypeError` like any unknown option; downloads happen only in `funsuite setup`. The consolidation switches are resolved once: `run_<stage>` or `skip_<stage>` for `mibig_blast`, `bigscape` and `corefinder`, or both when they agree (contradicting values are a `ValueError`), so `consolidate_sample` receives each keyword once. Before T104, `funsuite bgc-mining` with consolidation failed with `consolidate_sample() got multiple values for keyword argument 'skip_corefinder'` (it passed both CoreFinder spellings and the T97 filter forwarded the second again).

```bash
conda activate funsuite-bgc-np     # right after `funsuite setup` use: conda deactivate && conda activate funsuite-bgc-np
funsuite setup --check-only        # per-tool ready / NOT ready with the missing items listed
```


## Status level (T452)

BGC Mining (`funsuite bgc-mining`, `funsuite consolidate`) ends with one status level, `complete`, `degraded` or `failed`, written to its report as `step_status` and printed where the step ends
(`✓ ... complete`, `⚠ ... degraded — <tool> answered N of M BGCs (<recorded reason>)`, `✗ ... failed`; also appended to the run's
`<step id>/step_status.log`). The tools it counts: each mining tool whose output the consolidation parsed (antiSMASH, FunBGCeX, f-BGM, CASSIS, ICSBGC, starfish: a tool that ran and called nothing is an answer), and CoreFinder, the MIBiG search and BiG-SCAPE from the consolidation's own records (`completed` answered, `failed` failed, `skipped` not requested with its reason). A tool the run did not ask for (an opt-in tool left off, `--skip-<tool>`) is `not_requested`
and never degrades the step; the counts and reasons come only from what the step already records, and a report written before the field has no status
(the web says "not recorded", never `complete`). The exit code is unchanged: a degraded step is not a failure. `funsuite bgc-mining` and the web job pass the tools they asked for, so an asked tool whose output the report does not hold is `failed` (`The job asked for it, but the report holds no output of it.`); `funsuite consolidate` does not know what was asked and lists only the tools it found. The consolidated report holds the status as `step_status`. The rule, the REST labels and the
fields are in `docs/pipeline_five_steps.md` §5.1 and `docs/data_dictionary.md` §13.
