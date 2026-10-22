# T409 · GFF3 CDS grouping: FunSuite reads the CDS lines of a transcript by `Parent` first, the specification and upstream's `seqret` by `ID`

**Status:** done (t409-gff3-cds-lines-grouped-by-id, <this commit>; decision 48 applied: the `CDS` lines of a GFF3 are grouped by `ID`, else `Parent`, else coordinates; verified by 2 changed and 10 new unit tests, all 10 of which fail on the base, the full `-m "not integration"` suite (5439 passed, 0 failed), and live A/B runs against T402 part 3's tip: Af293, *Pleurotus albidus* MPD161 and the `Cluster_1` oracle read identically; the cost of the rule was measured on a per-exon-ID rewrite of Af293; not verified: any GFF3 outside those three that writes per-exon or constant `CDS` IDs)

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

## Decided (the user, 2026-10-22, decision 48)

**Option B, against the recommendation of this card: group the `CDS` lines of a GFF3 by `ID` first, as the GFF3 specification (v1.26: "All lines that share an ID must collectively represent a single feature") and upstream's `seqret` do, instead of FunSuite's `Parent` first.** The key order is now **`ID`, then `Parent`, then the line's coordinates** (`consolidation/genome_io.py::read_gff3_gene_models`, the one reader of `funsuite icsbgc` and of the FASTA + GFF3 synthesis). What `seqret` does (`featGff3FromLine` and `featGff3Matchtable`, `ajfeatread.c`, read from the EMBOSS source) and what FunSuite now does with each case:

- **Lines that share an `ID`**: `seqret` keeps the first line as the feature, flags it `MULTIPLE` and adds the later lines as sub-features (written as `join(...)`), widening its span; it adds the later lines' other tags (not their `ID` and `Parent`) to that feature. FunSuite: one CDS, the parts in transcript order, labelled by the first line's attributes.
- **A `CDS` line with no `ID`**: `seqret` does not put it in its `ID` table, so it is a feature of its own, hung under its `Parent` (a different type from the mRNA, so not `MULTIPLE`) and written as its own `CDS`: one CDS per line. The specification allows it (an `ID` is "required for features ... that span multiple lines"). FunSuite, following the order the user gave (`ID`, then `Parent`), groups such lines by `Parent`: one CDS per transcript. **Interpretation to confirm (not in the user's words as such)**: this fallback is FunSuite's, not `seqret`'s; reading it as `seqret` does is one line (`group_id = feat_id or f"{seqid}_{start}_{end}"`), at the price of cutting every ID-less multi-exon protein into exons (the T402 bug). Measured: Af293 with its `CDS` lines stripped of their `ID` reads the same 9,823 CDS as the unmodified file; without the fallback each of its 30,114 lines would be a CDS of its own (by construction, not run).
- **Two `CDS` lines of one `ID` on different `Parent`s**: `seqret` makes them one feature (the first line's `Parent` attaches it); FunSuite: one CDS, labelled by the first line (its `Parent` chain gives the gene label). The `Parent`-first rule made two fragments, one per `Parent`.
- **One transcript, several `ID`s** (the specification's `cds00003` / `cds00004`; a GFF3 that numbers its exons): `seqret` makes one feature per `ID`; FunSuite: one CDS per `ID`.

What a FunSuite user sees, per case (tests in `tests/test_consolidation.py::TestGff3Values`, `TestFastaGffSynthesis` and `tests/test_icsbgc.py`):

| case | now | before (Parent first) |
| --- | --- | --- |
| NCBI / funannotate / `Cluster_1`: one `ID` and one `Parent` per CDS | one protein per gene | the same groups |
| the specification's canonical gene (Figure 1), `cds00003` and `cds00004` of `mRNA00003` | **two proteins** for `mRNA00003` (the figure's four CDS for the gene); in `funsuite icsbgc` two CDS with locus tags `cds00003` / `cds00004` and a note naming `mRNA00003`; in the synthesis two features with the gene's locus tag and the mRNA's `ID`, told apart by location and protein | one chimera of two overlapping frames, three CDS for the gene |
| an `ID` per exon under one `Parent` (`c1`, `c2`; `T.CDS.1`, `T.CDS.2`) | **two proteins, each exon translated alone** (the fragments `M` + `K`x19 and `W`x27 + `G`x3 of one 50-residue protein in the minus-strand test); `funsuite icsbgc` says "N transcript(s) of the GFF3 have CDS lines with more than one ID ... the CDS lines of a protein must share one ID" | one protein |
| one `ID` on two `Parent`s | one CDS | two fragments |
| no `ID` | one CDS per `Parent` | the same |

The cost of the rule on a real genome is in the Outcome (Af293 rewritten with one `ID` per exon: 30,114 CDS, 9 anchor hits, three loci back to an exon's span, and the note). `Gff3GeneModels.transcripts_with_several_cds()` and the icsbgc note are an addition of this card (the reader cannot tell numbered exons from two reading frames; the note makes the failure of the rule visible instead of silent). They change no grouping; dropping them is deleting one method, one `notes.append` and the tests that read them.

## Outcome

**What changed**
- `consolidation/genome_io.py`: `read_gff3_gene_models` keys a `CDS` line by `ID`, else `Parent`, else coordinates (the docstring names the three cases above and the data they were measured on); `Gff3GeneModels.transcripts_with_several_cds()`; the module and class docstrings.
- `icsbgc.py`: `parse_genome_inputs` adds the note for the transcripts whose `CDS` lines carry more than one `ID`; the module docstring says the key.
- Tests: `TestGff3Values` (the old "whatever their ids" test rewritten as `test_the_cds_lines_are_grouped_by_id_then_parent_then_coordinates`; new: numbered exons, one ID on two Parents, an ID and none under one transcript, the specification's canonical gene at reader level and through the synthesis with the real translations of its two reading frames, 567 and 537 residues); `TestFastaGffSynthesis` (`test_minus_strand_two_exon_cds_matches_biopython` now writes one `ID` for its two exon lines, as NCBI does; new `test_minus_strand_exons_with_an_id_each_are_two_cds_fragments` pins the other layout); `tests/test_icsbgc.py` (4 new: grouping by `ID` over two `Parent`s, the `Parent` fallback, two reading frames with the note, per-exon IDs as fragments with the note). 10 of the new or changed tests fail on the base (the `Parent`-fallback test passes on both: it pins what did not change).
- Docs: `docs/bgc_mining.md` (the T402 paragraph's key, the new T409 paragraph in §3.2 with the table of cases and the measurements). No data-contract change (no field of the report, the web types or the dictionary moved).

**Verified** (base = `git archive` of `origin/t402-part3-gff3-name-only-on-gene-lines`, branch = this worktree, `CODE:` asserted in every run; scratch `T409/` of the session)
- Reader, base vs branch, on `data/genomes/GCF_000002655.1` (Af293, 30,114 `CDS` lines) and `data/genomes/Palbidus_MPD161` (funannotate, 86,760 lines, the `ID` is `<transcript>.cds` and the exons carry their own `.exonN`): the groups are the same in number (9,823 and 13,836), in order and in parts (seqid, start, end, strand, phase of every line); only the internal key moved (`rna-XM_...` to `cds-XP_...`, `PALB_000001-T1` to `PALB_000001-T1.cds`). `create_records_from_fasta_gff` makes the same 19,646 and 27,672 features, location and every qualifier byte for byte. `transcripts_with_several_cds()` is empty for both.
- `funsuite icsbgc --skip-cassis`, base vs branch, `diff -r` empty (every file, manifest included): Af293 from the GFF3 (15 files, 4 loci), Af293 from the GenBank (15 files), *P. albidus* (no PF05141 anchor: summary, JSON and manifest only), and the integration fixture `.tests/integration/data/genomes/test_sample/test_sample.gbk` (a GenBank, so it does not read a GFF3: 1 CDS, no anchor; the FASTA + GFF3 route is covered by the three real GFF3 above and the unit tests).
- `Cluster_1` of Fungal_ICSBGCs against `seqret`'s own output (T402's comparison, rerun on the branch): 18 CDS, 13 joins, 18 of 18 equal exon parts, product and protein.
- The cost of the rule, Af293's GFF3 rewritten with one `ID` per `CDS` line (`ID=cds-XP_...1`, `.2`, ...), `--skip-cassis`: base (Parent first) 9,823 CDS, 4 anchors, the loci of the real genome; branch 30,114 CDS, 33 of them with no derivable protein, 9 anchor hits, `AFUA_3G13690` 358 bp score 108.8 (gene: 1,742 bp, 318.6), `AFUA_4G01370` 361 bp 83.6 (1,914 bp, 196.9), `AFUA_5G02660` 1,523 bp 181.2 (2,336 bp, 310.7), and the note naming 7,918 transcripts. The same file with the `CDS` lines stripped of their `ID` reads 9,823 CDS on both sides, `diff -r` empty.
- Gates: `ruff check src workflow tests` 0 findings; `python -m pytest -m "not integration" -q` 5439 passed, 86 deselected, 0 failed (3 minutes; the two test files that hold the GFF3 tests: 467 passed on the branch, 10 failed on the base). No workflow, web or contract file changed, so `snakefmt`, `snakemake -n` and the web gates do not apply.

**Not verified / noticed, not done**
- A GFF3 whose `CDS` lines all carry one constant `ID` (an invalid file: IDs must be unique) would now be read as one CDS for the whole file, where the `Parent` key read it right; `seqret` does the same. Af293 and *P. albidus* have no ID shared across `Parent`s. A guard (a note for an `ID` whose lines belong to several transcripts) is possible; not added.
- The synthesis has no notes channel, so it reads a per-exon-ID GFF3 as fragments without saying so (the note is `funsuite icsbgc`'s).
