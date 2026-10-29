# Gene prediction pack 2026-10-29 — Step 0 · Gene Prediction (new, opt-in)

Written by Claude Science on 2026-10-29 against `main` `c780294c`. It was revised twice the same day after the user's
decisions, and **checked against `main` `1797e4c6` (2026-10-29 19:18)**. It draws on:

- the user's decisions (below);
- the Starship gene-predictor benchmark v1 (2026-10-26);
- the homology pilot, the OrthoDB v13.0 partition build and the predictor installation record (2026-10-25/26);
- the host-annotation survey of Starbase 0.4.0-pre;
- the missed-gene diagnostic of 2026-10-29 (homology, projection and Pfam; see *Measurements*);
- FunSuite's code and docs, read only.

**28 cards: 6 decision cards and 22 task cards.**

- **Decision cards:** T542–T545 decided; T561 decided (N10 as revised by the user); T568 decided.
- **Task cards:** T546–T559, T562–T567, T569 and T570.
- **Withdrawn:** T560 (the default switch after benchmark v2). The Starbase card EXP-02 is withdrawn too: host models now
  come from NCBI at run time.
- **Numbering.** `main` moved on while the pack was written: cards T533–T541 and board decisions 62–64 are now taken. The
  pack was therefore renumbered once (table at the end), and the Step 0 decision is proposed as board decision 65. The
  numbers stay provisional; the orchestrator renumbers any that is taken at import.

**Placement:** for the user. Step 0 is opt-in, so it changes no default run.

- `main` `1797e4c6` adds only T473 (split BGC parts) since `64d8d4a3`; no card number or board decision of this pack is
  taken. On `main` `64d8d4a3`, `cli.py`, `setup_tools.py`, `setup_envs.py`, `defaults.py`, `consolidation/models.py`,
  `workflow/Snakefile` and `workflow/rules/common.smk` changed since `c780294c` (28 commits). Each card must re-read its
  files at the current `main`.
- The spec draft `gene_prediction_spec_draft.md` becomes `docs/gene_prediction.md` in T546.
- The folder `data/` holds the OrthoDB organism list for T562 and T566.

## Decisions (the user, 2026-10-29; proposed as board decision 65)

