# Virulence calibration: the five measurements, the two evaluation sets and the release gate

**Status.** Measurements 1, 1b and 2 were run on 2026-11-05 and are recorded (1b is §2b: the same strata against realistic negatives; it earned no floor on either track at the stated rate, and **it decides the plant track as well as the animal one**, so a PHI-base homologue is E4 and a `candidate` on both; 1b was run again on 2026-11-06 to record that, `m1` again with every number identical). **Measurements 1 and 1b were run again on 2026-11-20 on the PHI-base partitions of builder version 2** (the 381 proteins that `funsuite setup --tools phibase` now reads through NCBI Protein for the records that name only a GenBank or EMBL protein accession are in them, 63 of Pezizomycotina): **every floor, every reason a stratum has none and the adopted table are the same**; the gold sets and the counts behind the floors moved by a few queries (plant 3,861 queries, 2,463 positive; animal 585, 471 positive; 13,401 realistic negatives) and the tables below are those of the new records. Measurements 2 and 3 were run on the builder-1 partitions and were not repeated: their constants are the caps, and a gold set that gains a few proteins cannot lower a cap. **Measurement 3 (FunVFPred on *A. fumigatus*) was run on 2026-11-07** and is recorded (§4): no score threshold reaches the bar, the ROC-AUC on PHI-base's tested negatives is 0.54 and the **cap stands (E5)**. With 1, 1b, 2 and 3 recorded, every host context's requirement of the release gate is met (§0).
The harness for measurements 4 and 5 is built and tested on small tables; their records do not exist (they need the 3 to 6 genomes of the calibration budget, which has not yet been approved). **Measurement 4 also reads PHI-base's own fungal effector proteins as a protein set** (§4b): the carrier, its counts and its commands are built, and its annotation is a host's run that has not been made. Specification: `docs/bgc_annotate.md` §32.14.
Maintainer script: `tests/benchmark/virulence_calibration.py`. Tests: `tests/test_virulence_calibration.py`.

**Records** (package resources, quoted here so that a record edited or re-run without this report fails a test):

| measurement | record | sha256 |
|---|---|---|
| 1, PHI-base transfer floors (run again 2026-11-20 on the builder-2 partitions) | `resources/virulence/phibase_transfer_calibration.json` | `0d37940bb2a08b9db2a374aaf2bc096a7d89ff19d07736651607030b6a0afaab` |
| 1b, the same strata against realistic negatives (run again 2026-11-06 with `decides` animal and plant, and 2026-11-20 on the builder-2 partitions) | `resources/virulence/phibase_realistic_calibration.json` | `e8e496484e653a46bf3b1d88e4b54ff5e23f5c77030b70d95c85cde5e567ca0c` |
| 2, EffectorP 3.0 on held-out proteins | `resources/virulence/effectorp_calibration.json` | `82ea05677ff1dc7d666964726774f318ea3f72c6acabf4afc7c0c0dad0e3be3c` |
| 3, FunVFPred on *A. fumigatus* (run 2026-11-07) | `resources/virulence/funvfpred_calibration.json` | `b48e2d4f18eeae1f7538153c5bfa49e23fe29eee392b16b3748782649fe8214e` |
| 4, the secretome recall penalty | not run | |
| 5, the false-positive load | not run | |

## 0. What this changes

| constant | before | now |
|---|---|---|
| `TOOL_DEFAULTS["bgc_annotate"]["phibase"]` | five flat floors, provisional | `floors[track][class][relation] = {e2, e3}` (identity, coverage, bit score or `None`), measured |
| `policies.P19.release_gate.measurements` | empty | measurements 1 and 2 (date, source, sha256 of the record); 1b; **3 (2026-11-07)** |
| `policies.P19.classifier_calibration.virulence_prediction.animal` (measurement 3) | `null` | `{level: E5, min_score: null, measured: 2026-11-07}`: the measurement confirmed the cap |
| `policies.P19.classifier_calibration.effector_prediction.plant` | `null` | `{level: E4, min_score: null, measured: 2026-11-05}`: the measurement confirmed the cap |
| policies version | 1.37.0 | 1.38.0; 1.39.0; 1.41.0 (with 1.40.0 of the resistance release gate); **1.44.0 (measurement 3; 1.42.0 and 1.43.0 belong to other changes)**; 1.50.0 (measurements 1 and 1b measured again on the builder-2 partitions, same floors; the date and sha256 of both are the change) |
| `policies.P19.release_gate.judgement_calls` | the targets, the prior term, the realistic rate and the undeclared host were constants of the code or unrecorded | data with a reason each, read by `virulence_calibration.judgement_calls()` |
| `policies.P19.release_gate.measurements` | 1 and 2 | 1, 1b and 2; 1 re-run only to record `prior_term_tracks` (every number unchanged) |
| `policies.P19.release_gate.judgement_calls.realistic_evaluation.decides` (2026-11-05) | `[animal]` | `[animal, plant]`: `TOOL_DEFAULTS["bgc_annotate"]["phibase"]["floors"]` equals `adopted_floors_table`; the six plant homologue strata have no floor |

In a run (measurements 1 and 2): under `--host-context plant` a gene with a `phi_hit` at E2-E3 (or a `virulence_family` at E1-E3) is **`supported`** where it was a `candidate` that said it waited for measurements 1 and 2; under `animal`, `both`
and `unknown` it stayed a `candidate` that named measurement 3 (FunVFPred). **Since measurement 3 (2026-11-07, policies 1.44.0) the same is true under every host context, the default `unknown` included**: see §4, "What changes in a run". `phi_hit` levels move with the floors: animal-host rows and tested negatives are E4, a same-genus strong phenotype is E3 and no longer E2, a
copy of the query (identity >= 0.95) with a strong phenotype is E2. No gene's role, level, class or EC changes. Checked live on a planted PHI-base tree (13 proteins, real DIAMOND 2.2.8 against
PHI-base 4.19, 3 CPUs, 2 s a run; the same inputs with the previous code and with the new code):

| host context | previous commit | this branch |
|---|---|---|
| plant | candidate E3 x6, none x6, tested negative x1 | **supported E2 x2, supported E3 x4**, none x6, tested negative x1 |
| unknown | candidate E2 x3, E3 x6, E4 x1; none x3 | candidate E2 x2, E3 x4, E4 x4; none x3 |
| animal | (not run) | candidate E4 x8; none x4; tested negative x1 |
| both | (not run) | candidate E2 x2, E3 x4, E4 x4; none x3 |

The role and level of every gene are identical in all six runs.

## 1. Reproduce

Everything below runs in the checked-out code (`PYTHONPATH=<worktree>/src`), with the DIAMOND of `funsuite-mibig-blast`. Measurement 1 reads the PHI-base asset (`funsuite setup --tools phibase`) and the pinned
NCBI Taxonomy (`funsuite setup --tools taxdump`); measurement 2 also the EffectorP files and environment (`funsuite setup --tools effectorp`) and the source tree of EffectorP 3.0
(`git clone https://github.com/JanaSperschneider/EffectorP-3.0`, commit `157a99d54c9e`, whose `TrainingData_*/NEGATIVE_TRAININGSET_*.fasta` are its negative training sets). The records are byte-identical across runs.

