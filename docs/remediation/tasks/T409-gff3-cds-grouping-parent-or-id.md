# T409 · GFF3 CDS grouping: FunSuite reads the CDS lines of a transcript by `Parent` first, the specification and upstream's `seqret` by `ID`

**Status:** todo (needs the user's decision: which key groups the `CDS` lines of a GFF3 into a coding sequence; nothing is broken on NCBI input, the two keys give the same CDS on all 9,823 genes of Af293)

**Feature:** BGC Mining (Step 1) / GFF3 inputs (follow-up of T402)

Backend · effort S · depends on: T402 · spec: GFF3 v1.26 (`ID` of "Column 9: attributes", "Parent-Child relationships", the canonical gene
of Figure 1), EMBOSS `ajfeatread.c` `featGff3FromLine` (what upstream's `seqret` does), decisions 34 and 38

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and the files listed under **Files**.

## Why this card exists (found by T402 on 2026-10-22, not changed there)

T402 made `funsuite icsbgc` read the `CDS` lines of a gene model as one CDS, through the reader the FASTA + GFF3 synthesis of the
consolidation already had (`consolidation/genome_io.py::read_gff3_gene_models`, T309), so the two tools read one GFF3 the same way.
That reader groups the lines of a coding sequence by **`Parent`** (the transcript), else by `ID`, else by the line's coordinates. The
two sources T402 was asked to follow group by **`ID`** alone:

- The GFF3 specification: "In the case of discontinuous features (i.e. a single feature that exists over multiple genomic locations)
  the same ID may appear on multiple lines. All lines that share an ID must collectively represent a single feature." Its canonical gene
  (Figure 1) gives the mRNA `mRNA00003` two CDS of different `ID` (`cds00003` and `cds00004`, "which correspond to alternative start
  codons, belong to the same mRNA"); `Parent` "can *only* be used to indicate a partof relationship".
- Upstream's conversion, EMBOSS `seqret` (`SeqretLooper.py` of Fungal_ICSBGCs), whose GFF3 reader (`featGff3FromLine`,
  `ajax/core/ajfeatread.c`) makes the lines that share an `ID` one feature (subfeatures, flagged `MULTIPLE`, written as `join(...)`) and
  attaches a child with a `Parent` to its parent, writing a child of another type (a CDS under an mRNA) as a separate feature.

They give the same CDS on NCBI input (every exon line of a CDS carries the same `ID` and the same `Parent`: Af293, 30,114 `CDS` lines,
9,823 groups either way, identical partitions) and on the published `Cluster_1` of Fungal_ICSBGCs (18 CDS, 13 joins, equal to `seqret`'s
output, T402). They differ in two cases:

1. **A transcript with several CDS of different `ID`** (the specification's `cds00003` / `cds00004`; a polycistronic or alternative-start
   annotation). By `Parent` the lines are one CDS, a chimera of two overlapping reading frames; by `ID` they are two proteins.
2. **A GFF3 that gives every exon of a transcript its own `ID`** under one `Parent` (Phytozome-style: `ID=...CDS.1;Parent=T`,
   `ID=...CDS.2;Parent=T`; `tests/test_consolidation.py::test_minus_strand_two_exon_cds_matches_biopython` pins this reading with
   `ID=c1` / `ID=c2` under `Parent=t1`). By `Parent` the exons are one CDS; by `ID` each exon is a CDS of its own, which is the T402 bug
   again (fragments scanned and translated alone), and `seqret` would make one feature per line.

Options:

- **A (recommended): keep the `Parent`-first rule** and say it in the docs as FunSuite's reading, with the two cases above named. The
  failure of B (a protein cut into exons) is the worse one and it is the common non-NCBI layout; the failure of A needs a transcript
  that encodes two proteins, which an NCBI GFF3 does not write (Af293: one CDS per mRNA, 9,823 of each); other writers' layouts were
  not surveyed.
- **B: group by `ID`, and by `Parent` only the lines that have no `ID`** (the specification's and `seqret`'s rule). Breaks the pinned
  test above and every GFF3 that numbers its exons.
- **C: group by `ID`, then join the groups of one `Parent` that do not overlap each other** (exons never overlap; two reading frames of one
  transcript do): both layouts read right, at the price of a rule that is FunSuite's own (`method: funsuite-heuristic:...`).

Also noticed, not changed: `cassis.py::_gff_attributes` is a third tokenizer of column 9. It reads the identifier of a `gene` line (or a
`CDS` line when the GFF3 has no `gene`) and does not percent-decode; an identifier with an escape is unusual, and CASSIS writes its gene
IDs to a tab table that forbids some characters (`_GENE_ID_BAD_CHARS_RE`), so it was left alone. Folding it into
`parse_gff3_attributes` is a one-line change if the user wants one tokenizer.

## Task card

Files: `src/funsuite_bgc_np/consolidation/genome_io.py` (`read_gff3_gene_models`, and its docstring, which names this card),
`tests/test_consolidation.py` (`TestGff3Values`), `tests/test_icsbgc.py`, `docs/bgc_mining.md` (§3.2 and the icsbgc section).

Do (after the user's answer): A: replace the sentence "which of the two to follow is card T409" in the docstring and in `docs/bgc_mining.md`
by the decision, and pin the two cases in `TestGff3Values` with the reading chosen. B or C: change the key in `read_gff3_gene_models`, update
the pinned test, and run the Af293 A/B of T402 (`create_records_from_fasta_gff` before/after, `funsuite icsbgc --skip-cassis` from the
GenBank and from the FASTA + GFF3).

Done when: the grouping rule of the GFF3 reader is the user's, written in its docstring and in the docs, with a test for each of the two cases.

## Outcome

(empty until the card is run)
