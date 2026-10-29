# T568 · Step 0: starfish's gene families, the family-aware model choice, and uncurated family domains (decision card)

**Status:** todo (decided 2026-10-29: S1, S2, S3, S5 = A; S4 not done; S6 = latest versions with MetaEuk 6 as fallback; S7 = no pseudogenes, uncurated starfish-family Pfam domains registered in empty loci)

**Feature:** Step 0 · Gene Prediction · gene prediction pack 2026-10-29 (v4) · blocks T569, T570, T567

This is a decision card. Nothing in it is decided until the user answers. The orchestrator records the answer in a `## Decided`
section of this file (date, the user's words, the option per item), sets the `**Status:**` line to `todo (decided <date>: …)` and
adds the board decision to `docs/remediation/README.md`. A decision card changes no code.

## Decided (the user, 2026-10-29)

The user's words, per item:

- **S1:** "keep starfish where is now. Run again in step 0 if you judge is valuable. when run in step 0, skip in step 1."
- **S2 = A, S3 = A, S5 = A** ("ok"). starfish gives Step 0 the family loci, the YR family labels, captain calls on Step 0's
  models, and its reference proteins. Its models are never written, and `consolidate` never runs in Step 0. At a family
  locus, the gate-passing candidate with the most complete family domain is chosen. All six families run.
- **S4:** "don't do it". No gene is ever made from a domain hit. This supersedes T561 N10 as revised earlier the same day.
- **S6:** "try to use the latest version always, step 0 and 1. if is not possible, use version 6."
  - starfish runs with the latest MetaEuk (7-bba0d80 on 2026-10-29) and the latest HMMER and bedtools, in Step 0 and in
    Step 1.
  - If the starfish chain cannot run with them, both steps fall back to MetaEuk 6.a5d39d9 (the starfish package's pin),
    and the reason is recorded.
- **S7:** pseudogenes: "don't handle it now"; and "do not identify pseudogenes. if pfam from starfish pfam families were
  found in empty loci (without gene model), just register the pfam in the location and tag it as uncurated."
  - A Pfam 38.2 hit of a starfish family, on a strand where no kept gene model overlaps it, is written at its location as
    a domain feature tagged `uncurated`. It is never a gene and has no CDS.
  - The families are starfish's six, by their current Pfam entries: DUF3723 PF12520.15, Ferric_reduct PF01794.26,
    Myb_DNA-binding PF00249.38, NACHT PF05729.19, HET PF06985.18, Patatin PF01734.28. YR adds DUF3435 PF11917.14
    (confirmed by the user, below).
  - starfish's YR profiles are custom and have no Pfam accession. DUF3435 is the Pfam domain truth v3 used for captains.
  - The first estimate, per hit and before the additions below, was about 38 domains on 22 Starships (DUF3435 27,
    DUF3723 10, Ferric_reduct 1).
- **Additions to S7 and S2** (the user, 2026-10-29, on the delivered pack):
  - DUF3435: "keep PF11917, but for captains, use also the personalized HMMs, naming the family of the captain."
  - DUF3723_N (PF29418.1): "yes". It is added to the list.
  - Captain families: "step 1 run starfish for this task and step 0 should do the same." Step 0 names captains and their
    families with Step 1's own starfish code: the family `hmmsearch` against `YRsuperfams.p1-512.hmm` with Step 1's
    options, and Step 1's parser. At a YR locus with no kept model, the search runs on starfish's own YR protein there,
    and the uncurated feature carries that family.
  - "Empty loci (without gene model)" is applied per locus: hits of one family on one strand are merged, and a locus is
    empty when no kept model overlaps it. Measured on the 103 benchmark Starships (against the predictors' raw models):
    12 empty loci on 11 Starships (YR 6, 4 of them named by starfish; DUF3723 5, one of them DUF3723_N; Ferric_reduct 1).
    A per-hit rule would register 41 hits on 24 Starships, many of them beside a gene that has a model.

## Why this card exists

The user wants every gene family that starfish handles to be well predicted in Step 0. starfish ships six families: YR
captains, DUF3723, FRE, MYB, NLR and PLP. The user also decided that domain loci that are not transposon fragments, such as
the captain domain, must be written as genes (T561 N10, revised). The answers below (S4, S7) later replaced that with
uncurated domain features.

starfish stays where it is, in Step 1. The user's words: "keep starfish where is now. Run again in step 0 if you judge is
valuable. when run in step 0, skip in step 1." Claude Science judges it valuable, for family loci and captain family labels,
but not as a source of gene models (evidence below).

## Evidence

**Claude Science diagnostic, 2026-10-29.** 103 benchmark-v1 representative Starships. starfish's `annotate` method was
reproduced with MetaEuk 7-bba0d80 and HMMER 3.4: MetaEuk `easy-predict` at default settings against each family's
reference proteins, then `hmmsearch --max -E 0.001` with the family HMMs from starfish's `db/` at clone `37a0544`. FunSuite's
starfish toolkit pins MetaEuk 6.a5d39d9 and HMMER 3.3.2, which have no osx-arm64 build. Host gene models of truth v3 are the
reference, and the scoring reproduces benchmark v1's captain table exactly for all five predictors.

- **Captain loci** (85 loci; 63 with structure truth; 79 YR-assessable):

  | Source | Loci found | Intron chain | YR-complete |
  | --- | --- | --- | --- |
  | Best single predictor | 77 (geneML) | 25 of 63 (geneML) | 55 of 79 (Vipsania, Helixer; 56 in benchmark v1, before starfish raised the ceilings) |
  | starfish YR models | 78 (91.8%) | 0 of 63 | 46 of 79 |
  | 5 predictors, choosing the most complete YR domain | 81 | 21 of 62 | 62 of 79 |
  | + starfish models | 84 | 20 of 63 | 70 of 79 |
  | All sources, with miniprot projections | 84 | 31 of 63 at best (any candidate) | 71 of 79 (by the rule) |

- **Intact rules.** Only 9 of 281 starfish MetaEuk models (3.2%) pass Step 0's intact-model rules (T544): 52% start with
  ATG, 35% end at a stop, and 20% have canonical splice sites throughout. Extending them to an ATG and a stop rescues almost
  none (YR 1 of 96).
  - The cause is the exon structure: MetaEuk reads through short in-frame introns (for example SSB000003.1: 3 exons
    instead of the host's 5) and misses exons.
  - miniprot projections of the same reference proteins, extended the same way, pass at 52–85% per family (YR 713 of
    1,367).
- **All six families**, with the host family genes as reference: YR 80, DUF3723 41, NLR 37, FRE 24, PLP 19, MYB 5.
  - Gate-passing predictor models give intact, domain-complete models for 194 of 206; adding repaired projections gives
    197 of 206.
  - Exact structure stays at about 27% (55–57 of 206); host models remain the source of exact exons.
  - starfish finds no MYB host gene (0 of 5).
- **Families outside host genes.** starfish finds 44 family models outside every host gene. A predictor models 39 of those
  loci, so starfish alone adds 5 (YR 3, DUF3723 1, PLP 1).
- **Pfam domain-only loci** (713 outside host genes):
  - an intact predictor model carrying the domain exists at 292 of 398 non-mobile-element loci and 220 of 289
    mobile-element-like loci;
  - of the 29 captain-type DUF3435 loci, 14 have one, and 13 of the other 15 carry frameshift- or stop-flagged YR
    alignments (likely degraded captain copies).
- **`starfish consolidate`** replaces every existing model that a MetaEuk model overlaps (`main/consolidate`), so it would
  overwrite Step 0's models.

## Options (as offered; the Decided section above records the answers)

**S1 · Where starfish runs (decided by the user, 2026-10-29).** Step 1 keeps it as now. Step 0 runs it too when Step 0 is
requested, and then Step 1 skips it and reads Step 0's starfish results for the same input (sha256 check). Whole-genome
samples, which Step 0 refuses, keep captain detection in Step 1.

**S2 · What Step 0 takes from starfish.**

- **A (recommended):**
  - family loci and YR family labels;
  - captain calls made on Step 0's final models (the family `hmmsearch` and `sketch` run on them);
  - starfish's family reference proteins as projection queries (S3).

  Its MetaEuk models are never written as genes, and Step 0 never runs `consolidate`.
- B: also write a starfish model where no other model exists. Measured: 3.2% of them pass the intact rules.

**S3 · The model chosen at a family locus** (a starfish hit, or a family-HMM or Pfam hit of S4).

- **A (recommended), `method: funsuite-heuristic:family-domain-choice`:**
  - candidates are the gate-passing models of every source: the five predictors, including models the consensus dropped,
    host models, related-species projections, and repaired projections (miniprot of starfish's family references, extended
    to ATG and stop);
  - keep those within 0.05 of the best family-domain coverage, then choose the structure most predictors share, then
    predictors before projections;
  - a host model wins unless its domain coverage is more than 0.05 below the best. It is then flagged
    `host_model_conflict` (`domain_incomplete`).
- B: the highest domain coverage only.
- C: no family rule; the generic combination only.

**S4 · Domain loci written as genes** (T561 N10, as revised by the user).

- **A (recommended):**
  - a domain locus with no kept model is a starfish family hit, or a Pfam family that is not on the committed
    mobile-element list. It gets S3's choice among the gate-passing candidates that carry the domain;
  - mobile-element families are written only when such a candidate is intact and domain-complete, flagged
    `mobile_element_gene`. Fragments never become genes;
  - loci whose alignments carry lesion flags go to `deferred_lesion_loci` (pseudogenes stay out of scope, U5);
  - the rest are listed as `domain_locus_unresolved`.
- B: mobile-element families are never written, even when intact.
- C: also build single-exon models straight from Pfam hits. Not measured; not recommended.

**S5 · Families.**

- **A (recommended):** all six that starfish ships: YR, DUF3723, FRE, MYB, NLR and PLP. PLP is the sixth database in
  starfish's `db/`; the user named five.
- B: the user's five.

**S6 · The toolkit for starfish in Step 0.**

- **A (recommended):** the same starfish 1.1.0 toolkit as Step 1, with its pinned MetaEuk 6.a5d39d9 and HMMER 3.3.2. Step 0
  and Step 1 then make the same calls, and the skip loses nothing. starfish 1.1.0 is the latest release; its pins are a
  justified exception to the latest-release rule.
- B: MetaEuk 7 (the version used in the diagnostic, and Step 0's own evidence version).

**S7 · Degraded genes of these families** (the user asked on 2026-10-29: "is it easy to identify degraded genes from these
families ... and tag the region as pseudogenes? if yes, we can include this in the scope").

*Evidence* (Claude Science, 2026-10-29; 205 intact host family genes, each as the wild type and three single-lesion
copies; miniprot 0.18 against the starfish family references):

- The loosest rule (lesions at one position in alignments from ≥ 2 organisms) flags 104 intact genes and finds 79–83% of
  the lesions.
- The strictest rule tested (the top 5 alignments with identity ≥ 0.6, a majority of them flagging the position) still
  flags 38 intact genes (18.5%), and finds 53–56% of the lesions.
- Vetoing flags at the intact model's introns leaves 24 (11.7%) falsely flagged.
- So it is **not easy from alignments alone**. Step 0 already knows one more fact: whether an intact, domain-complete model
  exists at the locus. That holds at 197 of 206 host family-gene entries. Its effect on real degraded genes cannot be
  measured here, because the truth set has no known pseudogenes.

The options:

- **A (recommended): candidate tags.** A family locus is tagged as a candidate degraded family gene when two things hold:
  - no intact, domain-complete model remains after S3/S4;
  - a lesion passes the strict rule above and lies outside every intron of the locus's candidate models.

  The tag is a `gene` feature with no CDS and no translation. It carries the INSDC pseudogene qualifier (*verify* the
  allowed value against the current INSDC Feature Table) and a note naming the family, the lesion positions and the
  evidence count. BGC Mining and the identity rule ignore it. Each tag is also listed in
  `candidate_degraded_family_genes.tsv`, and the report states that the precision is unmeasured. This narrows U5 only for
  starfish's families, and only as a candidate tag.
- B: report only (`deferred_lesion_loci`), with no feature in the GenBank. This is U5 as decided.
- C: full pseudogene models across the lesion. Not recommended: alignment evidence alone flags 11.7–18.5% of intact genes.

## Task (after the answers)

1. Write `## Decided`.
2. T569 (starfish in Step 0, the skip in Step 1), T570 (family choice and uncurated family domains) and the T567 revision
   follow.