| | Decision |
| --- | --- |
| U1 | Gene prediction enters FunSuite as **Step 0 · Gene Prediction**, **opt-in**. |
| U2 | Step 0 accepts **exactly one "small" genomic sequence per file**. Whole genomes, and files with more than one sequence, are never accepted. |
| U3 | The size limit is easy to configure. For now it is **1.5 × the largest Starship**: SSB002339.1, 795,053 bp, in Starbase 0.4.0-pre, so **1,192,580 bp** rounded up. |
| U4 | Starbase exports each Starship as a single-record GenBank (Starbase card EXP-01, decided), with a `source` feature only. |
| U5 | Pseudogenes and degraded models with internal stops are out of scope. Confirmed in T544 ("confirmed"). |
| U6 | T542 approved: "Step 0/5"; opt-in on all three paths; annotated input refused; no hard ceiling; one-record GenBank or FASTA; IUPAC DNA. |
| U7 | T544 approved: the intact-model gate and the locus tags as recommended. |
| U8 | **All five predictors run by default** (geneML, Tiberius, ANNEVO, Vipsania, Helixer), **with miniprot and MetaEuk** (T543: "all as default, including miniprot and metaeuk"). ANNEVO installs by default with its licence notice and an opt-out. |
| U9 | **The combination is the default strategy** ("what is missed by one can be found by other"; T545 D2). |
| U10 | The protein evidence **includes an OrthoDB Pezizomycotina subset of the latest release**: v13.0, current on 2026-10-29 (T545 D1). |
| U11 | **Benchmark v2 is removed** from the plan ("remove"); T560 is withdrawn. |
| U12 | **Host-genome gene models curate the predictions**: they retrieve missed genes and correct wrong predictions. RefSeq models matter most, and host annotations are sometimes wrong themselves (T545 D5). |
| U13 | **TSEBRA is back** ("a good combiner, maybe better than evidencemodeler"). Its missing licence file "is not a problem right now". Which combiner is the default is T561 N7. |
| U14 | **Host models are fetched from NCBI at run time** ("most reliable"), RefSeq before GenBank (T561 N1, N2). This is an exception to the board rule of no download at run time. The Starbase export EXP-02 is withdrawn ("don't need. genbank during runtime"). |
| U15 | **No annotated host:** each Starship is searched for orthologous genes in closely related species (T561 N1; details N8, N9). |
| U16 | **Rescue relaxed:** "if not overlap with other predictions, one predictor is sufficient to keep" (T561 N3). |
| U17 | T561 N4 (OrthoDB partition built on setup), N5 (MetaEuk's role) and N6 (EVM weights) approved. |
| U18 | ANNEVO's default install with its licence notice, the heavier runtime and the unmeasured accuracy are accepted. |
| U19 | The Claude Science fixture bundle is removed ("not now. remove"). T554 builds its own fixtures. |
| U20 | **The user proposed a Pfam domain lookup on the DNA** for loci without a host and for empty loci (T561 N10). |
| U21 | T561 N7 (TSEBRA as the default combiner), N8 (related species from local OrthoDB first) and N9 (projected models fill empty loci) approved. |
| U22 | **Domain loci that are not transposon fragments, like the captain domain, are written as genes**, possibly other domains too (T561 N10, revised). *Superseded by U26.* |
| U23 | **starfish stays in Step 1; Step 0 runs it too when requested, and Step 1 then skips it** ("keep starfish where is now. Run again in step 0 if you judge is valuable. when run in step 0, skip in step 1"; T568 S1). All starfish gene families must be well predicted in Step 0. |
| U24 | Missed genes with no outside homolog (species-specific or annotation errors): "ok, no problem". |
| U25 | T568 S2 (what Step 0 takes from starfish), S3 (family-domain choice) and S5 (all six families) approved. |
| U26 | **No gene is made from a domain hit** (S4: "don't do it"). **Pfam domains of starfish's families found where no gene model exists are registered at their location and tagged `uncurated`** (S7). |
| U27 | **Pseudogenes are not identified** ("don't handle it now"; S7). |
| U28 | **The latest MetaEuk, HMMER and bedtools in the starfish toolkit, in Step 0 and Step 1**; MetaEuk 6 only if the chain cannot run with the latest (S6). |
| U29 | DUF3435: "keep PF11917, but for captains, use also the personalized HMMs, naming the family of the captain". YR loci come from DUF3435 and starfish's YR calls, and carry the captain family. |
| U30 | DUF3723_N (PF29418) is added to the families registered as uncurated domains ("yes"). |
| U31 | **Captain families as in Step 1**: "step 1 run starfish for this task and step 0 should do the same". Step 0 uses Step 1's family `hmmsearch` and parser, including on starfish's own YR protein at a YR locus with no kept model (T569, T570). |

## Open decisions

No decision card is open. Two points need the user's confirmation:

1. **The Pfam support rule.** T567 earlier adopted a dropped candidate when it carried a Pfam domain. It was removed
   together with S4 ("don't do it"), because it also makes genes from domain hits. It can be restored.
2. **"Empty loci" applied per locus.** Hits of one family on one strand are merged (gap 1 kb), and a locus is empty when
   no kept model overlaps it. On the benchmark this registers 12 loci on 11 Starships. A per-hit rule would register 41
   hits on 24 Starships, many of them beside a gene that has a model.

The decided cards carry the user's words in a `## Decided` section (T561 N7–N10 inline).

## Order

| # | Card | Title | Lane | Effort | Depends on |
| --- | --- | --- | --- | --- | --- |
| 1 | [T546](../tasks/T546-step-0-skeleton-command-and-single-sequence-guard.md) | Step registry, `funsuite gene-prediction`, single-sequence guard | Core | M | T542 |
| 2 | [T547](../tasks/T547-step-0-report-status-and-data-contract.md) | Report, step status, data contract | Core | M | T546 |
| 3 | [T548](../tasks/T548-step-0-setup-geneml-and-tiberius.md) | geneML and Tiberius environments, pinned assets, licences | Predictors | L | T543, T546 |
| 4 | [T549](../tasks/T549-step-0-geneml-runner.md) | geneML runner (one sequence per process) | Predictors | M | T548 |
| 5 | [T550](../tasks/T550-step-0-tiberius-runner-gzip-input.md) | Tiberius runner (gzip input; clamp guard) | Predictors | M | T548 |
| 6 | [T551](../tasks/T551-step-0-intact-model-gate-locus-tags-and-outputs.md) | Intact-model gate, locus tags, annotated outputs | Core | L | T544, T547, T549 |
| 7 | [T555](../tasks/T555-step-0-vipsania-predictor.md) | Vipsania (default member) | Predictors | M | T548, T551 |
| 8 | [T556](../tasks/T556-step-0-helixer-predictor.md) | Helixer + HelixerPost (default member) | Predictors | L | T548, T551 |
| 9 | [T557](../tasks/T557-step-0-annevo-with-licence-notice.md) | ANNEVO (default member; licence notice, opt-out) | Predictors | M | T548, T551 |
| 10 | [T562](../tasks/T562-step-0-evidence-sets-orthodb-pezizomycotina.md) | OrthoDB v13.0 Pezizomycotina partition, light set, MetaEuk database | Evidence | L | T561, T548 |
| 11 | [T563](../tasks/T563-step-0-metaeuk-protein-evidence.md) | MetaEuk search, pre-selection, EVM track | Evidence | M | T561, T562 |
| 12 | [T558](../tasks/T558-step-0-miniprot-protein-evidence.md) | miniprot alignments; intact vs lesion-flagged | Evidence | L | T544, T551, T562, T563 |
| 13 | [T559](../tasks/T559-step-0-combination-strategies.md) | The default strategy `combined`: TSEBRA/EVM consensus, relaxed rescue | Evidence | L | T561, T549, T550, T555–T558, T563 |
| 14 | [T564](../tasks/T564-step-0-host-models-from-ncbi.md) | Host models from NCBI at run time: lookup, placement, lift, gate | Host models | L | T561, T546, T551 |
| 15 | [T565](../tasks/T565-step-0-host-model-curation.md) | Host-model curation: retrieval, correction, host errors | Host models | L | T561, T558, T559, T564 |
| 16 | [T566](../tasks/T566-step-0-related-species-projection.md) | Related-species ortholog projection into empty loci | Host models | L | T561, T558, T562–T565 |
| 17 | [T567](../tasks/T567-step-0-pfam-domain-lookup-on-dna.md) | Pfam domain lookup on the DNA (domain loci for T570) | Evidence | M | T561, T568, T551, T559, T566 |
| 18 | [T569](../tasks/T569-step-0-starfish-families-and-step-1-skip.md) | starfish families in Step 0; Step 1 skips starfish after Step 0 | Families | L | T568, T546, T551, T559 |
| 19 | [T570](../tasks/T570-step-0-family-domain-choice-and-uncurated-domains.md) | Family-domain choice; uncurated starfish-family domains | Families | L | T568, T558, T559, T565–T567, T569 |
| 20 | [T554](../tasks/T554-step-0-regression-fixtures-and-scientific-test.md) | Regression fixtures (EXP-01 Starships, recorded NCBI responses, golden outputs) | Validation | M | T549–T551, T555–T559, T564; files from the user |
| 21 | [T552](../tasks/T552-step-0-bgc-mining-hand-off-snakemake-and-config.md) | Hand-off to BGC Mining, Snakemake, config (`combined`), pre-flight | Core | L | T542, T549, T551, T559 |
| 22 | [T553](../tasks/T553-step-0-web-launcher-stage-and-results.md) | Web: launcher box, stage, results (network note) | Web | L | T542, T547, T552, T564 |

**Usable stages.**

- **First usable Step 0:** cards 1–6 and T552, with a single-predictor strategy behind the guard and the gate, read by BGC
  Mining.
- **The decided default `combined`:** needs every card up to 21. The web box (T553) comes last.

## Lanes and shared files

These lanes can run in parallel after T546:

- **Core:** T546 → T547 → T551 → T552.
- **Predictors:** T548 → T549, T550 → T555, T556, T557.
- **Evidence:** T562 → T563 → T558 → T559 → T567.
- **Host models:** T564 → T565 → T566.
- **Families:** T569 → T570 (after T567).
- **Web:** T553.
- **Validation:** T554, once the user supplies three EXP-01 Starship files.

The hot spots, which must be stacked or will meet textual conflicts:

- **`cli.py`:** T546 → T549 → T550 → T552 → T555 → T556 → T557 → T564.
- **`setup_envs.py` / `setup_tools.py`:** T548 → T555 → T556 → T557 → T562 → T563 → T558 → T567.
- **`defaults.py` (`TOOL_DEFAULTS["gene_prediction"]`):** T546 → T551 → T562 → T563 → T558 → T559 → T565 → T566 → T567.
  Each bumps the Step 0 policy version.
- **`consolidation/models.py` → `bgc.ts` → data dictionary:** T547 → T564 → T565 → T566 → T553.
- **`gene_prediction/ncbi_fetch.py`:** T564 → T566.
- **`starfish.py`, `mining.py`, `bgc_mining.smk`, `context_ingest.py`:** T569 only; it touches Step 1's starfish path, so
  stack it after any open starfish card on the board.
- **`workflow/scripts/factory.py`:** T549 → T550 → T555 → T556 → T557.
- **`NOTICE` / `docs/third_party_licenses.md`:** T548, T555–T559, T562–T564, T567.
- **New env files** (`geneml`, `tiberius`, `vipsania`, `helixer`, `annevo`, `metaeuk`, `miniprot`, `tsebra`, `evm`,
  `minimap2`) rename no existing env. They join T450's locked envs if T450 lands first.

## Relation to the existing board

| Existing item | What changes |
| --- | --- |
| Decision 30 (five steps) | Amended: Step 0 is added before BGC Mining. The five steps keep their numbers and "N/5" (T542 D1). |
| Decision 34 (input gives identity only) | Step 0's output is BGC Mining's input, so its locus tags, coordinates, models and translations become the identity. Step 0 writes no functional note. |
| Decisions 15, 17, 21 | Opt-in on every path; all cores, with thread-count invariance tested. The web runs defaults, which is now `combined`, with its runtime, its need for 16 GB of RAM and its NCBI access. |
| Decisions 40, 61, 13 | ANNEVO follows decision 61's KOfam pattern: a default install, its notice first, an opt-out. The pre-release licence review gains: GPL-3.0 (geneML, Helixer, MetaEuk); MIT (Tiberius, Vipsania, miniprot, minimap2); BSD-3-Clause (EVM); CC-BY-4.0 data (OrthoDB, UniProt, Helixer model); CC0 data (Pfam); the ANNEVO non-commercial licence; and no declared licence for TSEBRA, the Tiberius and Vipsania weights, or miniprothint (NOASSERTION). |
| Board protocol "no download or configuration at run time" | Exception for Step 0's NCBI retrieval (T564, T566), decided by the user on 2026-10-29: cached, recorded, loud on failure, `--offline` available. |
| Decisions 62–64 (recorded on `main` after `c780294c`) | Unrelated (MIBiG 5.0rc1, transport role, transporters). They take the numbers this pack first proposed, so the Step 0 decision is proposed as 65. |
| Cards T533–T541 (new on `main`) | Unrelated (annotation and transporter work). They take the numbers this pack first used, hence the renumbering below. |
| T132 (unlicensed upstream) | Same practice for the weight files; TSEBRA's missing licence is accepted for now by the user. |
| T291 (RiPP precursor ORF rescue, later) | Independent. The relaxed rescue keeps short single-source genes, but no short-ORF rule is added. |
| Decision 7 (starfish, single genome) | Unchanged in Step 1. Step 0 runs starfish's gene finder on its single sequence for six families, and Step 1 skips starfish after Step 0 (T569). |
| Decision 36 (captain gene = the input gene it overlaps) | With Step 0, the captain gene is Step 0's own gene; without Step 0, unchanged. |
| T449 (Af293 regression) | Unaffected (Step 0 off). T554 adds a test that the guard refuses Af293. |

## Not done, by decision or by evidence

- **Accuracy benchmark:** removed by the user. The combined default, its combiner, its weights and its thresholds are
  unmeasured. Where host models are used, truth v3 (itself host models) can no longer score the output.
- **Starbase EXP-02:** withdrawn (host models at run time).
- **Claude Science fixture bundle:** removed by the user; T554 builds its own fixtures.
- **BRAKER4 / GeneMark-EP+:** Linux + Singularity only; GeneMark exits on input under 100,000 bp.
- **Host flanks and repeat masking:** there is no host in the input, and Starbase case is not masking.
- **Paludamentum:** Nextflow, Singularity, an NVIDIA GPU.
- **MetaEuk models as genes, and MetaEuk lesion calls:** it never reports lesions (T561 N5).
- **Remote BLAST on NCBI servers:** T561 N8 C.
- **Genes made from domain hits:** not done (T568 S4). Domains of starfish's families in empty loci are only registered,
  tagged `uncurated`.
- **RNA-seq evidence:** SRA runs exist for 43 truth species, but Step 0 has no transcript layer.
- **Pseudogene calling:** not now (U5, U27). The strictest alignment rule tested flags 11.7–18.5% of intact family genes.

## Effort

At the plan's scale (S 30–60 min, M 1–2 h, L 3–6 h):

- **Cards:** 13 L and 9 M. About 48–96 agent-hours, midpoint about 72. About 8 merge rounds.
- **Setup downloads and disk:**
  - OrthoDB v13.0 `odb13v0_aa_fasta.gz`, 39.2 GB, which is skipped when an existing partition is registered; the 8.27 GB
    partition and the MetaEuk database stay;
  - Pfam-A 38.2 (418 MB compressed);
  - Tiberius' `fungi.tar.gz`; Vipsania's 100.8 MB of weights; the Helixer model; ANNEVO's clone.
- **Per sample:**
  - the five predictors took 324.8 s wall for an 81,849-bp Starship;
  - the Pfam scan took 530 s for 103 Starships (≈ 9.2 M aa of six-frame segments);
  - miniprot projection took 179.7 s for 7,071 proteins against 11.7 Mb;
  - host retrieval depends on NCBI;
  - peak RSS was 13.9 GB (Vipsania).

## Measurements the cards rest on (Claude Science)

- **Benchmark v1** (2026-10-26; truth v3; gffcompare 0.12.10 semantics on CDS; 95% bootstrap CIs over 108 loci).
  - Gene F1: Tiberius 0.421 [0.383–0.457], ANNEVO 0.413 [0.377–0.445], geneML per ship 0.388 [0.353–0.421], Vipsania 0.390
    [0.353–0.426], Helixer 0.232 [0.204–0.258].
  - Gene precision: Tiberius 0.394, ANNEVO 0.391, Vipsania 0.340, geneML 0.312, Helixer 0.191.
  - Missed genes (n = 1,999): geneML per ship 6.9%, Vipsania 13.4%, Helixer 13.8%, Tiberius 17.8%, ANNEVO 19.2%.
    Unions missed 6.1% (T+A+G) and 4.3% (all five). Equal-weight EVM missed 13.7%.
- **Complementarity:** 1,851 genes (92.6%) were found by at least two predictors, 66 (3.3%) by one, and 82 (4.1%) by
  none. The sole finders were geneML 34, Helixer 19, Vipsania 11, Tiberius 2 and ANNEVO 0.
- **The 82 genes no predictor found** (diagnostic, 2026-10-29):
  - their median protein length is 86 aa (found genes: 312.5 aa); 57% are shorter than 100 aa; 97.6% are hypothetical
    or uncharacterized;
  - homolog outside the own species: 42 (51.2%); outside the own genus: 26 (31.7%). DIAMOND 2.2.8 `--sensitive` against
    the OrthoDB v13.0 partition, query coverage ≥ 0.5;
  - miniprot 0.18 projection of the top five other-species homologs gives an intact model overlapping 23 of them (21 at
    coverage ≥ 0.5, 10 with the correct intron chain, 6 exact);
  - a Pfam-A 38.2 domain: 4 of them, found on the DNA as on the protein. Projection plus Pfam reach 26, so the residual
    falls from 82 (4.1%) to 56 (2.8%);
  - 40 have no homolog outside their species; only the host annotation supports them;
  - caveat: the homologs were selected with the known protein, so the projection rates are optimistic.
- **starfish's gene families** (diagnostic, 2026-10-29; MetaEuk 7 + HMMER 3.4 reproducing starfish `annotate`):
  - starfish's YR models find 78 of 85 captain loci (predictors 68–77), but 0 of 63 correct intron chains;
  - 3.2% of starfish's models pass the intact rules;
  - choosing the most complete YR domain gives 62 of 79 YR-complete loci (five predictors), 70 with starfish and 71 with
    miniprot projections;
  - for all six families, intact, domain-complete models for 197 of 206 host family-gene entries; exact structure about
    27%.
- **Degraded family genes** (205 intact genes plus single-lesion copies): the strictest alignment rule flags 18.5% of
  intact genes (11.7% after an intron veto), and finds 53–56% of single lesions.
- **Uncurated domains expected** (T568 S7 with U29–U31, 103 benchmark Starships, against the predictors' raw models):
  12 empty loci on 11 Starships.
  - YR 6 (4 named by starfish: prometheusFam 2, hephaestusFam 2; 2 with DUF3435 only); 4 are benchmark captain loci;
  - DUF3723 5 (one DUF3723_N only), Ferric_reduct 1.
- **Captain families from starfish** (Step 1's family `hmmsearch` with HMMER 3.4, and Step 1's parser): all 96 starfish
  YR proteins get a family. At 66 captain structures, starfish's family equals the host captain protein's (66 of 66).
- **Pfam on the DNA:**
  - for the found genes it detects a domain as often as the protein scan (46.5% vs 48.0%);
  - 713 domain loci lie outside any host CDS, on 93 of 103 Starships. They are mostly mobile-element families (DDE_1,
    RVT_1, HTH_Tnp_Tc5, RNase_H), with 29 DUF3435 loci.
- **Host models are sometimes wrong:** 94 of 2,133 representative lifted host models (4.4%) are incomplete in the host
  annotation itself. By source: RefSeq 3.95%, GenBank 6.3%.
- **Host coverage** (Starbase 0.4.0-pre): 1,452 Starships (675 coordinate-placed loci) are on open-access annotated hosts;
  152 are on MycoCosm-only annotations; 1,937 are on unannotated hosts.
- **Closest proteome in the OrthoDB partition** (4,673 Starships): the same assembly for 3.2%, the same species for 75.5%,
  and the same genus for 20.7%.
- **OrthoDB v13.0 Pezizomycotina partition:** 1,425 organisms; 16,547,483 proteins; 8,269,117,541 bytes; md5
  `b5c7a3ed8ab185401e76dc6c11089494`.
- **Homology pilot:**
  - miniprot flagged 100% of simulated lesions;
  - its defaults kept 25–36 of 80 mutated copies, and the permissive settings 80 of 80;
  - MetaEuk with `--min-intron 1` hid 90% of RIP-type stops.
- **Truth introns:** 3,521 CDS introns; 0.5% quantile 20 nt, median 56 nt.
- **Tiberius v2.0.9:** `clamp_seq_len_to_genome` returns early for `.gz`/`.bgz`.
- **Starbase 0.4.0-pre:** 4,673 accessions; lengths 7,466–795,053 bp, median 50,051 bp; 3,958 shorter than 100,080 bp.

## Methods text (draft for the FunSuite paper; fill in the measured numbers when the cards land)

**Gene prediction (Step 0).** When requested, protein-coding genes were predicted on single genomic sequences of at most
1,192,580 bp. That limit is 1.5 times the largest Starship in Starbase 0.4.0-pre; whole genomes and multi-sequence files
were refused.

Five ab initio predictors were run: geneML 1.3.2 (Vader et al. 2026); Tiberius v2.0.9 (Gabriel et al. 2024, 2026);
ANNEVO v2.3.2 (Ye et al. 2025); Vipsania 1.1.0 (Krieg et al. 2026); and Helixer v0.3.7 (Holst et al. 2025).

Protein evidence came from:

- UniProtKB/Swiss-Prot Fungi (2026_03; UniProt Consortium 2025);
- MIBiG 5.0rc1 Ascomycota proteins (Zdouc et al. 2025);
- the OrthoDB v13.0 proteins of 1,425 Pezizomycotina organisms (Tegenfeldt et al. 2025).

The evidence was searched with MetaEuk 7 (Levy Karin et al. 2020), and the selected proteins were aligned with miniprot
0.18 (Li 2023).

The predictions were combined with [TSEBRA v1.1.2.5 (Gabriel et al. 2021) / EVidenceModeler 2.1.0 (Haas et al. 2008)].
The consensus was then curated with the gene models of the host genome:

- the models were retrieved from NCBI (RefSeq before GenBank) and placed on the sequence with minimap2 (Li 2018);
- an intact host model was adopted where no gene had been predicted;
- it replaced an overlapping prediction unless protein alignments supported the predicted structure better;
- host models failing the intact-model rules were reported, not used.

Models found by one predictor and overlapping no other prediction were kept. Where no model remained, intact projections
of proteins from the closest related species filled the locus. A Pfam-A 38.2 scan (Mistry et al. 2021) of the six-frame
translation, with pyhmmer (Larralde & Zeller 2023), reported domain loci. Hits of starfish's families, and for the YR
family also starfish's YR calls, were merged per strand into loci. Loci that no gene model overlapped were recorded at
their location as uncurated features, not as genes.

At the loci of starfish's gene families (starfish 1.1.0; Gluck-Thaler & Vogan 2024), the intact candidate with the most
complete family domain was kept. Captain families were assigned as in Step 1, by an hmmsearch (HMMER; Eddy 2011) of the
candidate captain proteins against starfish's 14 YR family profiles (`-E 0.001 --max`), taking the profile with the
lowest full-sequence E-value. Where no gene model existed, starfish's own YR protein was searched.

Only intact models were kept. An intact model has no internal stop codon or frameshift, starts with ATG and ends with a
stop codon unless it is truncated by the sequence end, and has introns of at least 20 nt with GT–AG, GC–AG or AT–AC splice
sites.

## References (DOIs verified with Crossref on 2026-10-29)

- Gabriel et al. (2024). Tiberius: end-to-end deep learning with an HMM for gene prediction. *Bioinformatics*. <https://doi.org/10.1093/bioinformatics/btae685>
- Gabriel et al. (2026). Accurate ab initio gene prediction in eukaryotes with Tiberius in multiple clades. *bioRxiv* (preprint). <https://doi.org/10.64898/2026.04.24.720536>
- Vader et al. (2026). geneML: gene annotation across diverse fungal species using deep learning. *bioRxiv* (preprint). <https://doi.org/10.64898/2026.05.18.725946>
- Ye et al. (2025). Highly accurate ab initio gene annotation with ANNEVO. *Research Square* (preprint). <https://doi.org/10.21203/rs.3.rs-6402260/v1>
- Krieg et al. (2026). Vipsania: unsupervised deep gene finding. *bioRxiv* (preprint). <https://doi.org/10.64898/2026.08.26.747235>
- Holst et al. (2025). Helixer: ab initio prediction of primary eukaryotic gene models combining deep learning and a hidden Markov model. *Nature Methods*. <https://doi.org/10.1038/s41592-025-02939-1>
- Gabriel et al. (2021). TSEBRA: transcript selector for BRAKER. *BMC Bioinformatics*. <https://doi.org/10.1186/s12859-021-04482-0>
- Haas et al. (2008). Automated eukaryotic gene structure annotation using EVidenceModeler and the Program to Assemble Spliced Alignments. *Genome Biology*. <https://doi.org/10.1186/gb-2008-9-1-r7>
- Li (2023). Protein-to-genome alignment with miniprot. *Bioinformatics*. <https://doi.org/10.1093/bioinformatics/btad014>
- Levy Karin et al. (2020). MetaEuk—sensitive, high-throughput gene discovery, and annotation for large-scale eukaryotic metagenomics. *Microbiome*. <https://doi.org/10.1186/s40168-020-00808-x>
- Li (2018). Minimap2: pairwise alignment for nucleotide sequences. *Bioinformatics*. <https://doi.org/10.1093/bioinformatics/bty191>
- Mistry et al. (2021; online 2020). Pfam: the protein families database in 2021. *Nucleic Acids Research*. <https://doi.org/10.1093/nar/gkaa913>
- Blum et al. (2025; online 2024). InterPro: the protein sequence classification resource in 2025. *Nucleic Acids Research*. <https://doi.org/10.1093/nar/gkae1082>
- Larralde & Zeller (2023). PyHMMER: a Python library binding to HMMER for efficient sequence analysis. *Bioinformatics*. <https://doi.org/10.1093/bioinformatics/btad214>
- Eddy (2011). Accelerated profile HMM searches. *PLoS Computational Biology*. <https://doi.org/10.1371/journal.pcbi.1002195>
- Buchfink et al. (2021). Sensitive protein alignments at tree-of-life scale using DIAMOND. *Nature Methods* (diagnostic only). <https://doi.org/10.1038/s41592-021-01101-x>
- Tegenfeldt et al. (2025; online 2024). OrthoDB and BUSCO update: annotation of orthologs with wider sampling of genomes. *Nucleic Acids Research*. <https://doi.org/10.1093/nar/gkae987>
- The UniProt Consortium (2025; online 2024). UniProt: the Universal Protein Knowledgebase in 2025. *Nucleic Acids Research*. <https://doi.org/10.1093/nar/gkae1010>
- Zdouc et al. (2025; online 2024). MIBiG 4.0: advancing biosynthetic gene cluster curation through global collaboration. *Nucleic Acids Research*. <https://doi.org/10.1093/nar/gkae1115>
- Gremme et al. (2013). GenomeTools: a comprehensive software library for efficient processing of structured genome annotations. *IEEE/ACM Transactions on Computational Biology and Bioinformatics*. <https://doi.org/10.1109/TCBB.2013.68>
- Gluck-Thaler & Vogan (2024). Systematic identification of cargo-mobilizing genetic elements reveals new dimensions of eukaryotic diversity. *Nucleic Acids Research*. <https://doi.org/10.1093/nar/gkae327>
- Pertea & Pertea (2020). GFF Utilities: GffRead and GffCompare. *F1000Research*. <https://doi.org/10.12688/f1000research.23297.2>
- Cock et al. (2009). Biopython: freely available Python tools for computational molecular biology and bioinformatics. *Bioinformatics*. <https://doi.org/10.1093/bioinformatics/btp163>
- Forsythe et al. (2025). starbase: a database and toolkit for exploring giant cargo-carrying mobile elements in fungi. *bioRxiv* (preprint). <https://doi.org/10.64898/2025.12.04.686951>

## Revision log

The v1 and v2 entries use their own (old) numbers; see the renumbering table below.

- **v1 (2026-10-29):** 19 cards T530–T548, with T530–T533 open.
- **v2 (2026-10-29):** T530–T533 decided; T549–T553 added; T548 withdrawn; TSEBRA dropped.
- **v3 (2026-10-29, numbers T542–T567):**
  - T561 N1–N6 decided; N7–N10 added;
  - TSEBRA reinstated;
  - T564 rewritten for NCBI retrieval at run time; T566 (related-species projection) and T567 (Pfam on the DNA) added;
  - T554 rebuilt without the Claude Science bundle;
  - the OrthoDB organism list delivered in `data/`;
  - Starbase EXP-02 withdrawn;
  - checked against `main` `64d8d4a3`, and renumbered.
- **v4 (2026-10-29):**
  - T561 N7–N10 decided, N10 as revised by the user. The follow-up text was missing from the card in v3 and has been
    added;
  - T568 (starfish families, domain loci to genes, degraded family genes) added, with S1 decided;
  - T569 and T570 added; T567 revised;
  - the next free id after the pack is **T571**.
- **v5 (2026-10-29):**
  - T568 decided: S2, S3 and S5 approved; S4 not done; S6 latest versions in both steps, with a fallback; S7 no
    pseudogenes, and uncurated starfish-family domains registered in empty loci;
  - T569, T570, T567, T561 and the spec revised to match;
  - T567's Pfam support rule removed with S4.
- **v6 (2026-10-29):**
  - the user's additions (U29–U31): DUF3435 kept, with starfish's YR calls for captains and their family; DUF3723_N
    added; captain families from Step 1's starfish search and parser;
  - T570's registration made per locus; T569 step 3 imports Step 1's search command and parser;
  - T567, T568, T569, T570 and the spec revised; checked against `main` `1797e4c6`.

## Renumbering of 2026-10-29 (v3)

`main` `64d8d4a3` holds cards up to T541, so every card of this pack moved by +12. T560 (old T548) stays empty, as the withdrawn card.

| Old (v1/v2) | New (v3) | Card |
| --- | --- | --- |
| T530 | T542 | step-0-place-in-the-pipeline-and-input-guard-decision-card |
| T531 | T543 | step-0-predictors-and-default-strategy-decision-card |
| T532 | T544 | step-0-intact-model-gate-and-locus-tags-decision-card |
| T533 | T545 | step-0-homology-evidence-combination-and-benchmark-decision-card |
| T534 | T546 | step-0-skeleton-command-and-single-sequence-guard |
| T535 | T547 | step-0-report-status-and-data-contract |
| T536 | T548 | step-0-setup-geneml-and-tiberius |
| T537 | T549 | step-0-geneml-runner |
| T538 | T550 | step-0-tiberius-runner-gzip-input |
| T539 | T551 | step-0-intact-model-gate-locus-tags-and-outputs |
| T540 | T552 | step-0-bgc-mining-hand-off-snakemake-and-config |
| T541 | T553 | step-0-web-launcher-stage-and-results |
| T542 | T554 | step-0-regression-fixtures-and-scientific-test |
| T543 | T555 | step-0-vipsania-predictor |
| T544 | T556 | step-0-helixer-predictor |
| T545 | T557 | step-0-annevo-with-licence-notice |
| T546 | T558 | step-0-miniprot-protein-evidence |
| T547 | T559 | step-0-combination-strategies |
| T549 | T561 | step-0-combined-default-host-model-curation-and-evidence-decision-card |
| T550 | T562 | step-0-evidence-sets-orthodb-pezizomycotina |
| T551 | T563 | step-0-metaeuk-protein-evidence |
| T552 | T564 | step-0-host-models-from-ncbi |
| T553 | T565 | step-0-host-model-curation |
| T554 | T566 | step-0-related-species-projection |
| T555 | T567 | step-0-pfam-domain-lookup-on-dna |
| T548 | (T560, withdrawn) | default switch after benchmark v2 |
