# T379 · BGC Mining: should the default antiSMASH profile `full` keep running `--tfbs`? (decision card)

**Status:** done (t379-full-profile-drops-bacteria-only-options, <this commit>; decision 43 applied: `full` runs 10 of the 13 toggles, without the bacterial-only `--cb-subclusters`, `--rre` and `--tfbs`; each of the 13 read in the installed antiSMASH 8.0.4 and its database tree, two integration tests pin what the reading rests on; the command FunSuite builds for `full` printed before and after through the real wrapper with only `run_process` replaced, the web job record and setup's `--check-prereqs` options likewise, `snakemake -n` with the integration config, unit suite, ruff, snakefmt and web tests green. Not run: a new antiSMASH run with the 10 toggles (the prompt waived it: outputs are reused whatever their options))

**Feature:** BGC Mining (Step 1), antiSMASH

BGC Mining (Step 1) · effort S (option B) · depends on: T370 (stacked below: BGC Annotate no longer writes TFBS rows) · spec:
decision 35 (antiSMASH's 13 analysis toggles), decision 42 (C234), `docs/bgc_mining.md` (the `full` profile),
`docs/bgc_annotate.md` §11 item 2

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, decisions 35 and 42 and the sections named above.

## Decided (the user, 2026-10-21, decision 43)

- Against the recommendation (A, keep it). The user's words: "drop --tfbs from full and other options that are only related to bacteria."
- So option B applies, widened: `--tfbs` leaves the `full` profile, and so does every other option of that profile whose models, databases or rules serve bacterial genomes only. This amends decision 35 (the default antiSMASH profiles).
- The card's task (only for option B) applies, extended. First list every option of the `full` profile and, for each, read in the installed antiSMASH 8.0.4 source or its documentation what it runs on, citing the file. Remove only those that are bacterial only. An option that also serves fungal genomes, or whose scope cannot be read from a source, stays, and the card says why. Existing antiSMASH outputs are reused whatever their options, so only new samples change; say so in the docs.

## Why this card exists

The user's note on C234 (decision 42, 2026-10-21) was "remove TFBS hits, is bacterial." T370 did what the card asked of BGC
Annotate: the `antismash_harvest` annotator reads antiSMASH's `tfbs_finder` output, counts the hits and writes no row
(`antismash_tfbs` retired in vocabulary 1.3.0). antiSMASH itself still runs `--tfbs`, because decision 35 runs all 13 analysis
toggles in the default profile `full` (`mining.ANTISMASH_ANALYSIS_TOGGLES`). Whether it should stop amends decision 35 and
changes BGC Mining's antiSMASH run, so it is the user's choice, kept out of T370.

What `--tfbs` is, read in the `funsuite-antismash` env (antiSMASH 8.0.4) on 2026-10-21: the module reads one matrix file,
`antismash/modules/tfbs_finder/data/PWMs.json` (`PWM_PATH` in `tfbs_finder.py`); its `run_on_record` calls
`run_tfbs_finder(record, options.tfbs_pvalue, options.tfbs_range)` with no taxon and the option takes no other file. The file
holds 50 position weight matrices with 24 species strings, every one a bacterium's (16 Streptomyces coelicolor, 6 E. coli
K-12 MG1655, then Pseudomonas, Mycobacterium, Caulobacter, Geobacter, Bacillus, Vibrio, Listeria, Lactococcus, Shewanella,
Corynebacterium, Salmonella and Streptococcus entries). On a fungal genome every hit is a bacterial regulator's motif.

## What `--tfbs` costs, measured without a new antiSMASH run

antiSMASH writes each module's run time into its JSON (`timings`). The two 13-toggle runs on this host (cards T258 and T260,
`--taxon fungi`, profile `full`, `--cpus 4`; the wall time from the run logs' start and exit lines):

| Run | `tfbs_finder` | All modules | Share | Run wall time | Hits | `tfbs_finder` in the JSON |
|---|---|---|---|---|---|---|
| NC_007199.1 (Af293 chromosome 6, 6 regions) | 0.64 s | 4,343.5 s (CASSIS 3,989.4 s) | 0.015 % | 72 min 41 s | 209 | 65,440 of 14,624,042 bytes (0.45 %) |
| NC_007198.1 (Af293 chromosome 5, 9 regions) | 0.86 s | 3,016.6 s | 0.029 % | 50 min 35 s | 241 | 75,438 of 16,200,338 bytes (0.47 %) |

The hits also become `misc_feature`s ("TFBS match to DmdR1, Iron(II)-dependent repressor, confidence: weak, score: 24.27") in
antiSMASH's GenBank files (209 in `NC_007199.1.gbk`, 30 to 66 per region file) and a TFBS panel per region in its HTML. The
time of writing those outputs is not timed separately; it is in the run's last seconds with every other output.

## Options

- **A. Keep `--tfbs` in `full` (decision 35 unchanged).** antiSMASH's own output stays complete for the options it was given:
  its HTML, JSON and GenBank show the bacterial TFBS matches, as any 13-toggle antiSMASH run does. BGC Annotate counts them and
  writes no row (T370). Cost: under 1 s and about 0.5 % of the JSON per chromosome. Nothing changes.
- **B. Drop `--tfbs` from `full` (12 toggles; amends decision 35).** antiSMASH's output no longer holds the bacterial matches
  (no TFBS panel, no `misc_feature`, no `tfbs_finder` module: the harvest summary then lists it `absent`). Saves under 1 s per
  chromosome. Work: `mining.ANTISMASH_ANALYSIS_TOGGLES` and the `full` profile's help (`cli.py`), `config/config.yaml`'s comment,
  `tests/test_mining.py` (it pins `--tfbs` in `full`), `README.md`, `docs/bgc_mining.md`, `docs/bgc_annotate.md` §9 and §11, and
  the "13 toggles" wording (25 lines in 12 files of `src/`, `docs/` outside the board, `README.md` and `config/`). A sample whose antiSMASH output is
  already complete keeps it: BGC Mining reuses a completed antiSMASH directory whatever its options (`mining.py`,
  `is_antismash_complete`), so only new samples, or ones whose antiSMASH output is removed, run without `--tfbs`.
- **C. Keep `--tfbs` only in the old `comprehensive` profile.** Not a real option: `comprehensive` never ran it (9 toggles,
  decision 35).

## Recommendation

**A.** The user's request concerned the evidence BGC Annotate builds on, and T370 meets it: no TFBS row reaches a gene, a BGC
summary, the dataset or the web. Keeping `--tfbs` costs under 1 s per chromosome and keeps decision 35's rule simple ("every
analysis toggle of antiSMASH 8.0.4"), and antiSMASH's HTML labels each match with the bacterial regulator and species it
comes from. Choose B if antiSMASH's own HTML and GenBank should not show bacterial TFBS matches to the people who open them.

## Task (only for option B)

Files: `src/funsuite_bgc_np/mining.py` (`ANTISMASH_ANALYSIS_TOGGLES`, the `full` docstring), `src/funsuite_bgc_np/cli.py` (the
`--annotation-profile` help), `config/config.yaml`, `tests/test_mining.py`, `README.md`, `docs/bgc_mining.md`,
`docs/bgc_annotate.md` (§9, §11), `src/funsuite_bgc_np/bgc_annotate/antismash_module_map.yaml` (the module's `option`).
Verify: `python -m pytest -m "not integration" -q`, `ruff check src workflow tests`, and one real `funsuite antismash` run of
`NC_007199.1` with `full` whose command and JSON hold no `--tfbs` / `tfbs_finder`.

Commit (option B): `feat(mining): the full antiSMASH profile runs 12 analysis toggles, without the bacterial TFBS finder`

## Outcome

Applied on 2026-10-21 (decision 43, option B widened). The default profile `full` now runs **10 of antiSMASH 8.0.4's 13
analysis toggles**: every toggle whose models or data also serve fungal genomes. `--cb-subclusters`, `--rre` and `--tfbs`
are left out because what they run on is bacterial only. No option's scope was unclear, so none stayed for that reason.
The commit title is `feat(mining): the full antiSMASH profile runs 10 analysis toggles, without the bacteria-only ones`:
the widened decision removes three toggles, not the one (12 toggles) the card's option B named.

**What each option of the old `full` runs on.** Read in the antiSMASH 8.0.4 package of `funsuite-antismash`
(`lib/python3.11/site-packages/antismash/`, paths below relative to it) and the database tree `funsuite setup` downloads
(`<databases>`). "Af293" is the two 13-toggle runs of T258 and T260 (`--taxon fungi`; chromosome 6, 6 regions, and
chromosome 5, 9 regions). The same table, with more detail, is in `docs/bgc_mining.md`.

| Option | What it runs on (source) | Scope | Decision |
|---|---|---|---|
| `--cb-general` | ClusterBlast database (`modules/clusterblast/__init__.py:31`, `<databases>/clusterblast/clusters.txt`: 190,990 regions, 1,450 of them Aspergillus regions, plus Saccharomyces, Schizosaccharomyces and other fungi); the top hit of all 15 Af293 regions is an Aspergillus genome | fungal too | stays |
| `--cb-subclusters` | `modules/clusterblast/data/sub/clusters.txt` (`sub.py:33`): 126 subclusters of 67 GenBank records. By their proteins, 51 records are MIBiG 4.0 entries of 14 bacterial genera (Streptomyces, Amycolatopsis, Micromonospora ...). For the other 16, NCBI esummary (2026-10-21) gives Streptomyces (9), Nocardia, Lentzea, Amycolatopsis, Salinispora, Bacillus and Photorhabdus, plus GY241466, a patent sequence of the everninomicin cluster (Micromonospora carbonacea in MIBiG). None is fungal, and no subcluster ranked for any Af293 region | bacterial only | **removed** |
| `--cb-knownclusters` | MIBiG 4.0 (`modules/clusterblast/__init__.py:44`), with fungal entries; Af293 ranks fumiquinazoline and pyripyropene | fungal too | stays |
| `--cc-mibig` | MIBiG 4.0 (`modules/cluster_compare/__init__.py:32`, `<databases>/clustercompare/mibig/4.0/data.json`) | fungal too | stays |
| `--asf` | 9 HMMER2 profiles: type I PKS KS/AT/ACP/DH/ER/KR, the thioesterase and P450 (`modules/active_site_finder/__init__.py:88`, `analysis.py:25`); 9 and 11 checked domains on Af293. Chemical Structure's routing evidence reads them | fungal too | stays |
| `--clusterhmmer`, `--fullhmmer` | Pfam-A (`detection/cluster_hmmer/__init__.py:27`, `detection/full_hmmer/__init__.py:27`) | fungal too | stays |
| `--tigrfam` | TIGRFAMs, 4,488 models (`detection/tigrfam/__init__.py:29`). Built for prokaryotic annotation, but 43 descriptions name eukaryotic, fungal or yeast families; 16 hits on each Af293 chromosome (6 amino acid adenylation domains, an EasF-family methyltransferase ...) | fungal too | stays |
| `--pfam2go` | the InterPro2GO Pfam-to-GO mapping (`modules/pfam2go/__init__.py:21`, `data/pfam2go.txt`) | fungal too | stays |
| `--rre` | RREFinder (`modules/rrefinder/__init__.py:49`): 28 profile HMMs in `data/RREFam.hmm` (`:108`), each the RRE of a bacterial RiPP class. The docstring (`:4-8`) says "found in roughly half of all bacterial RiPP classes". It scans every RiPP protocluster (`rrefinder.py:159`), including the `fungal-RiPP` rule's (`detection/hmm_detection/cluster_rules/strict.txt:504`), with these models only; no Af293 region is a RiPP | bacterial only | **removed** |
| `--smcog-trees` | 301 smCOG alignments, 25,120 sequences (`modules/smcog_trees/__init__.py:75`). At least 68 are A. fumigatus A1163 and A. nidulans FGSC A4 proteins, in 39 alignments; 28 and 25 trees on Af293 | fungal too | stays |
| `--tfbs` | `modules/tfbs_finder/data/PWMs.json` (`tfbs_finder.py:32`; `run_on_record` passes no taxon, `__init__.py:125`): 50 matrices, 24 species strings, all bacterial; 209 and 241 matches on Af293 | bacterial only | **removed** |
| `--cassis` | promoter motifs around antiSMASH's core genes (`detection/cassis/__init__.py:94`); antiSMASH refuses it for any taxon but fungi (`:110`) | fungal only | stays |
| `--hmmdetection-strictness relaxed` | detection rules; `--taxon fungi` applies the fungal multipliers (`detection/hmm_detection/__init__.py:90`) | both | stays |

**`--taxon fungi` turns none of the 13 off.** The premise that it disables some modules does not hold for 8.0.4.
antiSMASH runs a module when its `is_enabled(options)` says so (`main.py:269`). Among the 13 modules, only CASSIS reads
the taxon, and only to refuse a non-fungal run (`detection/cassis/__init__.py:110`). Elsewhere the taxon sets the
detection multipliers and refuses a gene finder (`support/genefinding/__init__.py:68`). So none of the three removed
options was a no-op: both Af293 JSONs hold `antismash.modules.rrefinder`, `antismash.modules.tfbs_finder` and a
ClusterBlast `subcluster` result. On Af293, `--rre` found no RiPP gene to scan and SubClusterBlast ranked nothing, but
both ran. One integration test checks that no module directory of the 13 reads `taxon` except CASSIS's.

**Wiring.** The profile is defined in one place, `mining.antismash_profile_flags`, which now reads the new
`mining.ANTISMASH_FULL_PROFILE_TOGGLES`: `ANTISMASH_ANALYSIS_TOGGLES` minus `ANTISMASH_BACTERIAL_ONLY_TOGGLES`, with each
reason in a comment. `ANTISMASH_ANALYSIS_TOGGLES` still lists all 13, because it is a fact about antiSMASH and the run
log counts against it ("10 of 13 analysis toggles"). The CLI (`funsuite antismash`, `bgc-mining`), the Snakemake adapter
(`funsuite antismash --annotation-profile`) and the web runner (`job_parameters` filters the same flags) all follow
without code changes of their own. The `subclusters` switch now changes nothing in `full`. Setup is unchanged: the three
removed options read data shipped in the antiSMASH package, not the database tree, so no download served them alone, and
`REQUIRED_ANTISMASH_DATABASES` is the same. Setup's `--check-prereqs` runs with the default run's options, now without
the three, and each module checks its own prerequisites whatever the toggles. `comprehensive` and `standard` keep
`--cb-subclusters` because decision 43 names `full` only (card T387 asks the user). `bgc_annotate/antismash_module_map.yaml`
is unchanged, although this card's Task named its `option` fields. Each field names the antiSMASH option that writes the
module, which stays true, and the file's sha256 is in the harvest's cache key, so an edit would re-harvest every tree
with no change in content. A JSON without `rrefinder` or `tfbs_finder` is listed `absent` in the summary (code read,
`antismash_harvest.py:652`), and a ClusterBlast block with no `subcluster` is skipped (`:1156`).

**Existing outputs.** BGC Mining reuses a completed antiSMASH directory whatever options it ran with
(`mining.is_antismash_complete`), and the Snakemake rule's params (`antismash.annotation_profile`) still say `full`.
Only new samples, or samples whose `antismash/` directory is removed, run the 10 toggles. The docs say so (README,
`docs/bgc_mining.md`, `config/README.md`, `config/config.yaml`).

**Real check (no antiSMASH run, as the prompt allowed).** `$SCRATCH/T379/print_full_command.py` calls the real
`mining.run_antismash` on `NC_007199.1` with the real antiSMASH binary, MEME bin and database path, and replaces only
`run_process`. Results, base `bad22b21` → branch:
- the `full` command lost `--cb-subclusters --rre --tfbs` and is otherwise identical: `--taxon fungi`, `--databases`, the
  10 toggles in decision 35's order, `--hmmdetection-strictness relaxed`, `--executable-paths meme=...,fimo=...`,
  `--genefinding-tool none`;
- `comprehensive` (9), `standard` (8) and `minimal` (0) are unchanged;
- the web job record's `analysis_toggles` went from 13 to the same 10;
- setup's `--check-prereqs` options lost the same three.
`snakemake -n --configfile .tests/integration/config/config.yaml` plans 13 jobs, exit 0.

**Not done.** A live antiSMASH run with the 10 toggles: the prompt waived it, and the card's own Verify asked for one.
Upstream documentation pages were not fetched; the source and data files of the installed package are the citations.