```
export PYTHONPATH=<worktree>/src FUNSUITE_MIBIG_BLAST_ENV=~/miniforge3/envs/funsuite-mibig-blast FUNSUITE_TAXDUMP_DIR=<third_party>/taxdump
python tests/benchmark/virulence_calibration.py m1 --phibase-root <FUNSUITE_PHIBASE_DIR> --work <dir> --write-record        # 34 to 40 s, 3 CPUs
export FUNSUITE_EFFECTORP_ENV=<third_party>/../funsuite-effectorp FUNSUITE_EFFECTORP_DIR=<third_party>/effectorp
python tests/benchmark/virulence_calibration.py m2 --phibase-root <FUNSUITE_PHIBASE_DIR> --effectorp-repo <EffectorP-3.0 clone> --work <dir> --write-record   # 54 s (both modes)
export FUNSUITE_REFHITS_DIR=<third_party>/refhits
python tests/benchmark/virulence_calibration.py m1b --phibase-root <FUNSUITE_PHIBASE_DIR> --refhits-dir $FUNSUITE_REFHITS_DIR --work <dir> --write-record   # 263 to 327 s, 3 CPUs
# measurement 3: build the gold proteins, run FunVFPred on them (with the funsuite-funvfpred environment and assets: FUNSUITE_FUNVFPRED_ENV, FUNSUITE_FUNVFPRED_DIR, FUNSUITE_MIBIG_BLAST_ENV), score
python tests/benchmark/virulence_calibration.py m3 --phibase-root <FUNSUITE_PHIBASE_DIR> --list-gold gold.faa
funsuite funvfpred --fasta gold.faa --output funvfpred/ --cpus 3 --training-overlap all   # 522 s for the 206 proteins at 3 CPUs; writes funvfpred_scores.tsv (accession, score), funvfpred_training_overlap.tsv (accession, stratum, best hit; no header) and funvfpred.json
python tests/benchmark/virulence_calibration.py m3 --phibase-root <FUNSUITE_PHIBASE_DIR> --scores funvfpred/funvfpred_scores.tsv --overlap funvfpred/funvfpred_training_overlap.tsv --run funvfpred/funvfpred.json --write-record
# measurements 4 and 5: on the BGC Annotate tree of each benchmark genome annotated over every gene (`funsuite consolidate --every-gene`, then `funsuite bgc-annotate`: the campaign runner's `--genome-wide`
# makes the trees and keeps the three files these read, docs/benchmarks/calibration_campaign.md section 2). A tree is read through ResultsLayout, any number of trees in one command, each genome and the pool by host context;
# measurement 4 uses the trees of one host context (both), measurement 5 those of each context (both, animal, plant, unknown)
python tests/benchmark/virulence_calibration.py m4 --tree readings/both/<genome 1> --tree readings/both/<genome 2> ... --write-record
# measurement 4's effector population (a protein set, not a genome; docs/benchmarks/calibration_campaign.md section 2): build the carrier from the installed PHI-base (seconds), annotate it on a host that has SignalP 6,
# DeepLoc 2.1 and DeepTMHMM2 with the two funsuite commands the build prints, and read the tree it makes beside the genome trees (--tree is optional: the population can be read alone)
python tests/benchmark/virulence_calibration.py m4-carrier --phibase-root <FUNSUITE_PHIBASE_DIR> --out <dir>
python tests/benchmark/virulence_calibration.py m4 --population <dir>/effector_population.json --population-tree <dir>/tree [--tree readings/both/<genome 1> ...] --write-record
python tests/benchmark/virulence_calibration.py m5 --tree readings/both/<genome 1> --tree readings/animal/<genome 1> ... --write-record   # the genome's length is the report's; --genome-length-bp overrides it for one tree
```

After a measurement is run, list it in `policies.P19.release_gate.measurements` (`{date, source, record_sha256}`, as `cal.recorded_measurements()` prints) and, for a classifier, write its constant under
`classifier_calibration`; `tests/test_virulence_calibration.py` fails until the entry equals the record, and fails if a constant exists while a measurement it needs has no record.

## 2. Measurement 1: the PHI-base transfer floors

**Gold set.** PHI-base 4.19's Pezizomycotina proteins (the PHI-base asset: 24,122 records, Pezizomycotina 8,643 interactions over 4,487 UniProt accessions and 63 GenBank or EMBL accessions read through NCBI Protein, in 130 species; the numbers of an earlier build, 8,523 / 4,447 / 126, are older).
On a host track a query is *positive* when one of its interactions on that host kingdom shows a virulence phenotype and *negative* when they are all `unaffected pathogenicity` (a mutant tested and found not to matter);
a protein with only a `lethal` phenotype is not in the set. Plant track: **3,861 queries, 2,463 positive (559 with a strong phenotype), 1,398 negative** (prevalence 0.638; 245 are positive and also have a tested negative).
Animal track (animal hosts, humans included): **585 queries, 471 positive, 114 negative** (prevalence 0.805), of which 255 are on a mammalian host (208 positive, 47 negative; the asset's 258 mammalian-host proteins less 3 with only a
lethal or chemistry phenotype).

**Hold-out (item 6, §5 rule 5).** Each query is searched with the annotator's own options (`--ultra-sensitive --evalue 1e-5 --max-hsps 1 --query-cover 50 --subject-cover 50`, `--max-target-seqs 50`) against its track's
partition; the query itself (3,857 + 584 hits) and every target at >= 95 % identity are dropped (869 + 65 hits), and the first 25 left are its hits. No protein finds itself or a copy of itself. The hits at >= 95 % to
**another record** are measured apart as the *near-identical* relation, because that is the evidence for a genome whose gene is itself in PHI-base (the replication of a phenotype between independent records of one gene).
The queries are joined into 2,480 and 443 clusters (>= 40 % identity and 60 % coverage, from the search's own hits) for the bootstrap.

**Strata and the rule.** Track (plant, animal) x class of the claim (strong: loss of pathogenicity, effector; weak: reduced or increased virulence; negative: tested negative) x relation of the reference's pathogen to
the query's (same genus, another genus of Pezizomycotina, outside Pezizomycotina, near-identical). A query is *called* in a stratum at an identity floor when a hit of the stratum reaches it; the call is right when
the query has the stratum's target label. For each stratum and level, among the identity floors (coverage 0.50 and no bit score floor are the search's own), those that call >= 30 queries and whose Wilson 95 % lower bound
of the precision is >= `max(target, prevalence)` (**E3 0.75, E2 0.85**), the one that calls the most queries correctly (the loosest), confirmed by the cluster bootstrap's lower bound at the same bar. E2's floors may not
be looser than E3's; a tested negative has no E2. The targets are stated, not derived; table 3 gives the choice at other targets.

**Disclosure: the rule was changed after the first run.** The first version searched all three floors of a 455-point grid at targets 0.80 and 0.90. It chose a bit score floor of 300 as the E2 floor of two plant strata
(38 and 40 queries called, all of them correct: a point where noise passed the bar; the best of 455 points is not an unbiased estimate), so the search was restricted to the identity floor, and the coverage and bit score floors are reported (`tightening_at_e3`) and not
searched. At 0.80 / 0.90 on the identity floor alone, a strong phenotype in the genome's genus has no E3 floor on the plant track (lower bound 0.79 on 194 queries), while the same precision on 730 queries in another genus
passes at 0.40: the stratum with fewer queries is excluded by its sample size, not by a lower precision (point estimates 0.85 and 0.83). The targets were therefore set to 0.75 (E3, at least three called genes in four
with 95 % confidence) and 0.85 (E2), which is stricter than E3 elsewhere in the framework (E3 of `ref_hit` is an identity of 0.30). **This is a judgement and the maintainers' to overturn**: table 3 is the full answer at
0.70 to 0.90, with and without the prevalence term, and the constants are `E2_TARGET` and `E3_TARGET` of `virulence_calibration.py`.

