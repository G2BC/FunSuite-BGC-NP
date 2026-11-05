# Claude Science pack of 2026-11-04: effector / virulence annotation and resistance genes in BGCs

Two deep reviews and a 20-card package for Step 2 (BGC Annotate), answering the user's request of 2026-11-04 for
(a) a submodule that deep-annotates effector genes and other virulence-related genes, and (b) annotation of
resistance genes inside BGCs. Written against `origin/main` `b2695045` (2026-11-04 10:34 CET).

**Scope note from the user, 2026-11-04:** *"when I say animal pathogens, include humans."* Human-pathogenic
Pezizomycotina are a first-class case throughout, which is the single most consequential constraint in the pack.

- **Ids.** The pack was written with the provisional ids T667-T686; T667 and T668 were already board cards, so the board imported it as **T677-T696** (pack id + 10). This copy uses the board's ids throughout; the evidence files cite no card id.
- **Evidence.** `evidence/` holds the two reviews, their tool registers and their bibliographies (95 and 82
  DOIs, every one resolved against Crossref), plus the measured tables the cards cite.
- **Method.** Literature retrieval and verification against Crossref, OpenAlex, the InterPro and UniProt APIs,
  GitHub/PyPI/Bioconda release metadata and the upstream distributions themselves; plus original measurements
  made for this pack (listed below). Static reading of FunSuite at `b2695045`. The FunSuite test suite was not
  run by Claude Science.

## What was measured for this pack, not taken from a paper

| Measurement | Result | Used by |
|---|---|---|
| Resfams `knownresistance.hmm` extracted from the FunARTS reference bundle | 137 profiles; the 123 Resfams clinical-AMR profiles are an exact subset; 6 of the 14 additions are for proteins absent from fungi; no CYP51, FKS1, SDH, beta-tubulin or fungal PDR/CDR | T689, T690 |
| That model set run at its own threshold on three fungal protein sets | 0.03-0.33 % of proteins flagged; only ABC transporters and 3 MBL-fold *biosynthetic* enzymes | T689, T690, T696 |
| MIBiG 4.0 / 5.0rc1 `Resistance/immunity` curation by taxon | 43 annotations in 25 BGCs, **all 25 producers bacterial**, zero overlap with the 427 Ascomycota entries | T689, T696 |
| What FunARTS actually ships | v1.0.0 (2023-11-13), GPL-3.0, 6,572 MB amd64-only image, antiSMASH 6.1.1 pin, 397,579,876-byte bundle at an unversioned URL, no phylogeny module, BUSCO `ascomycota_odb10` (1,706 markers) | T689, T691 |
| PHI-base 4.19 tabulated with taxids resolved to NCBI lineages | 24,123 interactions / 10,968 proteins / 348 species; Pezizomycotina 8,523 / 4,447 / 126 | T678, T679, T688 |
| The human/animal gap in PHI-base | Pezizomycotina mammalian-host: 372 interactions, **258 distinct proteins**, 13 species, **0 effector-labelled**, 182 with reduced-virulence or loss-of-pathogenicity | T677, T679, T683, T688 |
| Protein-match counts for 22 candidate effector Pfam entries (InterPro API) | ToxA 39; MAX **5**; CFEM 14,313; NUDIX 252,948 | T680 |
| BUSCO odb12.2 marker counts per lineage | fungi 1,019; ascomycota 2,557; class-level 3,424-4,064 | T691 |

## Why this matters on Starships, in the user's own numbers

The user reports that **around 76.5 % of predicted genes in Starships are of unknown function** (user,
2026-11-04). That is the gap this pack is aimed at, and it also sets the expectation: the layers that will move
that number are curated-reference homology (T679) and family evidence (T680), both of which read material the
pipeline already has. The structural layer, which is the one that could assign a family where sequence methods
see nothing, is deliberately **not** in this pack — it is the user's next package.

## The two headline findings

**1. FunARTS's known-resistance criterion is bacterial Resfams, and FunSuite already runs it.** antiSMASH 8
scans the same 123 profiles on every run, maps every hit to `GeneFunction.RESISTANCE` and applies no taxon
gate. On fungal proteins the set fires on ABC transporters and on cluster-resident MBL-fold biosynthetic
enzymes, and on nothing else. The useful part of the FunARTS method is the **duplicated-core-gene** criterion,
and that is reproducible from HMMER 3.4 plus a pinned BUSCO lineage dataset - better than FunARTS does it,
because class-level odb12.2 sets carry two to three times the markers of the phylum-level set it ships.

**2. The plant-pathogen effector toolchain does not transfer to human pathogens, and no substitute exists.**
EffectorP, ApoplastP and LOCALIZER have no human-pathogen proteins in their positive sets; PHI-base's only
effector term is literally `effector (plant avirulence determinant)`, and 0 of the 372 mammalian-host
Pezizomycotina interactions carry it. For the human/animal half, curated-database homology plus domain/family
evidence is the only defensible machinery, and the module should say so rather than emit a score that implies
otherwise. There is also no EffectorP 4 and no independent third-party benchmark of any of these tools.

## The cards

**19 cards, not 20:** T684 is withdrawn (below) and its id is left in place so the numbering is unbroken.

**Effector / virulence (E-track).** Decision first. **Every annotator runs as default** (the user, 2026-11-04,
answering T677 D4) — nothing in this submodule is opt-in. "Host-gated" below means the annotator runs on every
run but writes rows only under a `host_context` where its positive class exists, and otherwise records
`not_requested` with the reason, so the absence is explicit rather than silent.

