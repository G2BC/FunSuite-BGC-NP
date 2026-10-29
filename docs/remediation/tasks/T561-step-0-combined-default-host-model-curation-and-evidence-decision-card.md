# T561 · Step 0 combined default: host-model input and curation rules, rescue rule, OrthoDB provisioning, MetaEuk's role, EVM weights (decision card)

**Status:** todo (decided 2026-10-29: N1 = runtime NCBI retrieval + related-species route; N2, N4–N9 = A; N3 relaxed; N10 revised by the user, rule in T568 S4)

**Feature:** Step 0 · Gene Prediction · gene prediction pack 2026-10-29 (revision of 2026-10-29) · blocks T559, T562–T566

This is a decision card. Nothing in it is decided until the user answers. The orchestrator records the answer in a `## Decided`
section of this file (date, the user's words, the option per item), sets the `**Status:**` line to `todo (decided <date>: …)` and
adds the board decision to `docs/remediation/README.md`. A decision card changes no code.

## Decided (the user, 2026-10-29)

The user's words, per item:

- **N1:** "fetched from NCBI host genome, most reliable. When no host genome is available, Each starship could be blasted
  to find ortholog genes in closely related species." On the Starbase export: "don't need. genbank during runtime".
  - Step 0 retrieves the host-genome models from NCBI **at run time** (T564). The Starbase card EXP-02 is withdrawn.
  - This is an explicit exception, decided by the user, to the board rule "no download or configuration at run time".
    Every fetch is cached and recorded, and a failure is loud.
  - With no annotated host genome, Step 0 searches the Starship against closely related species and projects their
    orthologous genes (T566; details N8, N9).
  - A user-supplied `--host-models` file stays available as an override (for example, offline).
- **N2 = A** ("RefSeq outranks GenBank: ok").
- **N3, relaxed:** "to strict this rule. Sometimes one predictor is sufficient. if not overlap with other predictions, one
  predictor is sufficient to keep."
  - A model from a single predictor that overlaps no other prediction is kept, flagged `single_source`.
  - Where candidates overlap, the rule of N3 A chooses among them: 2 predictors agreeing, or intact protein support, then
    the tie rules.
- **N4 = A** ("ok"; the OrthoDB partition is built "on setup").
- **N5 = A** ("ok").
- **N6 = A** ("ok"). These weights apply when EVM is the combiner (N7).

The user also reinstated TSEBRA ("I think is a good combiner, maybe better than evidencemodeler"). Its missing licence
file "is not a problem right now", so it is recorded in the pre-release licence review, not treated as a blocker. Which
combiner is the default is N7.

## Why this card exists

The user's answers to T543 and T545 (2026-10-29) make the combination of all predictors the default, add OrthoDB v13.0
Pezizomycotina evidence through MetaEuk and miniprot, and bring host-genome gene models into Step 0. Host models are to
retrieve missed genes and correct wrong predictions, while host annotations are themselves sometimes wrong. This card
fixes the rules that those answers leave open. With benchmark v2 removed, the rules cannot be tuned on a measurement:
every threshold below is a `TOOL_DEFAULTS["gene_prediction"]` value, and the report names it.

The strategy `combined` runs in this order:

1. guard (T546);
2. the five predictors, one after the other (T549, T550, T555–T557);
3. MetaEuk over the full evidence, then miniprot over the light set and the proteins that MetaEuk selected (T558, T562,
   T563);
4. EVM consensus (T559);
5. host-model curation, when host models are given (T564, T565);
6. rescue in loci that are still empty (T559);
7. the intact-model gate and locus tags (T551).

## Evidence

**Host models available to Starbase Starships** (Claude Science host survey, 2026-10-25/29; Starbase 0.4.0-pre):

- open-access annotated hosts carry **1,452 Starships in 675 coordinate-placed loci**:
  - RefSeq T1, 78 Starships;
  - GenBank submitter annotation T2–T4, 21 + 862 + 457;
  - JGI annotation deposited in GenBank J1, 34;
- 152 more are on MycoCosm-only annotations behind a login (J2), and 1,937 are on hosts with no annotation.

**Who made the host models.**

- Of the 55 truth-v3 reference assemblies, 43 carry submitter models propagated into RefSeq by NCBI's Eukaryotic
  Annotation Propagation Pipeline, and 12 carry GCA submitter annotation. None has an NCBI de novo annotation.
- Among GenBank hosts, 251 annotations come from funannotate (229 of them v1.5.2, all from one provider), 7 from
  BRAKER + CodingQuarry, and 191 state no method. Only 9 GenBank hosts show RNA evidence.

**Host models are sometimes wrong** (truth v3, computed 2026-10-29).

- Of 2,133 representative protein-coding host models lifted to Starships, away from Starship ends and alignment indels,
  **94 (4.4%) are incomplete in the host annotation itself** (no ATG start, no stop, or a length not divisible by 3).
- By source: RefSeq 68 of 1,720 (3.95%); GenBank 26 of 413 (6.3%). None has an internal stop.
- Wrong introns are not visible in this count.

**The lift procedure** (truth v3, 2026-10-26).

- minimap2 2.31 `-x asm5 -c --eqx --cs -N 50 --secondary=yes` on the current assembly version.
- The placement is accepted at a full-length identity of at least 0.99.
- Models are moved by offset. Clipped ends are flagged. 23 genes that cross alignment indels are flagged, and the CDS phase was
  recomputed in 24 of their CDS features.
- 16,852 lifted exon/CDS features are identical between host and Starship, and 16 carry substitutions.

**Predictors complement each other** (benchmark v1, 1,999 gene-level genes; a gene counts as found on any CDS overlap):

- 1,851 genes (92.6%) were found by at least two of the five predictors, 66 (3.3%) by exactly one, and 82 (4.1%) by none;
- the sole finders were geneML 34, Helixer 19, Vipsania 11, Tiberius 2 and ANNEVO 0;
- gene-level precision against the host models: Tiberius 0.394, ANNEVO 0.391, Vipsania 0.340, geneML 0.312,
  Helixer 0.191;
- 50 of the 55 hosts are in at least one predictor's training or validation data.

**Protein evidence costs** (homology pilot, 2026-10-26; 8.19 Mb of Starships).

- miniprot (permissive) with 200,637 proteins: 496 s wall, 2,164 CPU-s, 3.2 GB RSS. MetaEuk on the same input: 33.8 s wall,
  185 CPU-s.
- Linear extrapolation to the full partition of 16,547,483 proteins (unverified): miniprot 11.4 h, MetaEuk 0.78 h.
- Per single Starship: not measured.

**The OrthoDB v13.0 partition** (built by Claude Science, 2026-10-25).

- Built from `odb13v0_aa_fasta.gz`: 39,201,798,719 bytes, md5 `845271a4638ac3ca784c568af19a8e21`.
- Pezizomycotina (taxid 147538) is not an OrthoDB v13 level, so 1,425 organisms were selected by current NCBI lineage.
- Output: 16,547,483 proteins, 8,269,117,541 bytes, md5 `b5c7a3ed8ab185401e76dc6c11089494`, headers verbatim.
- OrthoDB data are CC-BY-4.0.

**Board rule:** no download or configuration at run time; `funsuite setup` does all of it.

**Earlier user decision** (2026-10-25): MIBiG protein evidence for gene prediction is filtered to Ascomycota entries; the
Swiss-Prot Fungi set is unchanged.

## Options (as offered; the Decided section above records the answers)

**N1 · How host models reach Step 0.**

- **A (recommended): an optional evidence file per sample.**
  - A GFF3 in the sequence's own coordinates (seqid = the record id), with a provenance sidecar: assembly accession, RefSeq
    or GenBank, annotation provider, method and date, placement identity and lift method.
  - It is given by `--host-models FILE` or the sample sheet's `host_models` column, never found in the sample folder, so
    T542 D3 stands.
  - Starbase writes it for every Starship on an open-access annotated host (new Starbase card EXP-02, by the truth-v3 lift).
    Any user can supply their own; without provenance, its source tier is `user_supplied`.
- B: FunSuite fetches the host annotation from NCBI at run time, from an accession and coordinates. This breaks the board
  rule of no download at run time, and FunSuite does not know where a Starship sits in its host.

**N2 · Curation rules.**

- **A (recommended), `method: funsuite-heuristic:host-curation`:**
  1. **Gate first.** Host models pass the same intact gate (T544). A failure is a `host_model_defect`, with its reason. It
     is never adopted, the predicted model stays, and it is listed in `host_model_defects.tsv`.
  2. **Retrieval.** An intact host model at a locus and strand where the consensus has no model is adopted
     (`curation=host_recovered`).
  3. **Correction.** An intact host model and a predicted model may overlap on the same strand with a different CDS
     structure.
     - The host model then replaces the prediction (`curation=host_corrected`), unless the protein evidence favours the
       prediction.
     - "Favours" means more intact miniprot alignments match the prediction's intron chain exactly than match the host
       model's.
     - In that case the prediction stays, flagged `host_model_conflict` and listed in `host_model_conflicts.tsv` as a
       possible host annotation error.
     - Agreement between predictors does not count against a host model: the predictors share training data, and 50 of 55
       truth hosts are in it.
  4. **Source order** when host annotations overlap: RefSeq (GCF) > GenBank (GCA) > `user_supplied`.
  5. **Records.** Every action is recorded per gene (`curation`, `host_source`, evidence counts) and summarised in the
     report.
- B: an intact host model always wins, with no evidence check.
- C: host models only as one weighted track in EVM, with no explicit rules.

**N3 · Candidates found by a single source** (after EVM and host curation).

- **A (recommended), `method: funsuite-heuristic:supported-rescue`:** a candidate in a locus and strand that is still empty
  is adopted in either of two cases:
  - at least 2 predictors agree on it (same strand, reciprocal CDS overlap ≥ 0.5);
  - an intact miniprot alignment supports it, covering ≥ 0.8 of the reference protein.

  Other candidates are listed in `unsupported_candidates.tsv`, not annotated. The values 0.5 and 0.8 are judgements. The 66
  single-finder genes of benchmark v1 (3.3%) are kept under this rule only with protein or host-model support.
- B: adopt every candidate of the union. This gives the most recall; the precision is unmeasured (geneML alone has gene
  precision 0.312).

**N4 · Provisioning the OrthoDB v13.0 Pezizomycotina partition.**

- **A (recommended):** `funsuite setup` builds the partition (T562).
  - It downloads the official v13.0 files (39.2 GB) and selects records with a **pinned organism list**: the 1,425 OrthoDB
    organism ids of Claude Science's build, committed as a small data file.
  - It verifies the result (16,547,483 proteins, md5 `b5c7a3ed…`) and keeps the 8.27 GB partition.
  - Alternatively, `--from-file PATH` registers an existing partition when its md5 matches, with no download.
- B: the project publishes the partition (CC-BY-4.0 allows it, with attribution), and setup downloads the 8.27 GB file.
- C: setup re-selects organisms from the NCBI taxonomy each time. The partition would then drift with NCBI.

**N5 · MetaEuk's role.**

- **A (recommended):**
  - MetaEuk 7 runs at its default settings, never `--min-intron 1`, against the full evidence (light set + partition) per
    sequence;
  - its hits select the OrthoDB proteins that miniprot aligns (the light set is aligned in full);
  - its predictions enter EVM as a protein-evidence track;
  - MetaEuk never calls lesions, and its models are never written directly.
- B: MetaEuk models also as a gene track of their own (through the gate).
- C: miniprot alone on the full partition (≈ 11.4 h per 8.19 Mb, extrapolated).

**N6 · EVM weights without benchmark v2.**

- **A (recommended):** ab initio weights proportional to the gene-level precision measured in benchmark v1 (Tiberius 0.394,
  ANNEVO 0.391, Vipsania 0.340, geneML 0.312, Helixer 0.191). The protein-evidence tracks (miniprot intact, MetaEuk) take
  the highest ab initio weight. This is a judgement anchored on a measurement; its effect is unmeasured.
- B: equal weights. Benchmark v1 measured these without evidence: no gain in missed genes over geneML alone.

## Follow-up items N7–N10 (from the answers of 2026-10-29; decided later the same day)

**Diagnostic behind N8 and N9** (Claude Science, 2026-10-29; the user asked how to reduce the 82 genes that every
predictor missed):

- **The genes.** Median protein length 86 aa (found genes: 312.5 aa). 57% are shorter than 100 aa, and 97.6% are annotated
  as hypothetical or uncharacterized.
- **Homologs** (DIAMOND 2.2.8 `--sensitive` against the OrthoDB v13.0 partition, query coverage ≥ 0.5): 42 of the 82
  (51.2%) have a homolog in another Pezizomycotina species, and 26 (31.7%) in another genus.
- **Projection.** miniprot 0.18 projected the top five homologs from other species.
  - It gave an intact model overlapping 23 of the 82 genes: 21 with coverage ≥ 0.5, 10 with the correct intron chain, 6
    exact.
  - On the predictors' own criterion (any CDS overlap), the genes missed would fall from 82 (4.1%) to 59 (3.0%), or to
    75 (3.8%) with other genera only.
- **No outside homolog.** 40 of the 82 have none, and only the host annotation supports them.
- **Caveat.** Homologs were selected with the known protein, so these rates are optimistic.
- **Where the closest proteome sits** in the local partition, for the 4,673 Starships: the same assembly for 3.2%, the
  same species for 75.5%, and the same genus for 20.7%.

**N7 · The default combiner.** *Decided 2026-10-29: "ok" (option A).*

- **A (recommended, following the user's view):** TSEBRA v1.1.2.5 is the consensus step of `combined`.
  - Its inputs are the five predictors' gene sets, plus intron, start and stop hints from intact miniprot alignments.
  - EVM 2.1.0 (with the N6 weights) stays available as the strategy `combined_evm`.
  - Neither has been compared on Starships.
- B: EVM default, TSEBRA as the alternative.

**N8 · Where the closely related species come from** (no annotated host genome). *Decided 2026-10-29: "ok" (option A).*

- **A (recommended):** the local OrthoDB partition first, ordered by closeness to the host (same species, then same genus,
  then the rest). For 99.4% of Starbase Starships it already holds a proteome of the same genus or closer.
  - Only when it holds nothing from the host's genus does Step 0 fetch, at run time, the protein sets of the nearest
    annotated NCBI assemblies (same genus, then family; RefSeq first; at most 3).
  - The search is MetaEuk, as decided in N5. "Blasted" is read as a protein homology search; DIAMOND or BLAST are not added.
- B: always fetch the nearest annotated NCBI assemblies at run time (the newest annotations), in addition to OrthoDB.
- C: remote BLAST on NCBI's servers. Slow, rate-limited and not reproducible.

**N9 · Projected models as genes.** *Decided 2026-10-29: "ok" (option A).*

- **A (recommended):** an intact projected model (passing the gate) in a locus where no other model remains after
  curation and rescue is adopted as `homology_projected`. It carries the projecting protein's accession and organism, and
  the closest relative wins a tie.
  - This applies in every run, including runs with host models, where it adds genes that the host annotation lacks.
  - In the diagnostic it reaches 23 of the 82 missed genes.
- B: only when no host models exist.
- C: projections stay evidence only, never genes.

**N10 · A Pfam domain lookup on the DNA** (the user's proposal of 2026-10-29: "a look up for conserved domains (pfam)
directly on the dna sequence"). *Decided 2026-10-29, revising option A: "domains that are not transposons fragments like
the captain domain must be written as genes. possible other domains also." The rule is T568 S4, implemented in T567 and
T570.* *Superseded later on 2026-10-29 by T568 S4 ("don't do it") and S7: no gene is made from a domain; Pfam domains of
starfish's families in empty loci are registered as uncurated features.*

*Diagnostic* (Pfam-A 38.2, pyhmmer 0.12.3, gathering thresholds; six-frame stop-to-stop segments ≥ 30 aa of the 103
representative Starships):

- 4 of the 82 missed genes carry a Pfam domain (DUF3435, DUF7770, Myb_DNA-bind_6, Pkinase_fungal), and the DNA scan finds
  all 4. 3 of them are not reached by projection.
- Projection plus Pfam reach 26 of the 82, so the residual falls from 82 (4.1%) to 56 (2.8%).
- For the genes that were found, the DNA scan detects a domain almost as often as the protein scan (46.5% vs 48.0%).
- The scan also finds 713 domain loci outside any host CDS, on 93 of the 103 Starships. They are mostly transposon and
  recombinase families (DDE_1, RVT_1, HTH_Tnp_Tc5, RNase_H), including 29 loci of the captain-type DUF3435.

The options:

- **A (recommended):** every run scans the guarded sequence (T567).
  - **(i) Support.** A candidate that would otherwise be dropped is adopted when it carries a same-frame Pfam domain: a
    loser of the rescue, or a projected model that overlaps nothing.
  - **(ii) Report.** Domain loci with no kept model go to `domain_only_loci.tsv` and a `domain_loci.gff3` track (family,
    frame, coordinates, a mobile-element class), never as genes.
- B: also build a single-exon gene model from a domain-only locus (the first ATG upstream of the domain inside its
  stop-to-stop segment) as `domain_orf`. This adds up to 713 models per 103 Starships, mostly mobile-element fragments.
- C: no Pfam step in Step 0 (Step 2 annotates domains on the final proteins anyway).

## Task (after the answers)

1. Write `## Decided`.
2. T559 (combiner, rescue), T562 (evidence sets), T563 (MetaEuk), T564 (runtime host retrieval), T565 (curation), T566
   (related-species projection) and T567 (Pfam lookup) follow; T568–T570 (starfish families, uncurated family domains)
   follow from N10. The Starbase card EXP-02 is withdrawn.
