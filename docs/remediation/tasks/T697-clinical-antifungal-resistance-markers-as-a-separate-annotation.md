# T697 · Clinical antifungal-resistance markers as a separate annotation, apart from BGC self-resistance

**Status:** todo (planning card from decision 79, T689 D4; opens on the user's go)

**Feature:** BGC Annotate (Step 2) or a later step · a separate annotation track, never the resistance submodule (T689–T696)

The user's answer to T689 D4 (2026-11-04): clinical antifungal resistance stays out of the BGC resistance submodule, and a separate card plans
it. This is that card. It plans; it builds nothing until the user decides its open questions.

## Why this card exists

Two different phenomena share the word "resistance" (`claude_science_pack_2026-11-04/evidence/resistance_review.md` §5.1). **BGC
self-resistance** is a property of a locus: the cluster protects itself from its own product. **Clinical antifungal resistance** is a property
of a strain against a drug: *cyp51A* substitutions and the TR34/L98H-type promoter tandem repeats in *Aspergillus fumigatus*, *FKS1* hot-spot
mutations against echinocandins, *FCY1*/*FUR1* loss of function against flucytosine, and efflux overexpression. For human-pathogenic
Pezizomycotina the second is plausibly wanted, and it must never share a label, an evidence class or a role with the first.

## What the review measured (2026-11-04)

- **FungAMR** (Bédard et al. 2025, doi:10.1038/s41564-025-02084-7) is the only current resource distributed as a flat file:
  `Landrylab/FungAMR`, `FungAMR_070425.tsv`, 14.07 MB, 35,792 rows, 95 species, 359 genes, 208 drugs. Each row has a confidence score from 1
  (constructed in the susceptible background, resistance measured) to 8 (seen in a resistant isolate, not validated); a negative score is the
  same experiment showing no resistance. **21,438 rows (59.9 %) are negative**, so membership is not a resistance call.
- It is a yeast database with filamentous appendices: Pezizomycotina genera are 2,473 rows (6.9 %), *A. fumigatus* 1,508, of which *cyp51A*
  1,254.
- Its screening tool **ChroQueTas** v1.0.1 (`nmquijada/ChroQueTas`, 2026-05-08) bundles the database; neither is in Bioconda.
- **Both are CC BY-NC-ND 4.0** (read from their `LICENSE` files on 2026-11-04). NonCommercial and NoDerivatives forbid vendoring the table
  into an AGPL-3.0-or-later package and forbid shipping a reformatted or filtered copy.
- **MARDy** (Nash 2018, doi:10.1093/bioinformatics/bty321) and **AFRbase** (Jain 2023, doi:10.1093/bioinformatics/btad677) are published web
  resources whose maintenance, download format and licence could not be verified.

## Questions for the user (decide before anything is built)

1. **Licence route.** (a) Ask the FungAMR authors for an explicit licence grant (the repository invites contact); (b) the user fetches the
   table under CC BY-NC-ND and accepts its terms at `funsuite setup`, as ANNEVO's non-commercial notice works (no copy in the repository,
   nothing derived shipped); or (c) do not build the track.
2. **Scope.** *A. fumigatus* azole markers only (where FungAMR is dense), or every species FungAMR covers in Pezizomycotina.
3. **Where it runs.** An allele call needs the gene model and the promoter sequence (TR34 is a promoter insertion), not only the protein: a
   BGC Annotate annotator over every gene (Step 0 inputs already annotate every protein), or a separate step over the whole genome.

## Task (after the decision)

1. A separate feature type and evidence class (for example `clinical_resistance_marker`), never `resistance_candidate` or any type of
   T689–T696, never informing the role `resistance_immunity` or any role.
2. A row says the drug and the allele, carries FungAMR's confidence score and its sign, and is emitted only for an allele the protein or
   promoter actually carries, never because a gene is present. A negative-score allele is evidence of no effect, recorded as such.
3. The web words it apart from self-resistance (T695's wording table gains the rows), with the source's licence named.
4. Locus context recorded: a *cyp51A* call outside every BGC is a clinical marker; a CYP51 paralogue inside a BGC is T693's panel, not this.

## Files

To be named when the questions are answered.

## Decided

(empty until the user decides)

## Outcome

(empty until the card is run)
