# T578 · Step 0: should MetaEuk's track keep the representatives its default rule suppresses? (decision card)

**Status:** todo (found by T563 on a real Starship; waits for the user)

**Feature:** Step 0 · Gene Prediction · gene prediction pack 2026-10-29 · touches T563, T559

This is a decision card. Nothing in it is decided until the user answers. The orchestrator records the answer in a `## Decided`
section of this file (date, the user's words, the option), sets the `**Status:**` line to `todo (decided <date>: ...)` and adds the board
decision to `docs/remediation/README.md`. A decision card changes no code except the one value named under Options.

## Why this card exists

T561 N5 (decided 2026-10-29) says MetaEuk runs at its default settings. One of its defaults is a rule of `reduceredundancy`
(`excludeSameStrandOverlaps`, MetaEuk 7.bba0d80): the **predictions** it writes leave out every representative that overlaps, on the same
strand, a representative with a better combined E-value, while the groups file still lists the cluster. Two E-values that underflow to 0 tie, and
the tie is broken by the lower start, so the better *bit score* can lose. The EVM protein-evidence track is built from the predictions (T563).

## Evidence

- **Starship SSB000004.1** (*Penicillium roqueforti* CBS 147310, 19,953 bp; Starbase EXP-01), searched on 2026-10-30 against the light set and the OrthoDB
  v13.0 Pezizomycotina partition with `funsuite metaeuk --cpus 4`: 10 groups, 9 predictions.
  - The representative left out: `69789_0:0007b7`, 6 exons, 11,146-15,573 on the plus strand, **2,580 bits**, E-value 0, **633 calls** from 552 OrthoDB organisms **and all 8
    light-set hits** (Swiss-Prot Fungi orthologs from *Aspergillus*, *Phaeosphaeria* and *Coccidioides*).
  - The prediction that suppressed it: `2972119_0:002091`, 4 exons, 9,836-15,561, **1,890 bits**, E-value 0, 14 organisms in its group.
  - Reproduced on a database built from the 966 proteins the run hit: the same 10 groups and 9 predictions; with `reduceredundancy --overlap 1` the predictions are 10
    and the groups are identical.
- What is not affected: the hits table and the pre-selection list every call, so the 966 OrthoDB proteins miniprot aligns include the suppressed group's.
- What is affected: `evidence/metaeuk_protein_alignments.gff3` (the EVM `PROTEIN` track) has no chain for the best-supported locus of this Starship. Whether EVM or TSEBRA
  would have chosen the 6-exon or the 4-exon model is not measured.
- Overlapping chains are normal EVM input (alignments of different proteins to one locus); EVM weighs them.

## Options

- **A (the current behaviour, MetaEuk's default settings):** keep `metaeuk_allow_same_strand_overlaps` off. The track has MetaEuk's predictions; suppressed
  representatives are recorded in the run record and the hits table. No change.
- **B:** turn it on (`TOOL_DEFAULTS["gene_prediction"]["metaeuk_allow_same_strand_overlaps"] = True`, policy version 1.3.0): `reduceredundancy --overlap 1`, so the track has every
  representative. It departs from "default settings" in one reporting option (not a search parameter: the calls and groups are identical), and EVM sees overlapping chains
  of one protein family.
- **C:** build the track from all representatives of the groups file without `--overlap 1` (the headers of the suppressed ones are in `calls.headersMap.tsv`; their exon
  scores would need MetaEuk's GFF of the calls, which the runner does not keep). Same content as B, more code; not recommended.

## Recommendation

B, because the loss is the best-scoring model and the cost is one reporting option. This card does not decide it.
