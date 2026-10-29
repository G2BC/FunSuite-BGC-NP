# T545 · Step 0 homology evidence, combination strategies, benchmark v2 (withdrawn), and GenBank host models (decision card)

**Status:** todo (decided 2026-10-29: D1 = light set + OrthoDB v13.0 Pezizomycotina; D2 = combination as default; D3, D4 withdrawn; D5 = host models in Step 0 for curation; follow-up items in T561)

**Feature:** Step 0 · Gene Prediction · gene prediction pack 2026-10-29 · blocks T558, T559, T561–T565

This is a decision card. Nothing in it is decided until the user answers. The orchestrator records the answer in a `## Decided`
section of this file (date, the user's words, the option per item), sets the `**Status:**` line to `todo (decided <date>: …)` and
adds the board decision to `docs/remediation/README.md`. A decision card changes no code.

## Decided (the user, 2026-10-29)

The user's words, per item:

- **D1:** "include a pezizomycotina ortho db subset latest version".
  - The evidence is the light set plus the **OrthoDB v13.0 Pezizomycotina partition**. v13.0 is still the current OrthoDB
    release on 2026-10-29 (orthodb.org), and OrthoDB data are CC-BY-4.0.
  - MetaEuk and miniprot both run by default (T543's answer).
  - How the partition is provisioned, and how MetaEuk and miniprot share it, are T561 N4 and N5.
- **D2:** "as default. what is missed by one can be found by other."
  - The combination is the default strategy (`combined`, T561).
  - EVidenceModeler 2.1.0 is its consensus step.
  - TSEBRA left the pack here, but the user **reinstated** it later the same day ("maybe better than evidencemodeler";
    the missing licence file "is not a problem right now"). Which combiner is the default is T561 N7.
- **D3, D4 (benchmark v2):** "remove". Both items are withdrawn, and T560 with them. FunSuite keeps T554's regression
  fixtures.
- **D5:** "gene models from the host genome are super important. specially when is a refseq. gene models from the host
  genome must be used for curation of the predicted genes. retrieving missed genes and correcting wrong predictions.
  Attention: sometimes the wrong predictions occur in the host genome."
  - Option B, widened: host-genome models enter Step 0 as curation evidence.
  - The input route, the curation rules and the rescue rule are T561 N1–N3. Starbase's side is the new card EXP-02.

## Why this card exists

Single ab initio predictors trade structure against completeness, and an unweighted combination did not help. Protein
evidence is the measured route past the ab initio union bound of 4.3% missed genes, but homology rescue has not been
measured yet. FunSuite already installs characterised fungal references; the large OrthoDB evidence does not exist in
FunSuite.

## Evidence

- **FunSuite's characterised references** (`refhits`, already installed by `funsuite setup`):
  - Swiss-Prot Fungi 2026_03: 38,451 entries;
  - MIBiG 5.0rc1 fungal proteins (T491; a flagged pre-release): 3,999 proteins of the 423 fungal entries with loci
    identical to 4.0, plus the 29 entries that need NCBI translations.

  UniProt 2026_03 is still the current release on 2026-10-29.
- **OrthoDB v13.0.**
  - It has no Pezizomycotina level. Claude Science built the partition from `odb13v0_aa_fasta.gz` (36.5 GB) by current NCBI
    lineage: 1,425 organisms, 16,547,483 proteins, 8.27 GB.
  - For the 4,673 Starships, the closest proteome is the same assembly for 3.2%, the same species for 75.5% and the same
    genus for 20.7%.
- **miniprot timing.** Permissive miniprot took 496 s wall for 200,637 proteins against 8.19 Mb, using about 4.4 of 10
  cores. The full partition against one 8.19 Mb set extrapolates to about 11.4 h (linear, unverified). A MetaEuk pre-filter
  was about 15× faster.
- **Equal-weight EVM** (no evidence) missed 13.7%, against 7.3% for geneML. Evidence-weighted EVM and TSEBRA with hints were
  not run.
- **Licences.** TSEBRA's repository has no licence file GitHub can detect (2026-10-29); EVM is BSD-3-Clause; miniprot is
  MIT.
- **Host models in Starbase.** On 2026-10-29 the user also called it a good idea to retrieve reliable GenBank gene models
  for each Starship when available.
  - Truth v3 is itself those submitter models, so they cannot be ranked against it.
  - A Step 0 input holds one sequence and no host.

## Options (as offered on 2026-10-29; the Decided section above records the answer)

**D1 · Protein evidence in v1.**

- **A (recommended): the light set.** Swiss-Prot Fungi 2026_03 + MIBiG 5.0rc1 fungal proteins, the refhits builds FunSuite
  already installs, aligned with miniprot 0.18 at the permissive settings.
  - No pre-filter is needed at this size.
  - OrthoDB v13 Pezizomycotina comes later, as an opt-in setup tool, once benchmark v2 shows its value.
  - How much of the cargo the light set covers is unmeasured.
- B: OrthoDB from v1 (a 36.5 GB download at setup, an 8.27 GB partition, a MetaEuk pre-filter).
- C: no homology in v1.

**D2 · Combination strategies.**

- **A (recommended):** build EVM 2.1.0 (weighted), TSEBRA 1.1.2.5 (miniprot hints) and an evidence-supported rescue
  (`method: funsuite-heuristic:supported-rescue`) as selectable strategies, none default. TSEBRA waits on its licence answer
  (T132 practice: ask the authors; the maintainer sends it).
- B: no combiners until benchmark v2.

**D3 · Where benchmark v2 runs** and **D4 · The pre-registered decision rule:** withdrawn by the user on 2026-10-29
("remove"). The options are no longer offered.

**D5 · GenBank host models** (the user's idea of 2026-10-29).

- **A (recommended):** outside Step 0's scope, which is one sequence with no host.
  - If wanted later, they enter as an optional hints input that Starbase exports, adopted per gene only with independent
    support. That is a separate design.
- B: design the hints input now.

## Task

1. `## Decided` is written (2026-10-29).
2. T561 (follow-up decisions), then T558, T559, T562–T565.