**Table 1. The floors chosen** (identity; the coverage is 0.50 and there is no bit score floor in every row; `bar` = max(target, prevalence)):

| track | class | relation | gold queries | with a hit | E3 identity | queries called | precision | Wilson lower | bootstrap lower | bar | E2 identity | E2 queries | E2 precision |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| plant | strong | same genus | 3861 | 240 | 0.3 | 203 | 0.86 | 0.80 | 0.79 | 0.750 | none | - | - |
| plant | strong | other genus | 3861 | 891 | 0.3 | 747 | 0.83 | 0.80 | 0.78 | 0.750 | none | - | - |
| plant | strong | outside pezizomycotina | 3861 | 305 | 0.3 | 229 | 0.86 | 0.81 | 0.79 | 0.750 | 0.65 | 79 | 0.94 |
| plant | strong | near identical | 3861 | 137 | 0.95 | 137 | 0.93 | 0.88 | 0.87 | 0.750 | 0.95 | 137 | 0.93 |
| plant | weak | same genus | 3861 | 846 | 0.55 | 284 | 0.82 | 0.77 | 0.76 | 0.750 | none | - | - |
| plant | weak | other genus | 3861 | 1888 | 0.35 | 1466 | 0.79 | 0.77 | 0.76 | 0.750 | none | - | - |
| plant | weak | outside pezizomycotina | 3861 | 552 | 0.6 | 78 | 0.92 | 0.84 | 0.83 | 0.750 | 0.7 | 54 | 0.96 |
| plant | weak | near identical | 3861 | 261 | 0.95 | 261 | 0.86 | 0.81 | 0.80 | 0.750 | none | - | - |
| plant | negative | same genus | 3861 | 880 | none | - | - | - | - | 0.750 | none | - | - |
| plant | negative | other genus | 3861 | 1401 | none | - | - | - | - | 0.750 | none | - | - |
| plant | negative | outside pezizomycotina | 3861 | 220 | none | - | - | - | - | 0.750 | none | - | - |
| plant | negative | near identical | 3861 | 120 | none | - | - | - | - | 0.750 | none | - | - |
| animal | strong | same genus | 585 | 25 | none | - | - | - | - | 0.805 | none | - | - |
| animal | strong | other genus | 585 | 39 | none | - | - | - | - | 0.805 | none | - | - |
| animal | strong | outside pezizomycotina | 585 | 81 | none | - | - | - | - | 0.805 | none | - | - |
| animal | strong | near identical | 585 | 7 | none | - | - | - | - | 0.805 | none | - | - |
| animal | weak | same genus | 585 | 137 | none | - | - | - | - | 0.805 | none | - | - |
| animal | weak | other genus | 585 | 167 | none | - | - | - | - | 0.805 | none | - | - |
| animal | weak | outside pezizomycotina | 585 | 202 | none | - | - | - | - | 0.805 | none | - | - |
| animal | weak | near identical | 585 | 40 | none | - | - | - | - | 0.805 | none | - | - |
| animal | negative | same genus | 585 | 81 | none | - | - | - | - | 0.750 | none | - | - |
| animal | negative | other genus | 585 | 75 | none | - | - | - | - | 0.750 | none | - | - |
| animal | negative | outside pezizomycotina | 585 | 124 | none | - | - | - | - | 0.750 | none | - | - |
| animal | negative | near identical | 585 | 14 | none | - | - | - | - | 0.750 | none | - | - |

**Table 2. Why a level has no floor** (`below_bar`: no point reaches the bar; `insufficient_data`: no point calls 30 queries; `not_confirmed`: the bootstrap does not confirm any point the Wilson bound passes; `no_e3`: nothing
to tighten; `not_applicable`: a tested negative is never above E3):

| track | class | relation | E3 | E2 |
|---|---|---|---|---|
| plant | strong | same genus | measured | below_bar |
| plant | strong | other genus | measured | not_confirmed |
| plant | weak | same genus | measured | below_bar |
| plant | weak | other genus | measured | below_bar |
| plant | weak | near identical | measured | below_bar |
| plant | negative | same genus | below_bar | not_applicable |
| plant | negative | other genus | below_bar | not_applicable |
| plant | negative | outside pezizomycotina | below_bar | not_applicable |
| plant | negative | near identical | below_bar | not_applicable |
| animal | strong | same genus | insufficient_data | no_e3 |
| animal | strong | other genus | below_bar | no_e3 |
| animal | strong | outside pezizomycotina | below_bar | no_e3 |
| animal | strong | near identical | insufficient_data | no_e3 |
| animal | weak | same genus | below_bar | no_e3 |
| animal | weak | other genus | not_confirmed | no_e3 |
| animal | weak | outside pezizomycotina | below_bar | no_e3 |
| animal | weak | near identical | below_bar | no_e3 |
| animal | negative | same genus | below_bar | not_applicable |
| animal | negative | other genus | below_bar | not_applicable |
| animal | negative | outside pezizomycotina | below_bar | not_applicable |
| animal | negative | near identical | insufficient_data | not_applicable |

**Table 3. The choice at other targets** (Wilson only; identity floor and queries called; with the prevalence term / without it):

| track | class | relation | 0.70 | 0.75 | 0.80 | 0.85 | 0.90 |
|---|---|---|---|---|---|---|---|
| plant | strong | same genus | 0.3 (203) / 0.3 (203) | 0.3 (203) / 0.3 (203) | 0.3 (203) / 0.3 (203) | none / none | none / none |
| plant | strong | other genus | 0.3 (747) / 0.3 (747) | 0.3 (747) / 0.3 (747) | 0.3 (747) / 0.3 (747) | 0.6 (388) / 0.6 (388) | none / none |
| plant | strong | outside pezizomycotina | 0.3 (229) / 0.3 (229) | 0.3 (229) / 0.3 (229) | 0.3 (229) / 0.3 (229) | 0.5 (106) / 0.5 (106) | none / none |
| plant | strong | near identical | 0.95 (137) / 0.95 (137) | 0.95 (137) / 0.95 (137) | 0.95 (137) / 0.95 (137) | 0.95 (137) / 0.95 (137) | none / none |
| plant | weak | same genus | 0.3 (613) / 0.3 (613) | 0.45 (392) / 0.45 (392) | none / none | none / none | none / none |
| plant | weak | other genus | 0.3 (1587) / 0.3 (1587) | 0.3 (1587) / 0.3 (1587) | 0.5 (1085) / 0.5 (1085) | none / none | none / none |
| plant | weak | outside pezizomycotina | 0.3 (417) / 0.3 (417) | 0.35 (330) / 0.35 (330) | 0.6 (78) / 0.6 (78) | 0.7 (54) / 0.7 (54) | none / none |
| plant | weak | near identical | 0.95 (261) / 0.95 (261) | 0.95 (261) / 0.95 (261) | 0.95 (261) / 0.95 (261) | none / none | none / none |
| animal | strong | same genus | none / none | none / none | none / none | none / none | none / none |
| animal | strong | other genus | none / 0.3 (33) | none / 0.3 (33) | none / none | none / none | none / none |
| animal | strong | outside pezizomycotina | none / 0.3 (64) | none / 0.5 (37) | none / none | none / none | none / none |
| animal | strong | near identical | none / none | none / none | none / none | none / none | none / none |
| animal | weak | same genus | none / 0.3 (115) | none / 0.3 (115) | none / none | none / none | none / none |
| animal | weak | other genus | 0.3 (151) / 0.3 (151) | 0.3 (151) / 0.3 (151) | 0.3 (151) / 0.3 (151) | none / none | none / none |
| animal | weak | outside pezizomycotina | none / 0.3 (172) | none / 0.65 (36) | none / none | none / none | none / none |
| animal | weak | near identical | none / 0.95 (40) | none / 0.95 (40) | none / none | none / none | none / none |

