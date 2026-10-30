# T584 · Step 0 `combined`: a TSEBRA fragment blocks a full-length model that more predictors and the protein evidence support (decision card)

**Status:** done (decided 2026-10-30: option B; built in `rescue.combine` by T559, tested, shown on SSB000004.1 locus 7169-8815: the full 1,536-nt model replaces the 255-nt fragment)

**Feature:** Step 0 · Gene Prediction · gene prediction pack 2026-10-29 · touches T559

This is a decision card. Nothing in it is decided until the user answers. A decision card changes no code.

## Finding

T559 follows the card: the rescue only fills loci the consensus left **empty**. TSEBRA v1.1.2.5 with its own default configuration keeps a multi-exon transcript only if
every intron has a hint (`intron_support` 1.0) and always keeps a transcript without introns. On SSB000004.1, locus 7169-8815 (minus strand):

- geneML (1371 nt CDS), Tiberius and ANNEVO (1536 nt) give a full-length model; 4 predictors agree on the locus, 3 intact miniprot alignments support it (support 5);
- TSEBRA drops those multi-exon models (not every intron has a hint) and keeps Helixer's 255-nt single-exon fragment 7169-7423 (support 2);
- the fragment is a consensus model, so the full-length models cannot enter the rescue (their locus is not empty): the final set holds the fragment plus Vipsania's 7805-8815 piece, not one gene.

The same default also keeps single-exon fragments such as a 75-nt Helixer model at 6942-7016 (flagged `single_source`).

## Options

- **A (as built, the card's rule):** the consensus always wins its locus. Fragments like the above stay; `combination.tsv` shows what was lost.
- **B:** a consensus model is displaced by an overlapping model of the pool when the rescue's preference rule ranks that model higher (supported, then more support, then longer CDS). TSEBRA still decides where its hints decide nothing.
- **C:** change TSEBRA's configuration (the card forbids FunSuite choosing its numbers; for example `intron_support` 0.2, which its README suggests when too many transcripts are filtered).

## Decided (the user, 2026-10-30)

Option B: "A consensus model is displaced by an overlapping model of the pool when the rescue's preference rule ranks that model higher (supported, then more support, then longer CDS). TSEBRA still decides where its hints decide nothing." A consensus model wins a tie on those three.

## Task (after the answer)

Record `## Decided`; T559's `rescue.combine` takes the chosen rule.