| Card | What it does | Adds a tool? |
|---|---|---|
| **T677** | **Decision:** the virulence axis (not a role), `host_context` as an explicit input, the E4 cap on classifiers; **D4 answered — everything runs as default** | - |
| T678 | PHI-base 4.19 pinned at setup, built in two host-track partitions | no (data) |
| T679 | The `phibase` annotator: virulence-**phenotype** transfer, kept apart from function transfer | no |
| T680 | `virulence_families`: 22 curated Pfam/InterPro entries + MEROPS S08/M36, read from the existing InterProScan output | **no** |
| T681 | TargetP 2.0 in the secretome; the secretion class gates **strength, never existence** | TargetP 2.0 |
| T682 | `effector_predict`: EffectorP 3.0, plant track only, capped at E4 | EffectorP 3.0 |
| T683 | `funvfpred`: animal/human track, **E5 until locally calibrated** | FunVFPred |
| ~~T684~~ | ~~Foldseek structural family assignment~~ — **withdrawn by the user, 2026-11-04**; deferred to the separate Foldseek / 3D-resources package | — |
| T685 | Starship cargo position **for genes and for predicted BGCs**, as a context attribute | no |
| T686 | Reconciliation, the gene `virulence` block, the data contract, the exports | - |
| T687 | Web: the virulence panel, the host-context banner, the wording of an absence | - |
| T688 | Calibration: five measurements, two evaluation sets, the release gate | - |

**Resistance (R-track).** Decision first; it supersedes T288.

| Card | What it does | Adds a tool? |
|---|---|---|
| **T689** | **Decision:** R1/R2/R3, the FunARTS runtime verdict, the P6 rewrite, clinical resistance out of scope; **supersedes T288** | - |
| T690 | antiSMASH's Resfams `resistance` call recorded as a bacterial AMR model hit at E5 | **no** |
| T691 | BUSCO odb12 class-level lineage datasets pinned at setup | HMMER 3.4 (data) |
| T692 | `self_resistance`: the two-allele duplicated-core-gene test | no |
| T693 | The curated fungal self-resistance target panel (the interpretation layer; does not exist anywhere) | no (curation) |
| T694 | P6, the BGC-level resistance-candidate block, the contract, the exports | - |
| T695 | Web: self-resistance and clinical antifungal resistance told apart in words | - |
| T696 | Resistance calibration: six measurements, the fungal evaluation set, the release gate | - |

## Dependency order

```
T677 (decide)  ->  T678 -> T679 ->  T686 -> T687 -> T688
                   T680 ----^        ^
                   T681 ----^        |
                   T685 ----^        |
                   T682, T683 ------+        (host-gated; land after T686)

T689 (decide)  ->  T690 ----------->  T694 -> T695 -> T696
                   T691 -> T692 ---^
                           T693 ---^
```

T677 and T689 are independent of each other; the two tracks can run as parallel lanes after their decisions.
T680 and T690 are the cheapest cards in the pack and add nothing to install - they are the natural first
commits on each lane.

## Decisions the user is asked for

- **T677 D1** - is "effector" a role? *Recommended: no; a virulence axis beside the role.* D2 - `host_context`
  as an explicit parameter (*recommended*) vs inferring it vs running everything. D3 - classifiers capped at
  E4, SSCP at E5 (*recommended*). **D4 is already answered** (the user, 2026-11-04): everything runs as
  default, so D1-D3 are the three still open on this card.
- **T689 D1** - the R1/R2/R3 separation (*recommended*). D2 - FunARTS: **do not wrap it** (*recommended*),
  wrap it anyway, or defer. D3 - the P6 parenthesis: delete the FunARTS clause and forbid any computational
  signal from setting `resistance_immunity` (*recommended*). D4 - clinical antifungal resistance kept out of
  this module (*recommended*; FungAMR and ChroQueTas are CC BY-NC-ND 4.0, which blocks vendoring). D5 -
  single-sequence Starship input: the two-allele test is **undefined, not negative** (*recommended*).

## What this pack deliberately does not do

No `effector` role; no SSCP rule; no plant-pathogen classifier on animal-pathogen input; no HGT /
phylogenetic-incongruence criterion; no clinical antifungal-resistance resource; **no structural search** (T684
withdrawn by the user: Foldseek and the other 3D resources are a separate later package, so the
structural-family gap this pack documents stays open on purpose); no local folding of the query secretome; no
vendoring of DFVF, FungalRV, Victors, FungAMR, ChroQueTas or Resfams; no claim of horizontal transfer from a
single assembly; and no resistance signal that can set a role. Each exclusion is argued in the
review section the relevant card cites.

## Known limits of the evidence

Stated by the reviewers and carried here so the cards are read with them: the *Methods in Enzymology* ARTS
chapter is closed access and was not read; the FRIGG text read was the bioRxiv preprint behind the mSystems
DOI; `arts.ziemertlab.com` and `arts-db.cs.uni-tuebingen.de` are outside the sandbox allowlist, so the ARTS
bundle size is the README's figure, not a measurement; MARDy and AFRbase were verified as published resources
but not as maintained, licensed assets; Resfams' own licence could not be read from a primary source (which is
why T690 uses antiSMASH's installed copy and vendors nothing); the Resfams scans are single-dataset probes
that establish the *mode* of failure robustly but whose rates are not population estimates; and "SoluPlatform",
which the user named, could not be identified as an existing protein-solubility tool - §6 of the effector
review argues that solubility prediction answers the wrong question for effector annotation in any case.