**Reading.**

1. *Plant track.* A hit to a strong-phenotype reference is a reliable E3 at any identity from 0.30 (precision 0.83 to 0.86, against a prior of 0.64), whatever the relation; a weak phenotype needs 0.35 (another genus), 0.55 (the
   same genus) or 0.60 (outside Pezizomycotina), because it is less often reproduced. **E2 is reached only where the evidence is of another kind**: a copy of the query in another record (identity >= 0.95, strong phenotype:
   0.93 precision on 137 queries) and a reference outside Pezizomycotina (the proteins that PHI-base also records for bacteria and oomycetes are conserved signalling and metabolic genes whose phenotype is reproduced:
   strong from 0.65, weak from 0.70; 79 and 54 queries). Within Pezizomycotina the precision of a phenotype transfer is about 0.85 at best however close the reference is, because the same gene is often tested in different hosts
   and conditions: no identity floor makes it E2.
2. *A tested negative is never a reliable E3.* A hit to a tested negative predicts a tested negative for 19 to 59 % of the queries (the prior is 36 % on the plant track): the best case, the same genus, is 0.59 on 569
   queries (lower bound 0.55). Two independent records of near-identical proteins disagree: of 120 queries with a near-identical tested-negative hit, 66 % are positive. The rows stay (`polarity` negative, the gene's
   `conflicts_with_tested_negative`), at E4.
3. *Animal track.* No stratum reaches the bar. The best lower bounds (0.75 to 0.79) are under the 0.805 prevalence of the gold set, which is 80 % positive after a literature that publishes the genes that matter, and has 114
   tested negatives (47 on a mammal). Without the prevalence term several strata pass at 0.75 (table 3, the second figure of each pair): weak phenotypes in another genus (151 queries, precision 0.87), the same genus
   (115, 0.83), outside Pezizomycotina from 0.65 (36), a near-identical copy (40, 0.90), strong ones in another genus (33, 0.91). **Whether that prior should bind** was left open; it was kept on both tracks (§2b) and measurement 1b was added, which finds no floor on the animal track either, so it
   changes nothing until measurement 3 exists, because the animal gate needs it. Humans are in the animal track: the 255 mammalian-host queries are the only human-relevant evidence and have no stratum of their own.
4. *Coverage and bit score.* In 6 of the 8 plant strata with an E3 floor, no coverage or bit score floor at the chosen identity adds 0.03 to the lower bound; the other two (strong outside Pezizomycotina, weak another genus)
   gain 0.03 and 0.04 and are in the record, not adopted.
5. *The hold-out is not leaving a species out.* A query of *F. graminearum* finds *F. oxysporum* proteins and the other way round. Whether the floors hold for a genus PHI-base does not hold is not measured: the
   queries are Pezizomycotina only, and the strata for another clade are the nearest reading.

## 2b. Measurement 1b: the same strata against realistic negatives

**Why.** Measurement 1's negatives are PHI-base's tested negatives, so its gold set is 64 % (plant) and 80 % (animal) positive by construction. On the animal track that prior is the only reason no stratum reaches the bar
(a rule that always said "positive" would score 0.80). **It is not relaxed** (`judgement_calls.prior_term`, both tracks): weakening a rule to obtain a result is what this calibration must not do.
The evaluation set is fixed instead, which is what a run's proteins look like: few of them are virulence genes.

