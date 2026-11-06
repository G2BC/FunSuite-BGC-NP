# T697 · Clinical antifungal-resistance markers as a separate annotation, apart from BGC self-resistance

**Status:** parked (2026-11-06, the user: option (c) of question 1, the track is not built now; reopens on the user's go)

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

2026-11-06, the user ("follow recommendations"): **question 1, option (c): the track is not built now.** Questions 2 and 3 stay open until the card reopens. Option (a), asking the
FungAMR authors for a licence grant, stays open to the user and costs nothing; it is the user's to send (the only address FungAMR's README gives, `fungamr.db@gmail.com`, is for submitting
new mutations, not for licensing).

Why, from what was read on 2026-11-06 (below): the screening tool to wrap cannot see the main *A. fumigatus* azole marker, the track gives nothing for the curated-Starship batch (*cyp51A*
and *FKS1* are not cargo genes), and both the tool and its formatted database are CC BY-NC-ND 4.0.

## Read on 2026-11-06 (for the card's reopening)

From the README and `LICENSE` of `nmquijada/ChroQueTas` and the README and `LICENSE.txt` of `Landrylab/FungAMR`:

- **ChroQueTas** (the authors' screening tool; wrapping it, never re-implementing an allele call, is the project's rule) takes a genome FASTA (`-g`, GenBank also accepted) or a proteome
  (`-p`), with `-s` the species, and runs miniprot (0.14-r265), BLASTP (2.14.1+) and MAFFT (7.525). Installed from the author's conda channel (`conda install -c nmquijada chroquetas=1.0`),
  not from Bioconda; the README is for release v1.0.1 (8 May 2026), its instructions for v1.0.0.
- **It detects amino-acid changes only.** Its Limitations section lists gene duplication or loss, disruption, translocation and aneuploidy as "not considered YET", and promoter events are not
  mentioned: **TR34/TR46 in the *cyp51A* promoter would not be reported**, so question 3's promoter need is not met by the tool.
- It screens **8,285 of FungAMR's 35,792 mutations in 57 of its 95 species**; the README lists no species (`ChroQueTas.sh --list_species`), so *A. fumigatus* support is not confirmed.
- Licences: ChroQueTas and FungAMR are both **CC BY-NC-ND 4.0** (the `LICENSE` files' first line, "Attribution-NonCommercial-NoDerivatives 4.0 International"); ChroQueTas ships its own
  formatted FungAMR copy (`FungAMR_db/db-v20250811.tgz`) under the same terms. Neither page says anything more about local processing or redistribution.
- Option (b) would rest on the same footing as ANNEVO, KOfam and ConTP (a non-commercial notice at `funsuite setup`, nothing in the repository): CC BY-NC-ND 4.0 lets a user produce adapted
  material for non-commercial use as long as it is not shared, the reading BUSCO's lean install relied on (T701). This is a reading of the licence text, not legal advice.

## Outcome

(empty until the card is run)