**The set.** Positives: measurement 1's (2,463 plant, 471 animal). Negatives: the 38,451 reviewed Swiss-Prot Fungi proteins (release 2026_03, refhits' FASTA checked against its manifest sha256) of Pezizomycotina (14,384), less the
625 that are PHI-base accessions, less the 358 that DIAMOND aligns to any PHI-base protein at >= 95 % identity (measurement 1's leakage control, against the whole set, both host tracks and the proteins of neither): **13,401
negatives, 417 species, 162 genera, 3,801 clusters** (>= 40 % identity and 60 % coverage, from a search of the negatives against themselves). They are weighted so that the positives are `rate` of the proteins
(`judgement_calls.realistic_evaluation.positive_rate`, **0.05**, the generous end of what is curated: PHI-base lists a virulence phenotype for 611 genes of *Magnaporthe oryzae*, 492 of *Fusarium graminearum* and 189 of
*Aspergillus fumigatus*, 2 to 5 % of their genes at their published approximate sizes; the effector review's prior for effectors is about 1 %). The record also gives the choice at 0.01, 0.10, 0.20 and the gold set's own prevalence.
Each negative is searched with the annotator's own options against the track's partition and read in the same strata as a gold query.

**The rule is measurement 1's, nothing is fitted** (`evaluate_realistic_stratum`): the loosest identity floor that calls at least 30 queries in the set drawn at the rate and whose lower bound of the precision reaches
`max(target, rate)` (E3 0.75, E2 0.85), confirmed by a cluster bootstrap over both groups' clusters. The lower bound puts the Wilson lower bound of the share of positives called and the Wilson upper bound of the share of
negatives called in Bayes' formula (each a 97.5 % one-sided bound: conservative, never an estimate). Only the strong and weak classes against the three relations that are not copies are evaluated: a protein outside PHI-base
is untested, not a tested negative, and a protein at >= 95 % identity to a PHI-base protein is that gene (the leakage control removes it). The tracks whose floors 1b chooses are `judgement_calls.realistic_evaluation.decides`
(**animal and plant**; it was animal alone); measurement 1 chooses the strata 1b cannot evaluate (the near-identical hits and the tested negatives).

**Result: no stratum of either track clears the bar at the stated rate.** The best lower bounds are 0.49 to 0.62 on the plant track (strong phenotype: same genus 0.49 at 0.35, another genus 0.49 at 0.85, outside Pezizomycotina
0.62 at 0.70 on 54 positives and 2 negatives called; weak: 0.28, 0.32, 0.51) and 0.22 to 0.34 on the animal track. The animal table is therefore unchanged (no floor), 1b earns the animal track nothing (**no PHI-base
hit supports a call for a human or other animal pathogen**) and the plant homologue floors go too (below; `adopted_floors_table`). The animal track has no PHI-base floor at the prevalence of its own gold set (m1) or of a proteome (1b). At other rates (Wilson-style bound, the record's `alternatives_lower_bound_only`): at 0.10 plant
strong x outside Pezizomycotina earns E3 at identity 0.70; at 0.20 plant strong x another genus earns it at 0.75 to 0.85 and weak x outside Pezizomycotina at 0.65 to 0.70; the animal track earns nothing even at 0.20.

**Table 5. Measurement 1's plant E3 floors read at the stated rate (0.05)** (point precision; lower bound; the same hits read against PHI-base's own tested negatives):

| stratum | m1 floor | positives called of 2,463 | negatives called of 13,401 | precision at 0.05 | lower bound | tested negatives |
|---|---:|---:|---:|---:|---:|---:|
| strong, same genus | 0.30 | 174 | 34 | 0.59 | 0.48 | 0.15 |
| strong, another genus | 0.30 | 620 | 1,403 | 0.11 | 0.10 | 0.13 |
| strong, outside Pezizomycotina | 0.30 | 197 | 202 | 0.22 | 0.18 | 0.16 |
| weak, same genus | 0.55 | 232 | 174 | 0.28 | 0.23 | 0.12 |
| weak, another genus | 0.35 | 1,157 | 3,129 | 0.10 | 0.09 | 0.10 |
| weak, outside Pezizomycotina | 0.60 | 72 | 28 | 0.42 | 0.29 | 0.26 |

**The false-positive load of the plant floors.** Under measurement 1's plant floors **3,742 of the 13,401 negatives (27.9 %) reach E3 or better and 22 (0.16 %) reach E2**; under the animal floors none. That is the share of ordinary
Swiss-Prot Pezizomycotina proteins a `--host-context plant` run would set `supported`: the floors of measurement 1 clear the bar only against the prior of its gold set, where a hit to a weak-phenotype reference is right 0.79 of
the time against a prior of 0.64. The floors that would clear both evaluation sets (`if_both_must_clear` in the record) are the near-identical ones alone (strong: E2 and E3 at 0.95, weak: E3 at 0.95; 1b cannot evaluate them).
**Applied: 1b decides the plant track as well.** The plant floors of measurement 1 are gone from `TOOL_DEFAULTS["bgc_annotate"]["phibase"]["floors"]` for the six strata 1b evaluates; plant keeps only the near-identical floors, which 1b cannot evaluate (strong: E2 and E3 at identity 0.95; weak: E3 at 0.95; the genome's own gene or a copy of it). `adopted_floors_table` is the table and a test fails until the defaults equal it. 1b was run again on 2026-11-06 with `decides: [animal, plant]` (189 s, 3 CPUs, DIAMOND 2.2.8): the record differs from the 2026-11-05 one in its `measured_on` and its `criterion.decides` and in nothing else, which also shows the run reproduces byte for byte; `m1` was run again too, with every number identical (only its date differed, so its record was kept).

**What a `--host-context plant` run reports for a gene with a PHI-base hit, before and after** (the rule is `phibase.level_hint` over the floors; checked on the 8-protein unit fixture, not on a genome):

| the gene's best PHI-base hit | before (measurement 1's floors) | after (measurement 1b) |
|---|---|---|
| a homologue of a strong-phenotype gene (identity 0.30 to 0.94) | `phi_hit` E3 (E2 outside Pezizomycotina from 0.65), the gene `supported` | `phi_hit` E4, the gene a **`candidate`** ("Virulence candidate") |
| a homologue of a weak-phenotype gene (identity 0.35 to 0.94, by relation) | `phi_hit` E3 (E2 outside Pezizomycotina from 0.70), `supported` | `phi_hit` E4, a `candidate` |
| a near-identical hit (identity >= 0.95: the genome's own gene or a copy of it), strong phenotype | E2, `supported` | E2, `supported` (unchanged) |
| a near-identical hit, weak phenotype | E3, `supported` | E3, `supported` (unchanged) |
| a tested negative, or a phenotype that is no virulence phenotype | E4, `tested_negative` / no claim | unchanged |

So under `plant` the share of ordinary Swiss-Prot Pezizomycotina proteins that reach E3 or better falls from 27.9 % (3,742 of 13,401) to 0 for homologues. `supported` is withheld from every homologue; it needs a near-identical hit (or a `virulence_family` at E1-E3, which this change does not touch) and the release gate (measurements 1 and 2 for `plant`). Under `animal`, `both` and `unknown` nothing changes. No gene's role, level, class or EC changes.

**It is a lower bound, and it does not rest on the negatives.** The unlabeled proteins include true virulence genes and many orthologues of PHI-base genes in non-pathogens, so the precision is a lower bound. But read
against PHI-base's own tested negatives at the same rate the same hits give 0.03 to 0.44 for the floors that call 30 positives or more (`tested_negatives` in each stratum). At the gold set's own prevalence the two negative sets
agree in direction and differ by up to 0.20 in precision (the realistic negatives are hit less often than the tested negatives in the same-genus strata); `gold_rate_check` keeps both.

## 3. Measurement 2: EffectorP 3.0 on held-out proteins

**Gold set.** Positives: the **153** Pezizomycotina proteins with an `effector (plant avirulence determinant)` interaction on a plant host (the pack counts 151 over 33 species by another grouping). Negatives: the **1,378** whose plant-host
interactions are all `unaffected pathogenicity` and which have no effector or virulence phenotype (none is within 95 % identity of a positive). EffectorP 3.0 (commit `157a99d54c`, default mode, as `effector_predict` runs it) ran on all 1,531
(9 s for each of two chunks, 1 CPU each; the fungal mode `-f` another 17 s). Its score is what it printed: the higher class probability where it printed a class, else `1 - P(non-effector)`; nothing is computed that EffectorP did not print. **That reconstruction was checked** against EffectorP's own table printed at a call threshold of 0.0 (a copy of `EffectorP.py` with `EFFECTOR_THRESHOLD = 0.0`, upstream's `functions` unchanged, which prints both class probabilities of every protein): on 250 of these proteins, 176 of them under the call threshold, the largest difference is 0.001, the rounding of its table. A driver for the sub-threshold per-class probabilities is therefore not needed to rank by the effector score; the two class probabilities of a protein that EffectorP did not call stay unprinted.

**Training overlap, declared per protein** against EffectorP 3.0's own data (`JanaSperschneider/EffectorP-3.0-Data` at commit `236d5db`, which states no licence: read in scratch, not redistributed): the 174 training
effectors, the 48 validation effectors, and the 19,866 distinct negative training proteins of the tool's source tree. By DIAMOND: `identical_or_near` (>= 95 % identity and >= 0.90 coverage), `homologous` (>= 40 %, >= 0.60),
`none`. Of the 153 effectors **62 are identical or near, 39 homologous and 52 have none**; of the negatives 25, 135 and 1,218. Six proteins are in EffectorP's validation set (5 effectors). The species of the training
proteins are not recorded for all of them, so a species held out is not established; the overlap is by sequence. The per-protein table is in the record (`proteins`).

Accuracy is never reported: with 10 % positives (6 % held out) a classifier that calls nothing is 90 % accurate. MCC, PR-AUC (average precision, whose baseline is the share of positives), the precision at a fixed recall and
the precision projected to a prevalence of 1, 5 and 10 % are.

**Table 4. EffectorP 3.0 by stratum** (negatives: not filtered to the secretome, the pipeline's own regime; "secreted" is a UniProt signal-peptide feature, not FunSuite's secretion class):

| stratum | proteins | effectors | PR-AUC | baseline | MCC at 0.5 | precision at 0.5 | recall at 0.5 | false-positive rate | precision at recall 0.25 / 0.5 / 0.8 | projected precision at prevalence 1 / 5 / 10 % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| all | 1531 | 153 | 0.43 | 0.10 | 0.36 | 0.28 | 0.75 | 0.21 | 0.49 / 0.39 / 0.27 | 0.03 / 0.16 / 0.28 |
| held out not identical or near | 1444 | 91 | 0.22 | 0.06 | 0.25 | 0.17 | 0.65 | 0.21 | 0.29 / 0.20 / 0.16 | 0.03 / 0.14 / 0.26 |
| unseen no homolog | 1270 | 52 | 0.17 | 0.04 | 0.16 | 0.10 | 0.54 | 0.20 | 0.22 / 0.12 / 0.08 | 0.03 / 0.12 / 0.23 |
| identical or near training | 87 | 62 | 0.94 | 0.71 | 0.51 | 0.85 | 0.89 | 0.40 | 1.00 / 0.94 / 0.93 | 0.02 / 0.10 / 0.20 |
| effectorp validation set | 6 | 5 | 0.93 | 0.83 | undefined | 0.83 | 1.00 | 1.00 | 1.00 / 1.00 / 0.83 | 0.01 / 0.05 / 0.10 |
| secreted uniprot signal peptide | 209 | 105 | 0.81 | 0.50 | 0.51 | 0.73 | 0.81 | 0.31 | 0.84 / 0.84 / 0.74 | 0.03 / 0.12 / 0.23 |
| held out and secreted | 141 | 53 | 0.65 | 0.38 | 0.41 | 0.59 | 0.72 | 0.30 | 0.74 / 0.71 / 0.56 | 0.02 / 0.11 / 0.21 |
| not secreted uniprot signal peptide | 1322 | 48 | 0.09 | 0.04 | 0.18 | 0.10 | 0.60 | 0.20 | 0.12 / 0.11 / 0.07 | 0.03 / 0.14 / 0.25 |

**The rule** (`choose_classifier`): the classifier rises from its cap (E4) to E3 from the lowest score that calls the most true positives among the thresholds at which at least 30 held-out proteins are called and the Wilson
lower bound of the precision reaches `max(0.75, prevalence)`. **No threshold does.** On the held-out proteins the best lower bound is 0.20 (score 0.79, 91 proteins called); on the held-out secreted ones, 0.58 (score
0.755, 35 proteins). **The cap stands: `classifier_calibration.effector_prediction.plant` is `{level: E4, min_score: null}`**, recorded as measured. The animal-track constant stays `null`: EffectorP's positive class does not occur there.

**The fungal mode** (`-f`: the cytoplasmic ensemble trained on fungal effectors only) was run on the same proteins and is in the record (`fungal_mode`). It is slightly better on every stratum (held out: PR-AUC 0.25 against 0.22, MCC 0.27 against 0.25, precision 0.20 against 0.17 at recall 0.63 against 0.65; the 62 near-identical effectors 0.96 against 0.94; the secreted held-out 0.67 against 0.65) and the rule gives the same answer: the best lower bound of its precision is 0.23 (score 0.84, 70 proteins), so **the cap stands in both modes**. The annotator keeps the default mode, the one whose false-positive rates the authors state (3 % and 8 %); `-f` is a candidate for the plant track once a measurement can tell the two apart (a difference of 0.03 in PR-AUC on 91 effectors is within what a different sample would do).

**Reading.**

1. EffectorP separates effectors from tested negatives well above chance (PR-AUC 0.22 against 0.06 on the held-out proteins; 0.17 against 0.04 on the 52 effectors with no homologue in its training data) and not well enough to
   be evidence on its own: at its own threshold of 0.5 it calls 340 of 1,444 held-out proteins, 59 of the 91 effectors (recall 0.65) and 281 negatives (false-positive rate 0.21, against the 3 % and 8 % its authors estimate
   on secretomes), a precision of 0.17. At the prevalence of a proteome (about 1 %) the projected precision is 0.03.
2. **The overlap is the biggest effect in the table.** On the 62 effectors identical or near to its training data the PR-AUC is 0.94 and the precision at recall 0.5 is 0.94; a benchmark that did not declare the overlap would
   have reported a PR-AUC of 0.43 for the whole set. PHI-base's effectors are the same few hundred confirmed effectors EffectorP trained on (the review's §4.6).
3. It is a tool for secretomes, and the table shows why: 86 % of the proteins here are not secreted (UniProt records no signal peptide), they hold 48 of the 153 effectors, and for them the PR-AUC is 0.09; on the secreted
   proteins it is 0.81 (0.65 held out, MCC 0.41, precision 0.59 at recall 0.72). The pipeline runs it on every protein and lets the secretion class decide the strength, so the unfiltered regime is the one the
   rule reads; the secreted one is in the record for information and does not reach the bar either.
4. The negatives are tested mutants with no phenotype, not proven non-effectors (an effector with a redundant function is a negative here), which lowers the measured precision; the same limit applies to every classifier
   evaluated on PHI-base.

## 4. Measurement 3: FunVFPred on *A. fumigatus* (run 2026-11-07)

**Gold set.** PHI-base 4.19's *Aspergillus fumigatus* proteins (NCBI species 746128) with an interaction on a mammalian host: **206 proteins, 159 positive** (a virulence phenotype: loss of pathogenicity, reduced or increased virulence) and **47 tested negative**
(all their interactions `unaffected pathogenicity`); 292 mammalian-host interactions, 208 of them positive (the earlier figures "208" and "84" are interactions, not proteins; §5). Prevalence 0.772. `m3 --list-gold` writes the 138,852 residues that were scored.

**Run.** `funsuite funvfpred --fasta gold.faa --training-overlap all --cpus 3` (the retrained forest, sha256 `55624b288a90...`, MIT, the one a pipeline run answers with; FunVFPred at commit `1909ded`, UniRep, the pinned
files of `third_party/funvfpred`): 206 proteins scored, none skipped, 512 s of driver time at 3 CPUs. The authors' unlicensed `rf_model.joblib` was not scored. The scores are multiples of 0.01 (100 trees), so the table is lossless; the forest calls
**Virulent** when P(virulent) > 0.5, strictly (123 of the 206; the 5 proteins at exactly 0.50 are Non-Virulent), and the report is evaluated at that call.

**Training overlap, declared per protein** against the authors' 1,232-protein *Candida* set (the 862 the forests were fitted on and the 370 they held out; `--training-overlap all`, the careful side): **0 identical or near** (>= 95 % identity, >= 90 % coverage of both), **41 homologous**
(>= 40 %, >= 60 %: 29 positive and 12 negative), **165 none** (130 and 35). The best hit of each protein, with its part of the authors' split, is in the record. No protein is dropped, so the held-out stratum the rule reads is all 206.

**Table 6. FunVFPred on the gold set** (`call` = the forest's own, P(virulent) > 0.5; the precision's interval is Wilson 95 %; accuracy is never reported):

| stratum | proteins | positives | PR-AUC (baseline) | ROC-AUC | MCC at the call | precision at the call | recall | false-positive rate | precision at recall 0.25 / 0.5 / 0.8 | projected precision at prevalence 1 / 5 / 10 % |
|---|---:|---:|---|---:|---:|---|---:|---:|---|---|
| all = held out (none identical or near) | 206 | 159 | 0.797 (0.772) | 0.54 | 0.07 | 0.797 [0.717, 0.858] | 0.62 | 0.53 | 0.81 / 0.81 / 0.80 | 0.01 / 0.06 / 0.11 |
| unseen: no homologue in the training set | 165 | 130 | 0.801 (0.788) | 0.52 | 0.05 | 0.804 [0.714, 0.871] | 0.60 | 0.54 | 0.81 / 0.81 / 0.80 | 0.01 / 0.06 / 0.11 |
| homologous to a training protein | 41 | 29 | 0.767 (0.707) | 0.62 | 0.18 | 0.769 [0.580, 0.890] | 0.69 | 0.50 | 0.83 / 0.83 / 0.76 | 0.01 / 0.07 / 0.13 |
| identical or near a training protein | 0 | 0 | - | - | - | - | - | - | - | - |

**The rule** (`choose_classifier`, cap E5, raised level E3, as measurement 2): the classifier rises from E5 to E3 from the lowest score at which at least 30 held-out proteins are called and the Wilson lower bound of the precision reaches `max(0.75, prevalence)`;
the prevalence of this set is 0.772, so the bar is 0.772. **No threshold does.** The best lower bound is 0.734 (score 0.52, 118 proteins called, precision 0.814). It does not rest on the prior term: against the 0.75 target alone the best lower bound is the same 0.734, still under it.
**The cap stands: `classifier_calibration.virulence_prediction.animal` is `{level: E5, min_score: null}`**, recorded as measured (the plant constant stays `null`: FunVFPred is the animal-track classifier).

**Reading.**

1. On PHI-base's tested negatives FunVFPred has **no measurable skill**: PR-AUC 0.797 against a baseline of 0.772, ROC-AUC 0.54 (0.5 is chance), MCC 0.07 at its own call. It calls 98 of the 159 virulence genes (recall 0.62) and also **25 of the 47 tested negatives (false-positive rate 0.53)**; a rule
   that called every protein virulent would be right 0.772 of the time, against its 0.797. At the prevalence of a proteome (1 %) the projected precision of its call is 0.012: a call is a candidate and nothing more.
2. **The paper's own *A. fumigatus* evaluation does not transfer to this set.** The paper (Table 5, the same forest) reports an AUC-ROC of 0.81 and an MCC of 0.38 on 73 virulent and 73 non-virulent *A. fumigatus* proteins; here the ROC-AUC is 0.54 and the MCC 0.07. The sets differ: this one's negatives are
   PHI-base's tested negatives (genes deleted in a mammalian-host model without effect, the same limit as measurement 2: a virulence factor with a redundant function is a negative here), and the paper's 73 + 73 proteins are not in the installed material, so the difference between 0.81 and 0.54 is
   not explained here and the paper's evaluation was not reproduced.
3. **The training overlap is not what limits it.** No protein is identical or near to a training protein, and the 41 homologous ones score slightly better (ROC-AUC 0.62 on 29 positives and 12 negatives, an interval much wider than the difference); the unseen 165 are at chance (0.52). Unlike measurement 2 (62 of 153 effectors identical or near, PR-AUC 0.94
   against 0.22), the declared overlap here moves nothing.
4. **The realistic-negative evaluation of 1b was not run** for this classifier (it is not asked for): the cap stands on the gold set, and drawing the negatives from proteins outside PHI-base can only lower the precision. The 206 proteins are one species and include paralogues, so the intervals are Wilson intervals on proteins, not on independent families.

**What changes in a run.** With measurements 1, 1b, 2 and 3 recorded, `policies.P19.release_gate.supported_requires` is met for every host context (plant: 1 and 2; animal: 1 and 3; both and unknown: 1, 2 and 3). The effects, from the shipped rule (`tests/test_virulence_calibration.py`):

| `--host-context` | before (policies 1.42.0) | now (1.44.0) |
|---|---|---|
| `plant` | `supported` can be set | unchanged |
| `animal` | the gate is closed: a gene that would be supported is a `candidate` that names measurement 3 | the gate is **open**: `supported` is reachable |
| `both`, `unknown` (the default) | closed (they need 1, 2 and 3) | **open** |

What `supported` can rest on is unchanged, because it needs a **non-classifier** row at E1-E3 (P19; a classifier row, FunVFPred's included, is never `supported`, whatever its level): a `virulence_family` row (E3 `virulence_associated`, E2 or E3 `effector_specific`) or a `phi_hit` at E2-E3. On the animal partition of PHI-base
**no `phi_hit` reaches E3** (measurements 1 and 1b found no floor; the animal near-identical stratum has 7 strong and 40 weak queries), so **under `--host-context animal` only a curated virulence family can make a gene `supported`**; under `both` and `unknown` the plant partition is searched too and a near-identical PHI-base hit
(identity >= 0.95) can. FunVFPred's row stays `virulence_prediction` at **E5**, a `candidate`, in `never_informs_level`: **no classifier rises and no gene's role, level, class or EC changes.** The gate is a requirement that the measurement exists, as for measurement 2 (EffectorP's also found no skill and opened the plant gate); that it opens
the default host is the design of the `unknown_host` call (`judgement_calls.unknown_host`: every measurement any host needs). If the maintainers want `unknown` to stay closed until a classifier measures better, the lever is `supported_requires.unknown`.

## 4b. Measurements 4 and 5 (the harness)

* **4, the secretome recall penalty.** `m4 --tree` (repeated for each genome) reads the BGC Annotate tree of each benchmark genome annotated over every gene: the PHI-base reference proteins the genome holds are its genes with a positive `phi_hit` at
  identity >= 0.95 and coverage >= 0.90 (the gene is the reference or a copy of it), and the penalty is the share whose secretion class is not `classical`; a gene with no class is not assessed. **It is reported by stratum**: all the
  reference proteins, the **effector-labelled** ones (a positive claim of PHI-base's `effector (plant avirulence determinant)` phenotype) and the others, for each genome and pooled by host context, and a stratum with fewer than 30
  assessed proteins prints `not assessed at this depth` (the minimum-n rule: one number for every stage), never a rate or an interval. **The literature value, 8 to 16 % (Jones et al. 2021, doi:10.1038/s41598-021-99363-0), is the share of confirmed effectors that
  signal-peptide prediction misses, so it compares with the effector-labelled stratum alone**; the other reference proteins (kinases, transporters, transcription factors whose deletion reduced virulence) are not expected to be secreted, and their
  share failing the gate says nothing about that value. Measured on 2026-12-03 (the proteomes of the six campaign genomes searched against PHI-base 4.19 with the annotator's own options): 801 reference proteins, 3 of them
  effector-labelled (*F. graminearum* 2, *B. cinerea* 1), so the effector stratum is `not assessed at this depth` on these genomes, in each and pooled (`calibration_campaign.md` section 2 has the table). The measurement needs SignalP 6 (a member of the
  InterProScan run), DeepLoc 2.1 (the GPI-anchor proxy) and a transmembrane source, DeepTMHMM2 or Phobius (a protein is `classical` only when its topology was assessed): a tree where one did not run, or where no gene is `classical`, is refused naming the tool
  (the Linux host's first batch ran without a transmembrane source: every secreted protein would have counted as failing). Measurement 4 must exist before the secretion gate may lower any level
  (`secretion_lowering_requires`).
* **4, the effector population (a protein set beside the genome strata).** The six campaign genomes hold three effector-labelled proteins, so the stratum the literature value is about cannot be measured on them. The population the value is about is PHI-base's own
  fungal effector proteins, which `m4-carrier` builds from the installed PHI-base (no download) and `m4 --population` reads back after they have been run through the same gate. **The population** (PHI-base 4.19): the 1,013 proteins with a positive claim of
  `effector (plant avirulence determinant)` are 532 bacterial, 120 oomycete, 24 of other eukaryotes, 1 of an unresolved pathogen, 3 whose claims name pathogens of a fungal group and of another (`mixed`: N1JJ94, Q2A0P1 and Q888W0; which kingdom the sequence is from cannot be read from the
  claims, so they are left out and counted), and **333 fungal** (every claim by a fungus: 162 with a claim by a Pezizomycotina pathogen, 171 by other fungi only). A bacterial type III effector has no signal peptide by biology and is no part of the
  population. **One item a distinct sequence:** the 333 accessions are 331 sequences, and none holds a residue the carrier cannot write (a protein that did is left out and counted, with the reason, in the manifest). **By lineage** (the claimants' NCBI class): 154 Ustilaginomycetes
  (*Ustilago maydis* 79, *Sporisorium reilianum* 74, *S. scitamineum* 1), 102 Sordariomycetes, 38 Dothideomycetes, 15 Leotiomycetes, 15 Pucciniomycetes, 7 Eurotiomycetes, 3 Agaricomycetes, 1 Chytridiomycete (4 proteins have claimants of two classes and count in both); **Pezizomycotina is its own scope: 160 distinct sequences from 33 species.**
  **Redundancy** (DIAMOND all against all with the PHI-base annotator's sensitivity and e-value, every target kept; a pair joins at the identity and the smaller of the two coverages given, single linkage): the 331 sequences are **320 clusters at 95 % identity and 90 % coverage** (alleles and copies: 312 alone, the largest of 5)
  and **287 at 40 % and 60 %**, the clusters the rest of the calibration treats as one observation (260 alone, the largest of 6); the 160 Pezizomycotina sequences are 150 and 129. So the set is little redundant: 19 of the 331 sequences (6 %) have a near-identical partner, and 71 (21 %) are in a family of two or more.
  **Both ways are reported and the clusters are the primary**: a rate counted on every distinct sequence gives each member of a family a vote of its own and narrows the interval of a rate that fewer independent items support; a cluster is one item, failing by the share of its members that fail (`mixed_clusters` counts those whose members differ),
  and it is the unit whose count must reach 30. **The 30-item rule holds each view of each scope**: the 331 sequences or 287 clusters (fungi) and the 160 or 129 (Pezizomycotina) reach it when every protein is assessed; a view under it prints `not assessed at this depth`.
  **What the number can and cannot support.** It is a protein set, not the proteins of a genome, so it is **never the per-genome penalty** (the genomes hold three such proteins). It is what PHI-base curated, which favours studied pathogens and proteins whose deletion or expression gave a phenotype: it is not a random sample of fungal
  proteins, nearly half of it (154 of 331) is the proteins of two smut fungi (*U. maydis* and *S. reilianum*). **The primary is the fungal scope, by clusters**, because a genome run accepts any fungus and is not restricted to one clade; the Pezizomycotina scope (160 sequences, 129 clusters) is reported beside it, and it is the one to read against measurements 1 and 2, whose own gold sets are Pezizomycotina. The number measures whether the pipeline's secretion gate would drop known fungal effectors, on proteins the gate was never tuned on; it does not lower or raise any level,
  and whether the secretion gate may lower a level is a separate decision, which this number informs and does not make. **If the rate is outside 8 to 16 %**, a reason to check (not a conclusion): the literature value is signal-peptide prediction alone, and the gate also reads a GPI-anchor proxy (DeepLoc 2.1's lipid anchor on a protein with a signal peptide), a transmembrane helix after the signal peptide and an ER-retention signal, and it needs a transmembrane source to have run (`topology_not_assessed`
  when none answered); the `by_secretion_class` counts of each view say which of these takes the proteins that fail, and a protein SignalP 6 does not call is `not_secreted` or `deeploc_extracellular_only`. **The run** is a host's, with SignalP 6, DeepLoc 2.1 and DeepTMHMM2: `docs/benchmarks/calibration_campaign.md` section 2 has the commands, the host, the cost (scaled from the measured per-protein figures, not run here) and what to copy back. The unit tests build the carrier from
  synthetic references, show that a consolidation with `--every-gene` and BGC Annotate put every protein in the scope, and read a synthetic tree; the genome strata read with and without the population are identical, and a tree made from another carrier (its report records another number of sequences or base pairs) or holding other genes is refused. No record is written without a run: measurement 4's record does not exist.
* **5, the false-positive load.** `m5 --tree` (repeated) counts the genes whose virulence block holds `supported` or `candidate` per megabase, by association and level, for each genome (the length is the one the tree's report records, `metadata.scope.every_gene.length_bp`,
  or `--genome-length-bp` for one tree) and pooled as a length-weighted rate; a gene two BGCs list is one gene. **Trees of different host contexts are never pooled**: a gene's association depends on the host context (`both` pools plant and animal and cannot be read per track), so the
  campaign annotates each genome under `both`, `animal`, `plant` and `unknown` and the record states the load under each.

The functions (`secretome_penalty`, `secretome_by_stratum`, `candidates_per_megabase`, `pool_candidates`, `evaluate_scores`) and the two commands are tested on small synthetic tables and trees (either layout, several trees, the refusals).
`m5` was run on the readings of a real tree (an 84 kb cut of *A. fumigatus* chromosome 6, 27 genes annotated under the four host contexts by the campaign runner's steps, `calibration_campaign.md` section 9), where the load differed by context
(23 candidates under `both`, 16 `animal`, 14 `plant`, 11 `unknown`); `m4` refused the same tree, which has no InterProScan run and so no SignalP, DeepLoc or transmembrane source. No result of measurements 3 to 5 beyond measurement 3's is recorded.

## 5. Corrections to the earlier numbers

| earlier figure | measured here |
|---|---|
| 151 effector proteins over 33 species (24,122 records, 8,643 Pezizomycotina interactions) | 153 proteins with an effector interaction on a plant host, in the sequences of the plant partition |
| 372 mammalian-host interactions over 258 proteins | 258 proteins; 255 have a virulence-relevant label (208 positive, 47 negative) |
| *A. fumigatus* 208 positives and 67 tested negatives | 206 proteins: 159 positive, 47 negative (208 and 84 are interactions) |

## 6. Limits and what is open

* The queries are Pezizomycotina; a genome from another clade is read with the nearest stratum, unmeasured.
* The gold labels are PHI-base's, which reflect what was published: the prevalence of the positive class is high, and the bar includes it. The prevalence term is kept on both tracks (§2b) and measurement 1b, which draws realistic negatives, found no floor on the animal track either.
* A same-species hit (the genome's own gene in PHI-base) is the near-identical stratum on the plant track and has no animal floor (7 strong, 40 weak queries); the replication in the animal track is too small to say.
* The E2 and E3 targets (0.85 and 0.75), the prior term, the realistic rate and the undeclared host are data with a reason each (`policies.P19.release_gate.judgement_calls`; each is a judgement call that the maintainers may overturn): edit the data and re-run `m1` and `m1b`. The 30-query minimum and the 0.03 gain are constants of `virulence_calibration.py`.
* EffectorP's overlap is by sequence, not by species; EffectorP's own validation set has 6 proteins in PHI-base.
* Measurements 4 and 5 are not run (their commands, the genome-wide annotation they read and the campaign runner's `--genome-wide` steps are built; the runs are one genome after another on a Linux host with SignalP 6, DeepLoc 2.1 and DeepTMHMM2, `calibration_campaign.md` section 2); until 4 exists the secretion gate lowers no level (`secretion_lowering_requires`). The six genomes hold three effector-labelled PHI-base reference proteins, so measurement 4 states no rate for the stratum the literature value is about on them; the effector population of §4b (331 fungal sequences, 160 of them Pezizomycotina) is built and counted and its annotation is a host's run that has not been made.
* Measurement 3's gold set is one species (206 proteins, mammalian hosts) and its negatives are tested mutants; the paper's own *A. fumigatus* set is not reproduced (§4). A calibration on another Pezizomycotina species or on human-pathogen families would need proteins this asset does not hold.
