# T402 · icsbgc: its FASTA+GFF3 reader makes one CDS of every exon line, does not decode GFF3 values, and reads an NCBI CDS `Name` (the protein accession) as a gene label

**Status:** todo (part 3 needs a decision, parts 1 and 2 are decision-free)

**Feature:** BGC Mining (Step 1) / icsbgc inputs (follow-up of T364)

Backend · effort S · depends on: T364 · spec: GFF3 1.26 (one feature may span several lines that share an `ID`; attribute values are
percent-encoded), `Fungal_ICSBGCs` `ReproducipleScripts.md` Step 3 (upstream converts the GFF3 lines with `seqret`, which merges
the lines of one `ID` into one `join(...)` CDS), decisions 34 and 38

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and the files listed under **Files**.

## Why this card exists (found by T364 on 2026-10-22, not changed there)

T364 compared the two readers of `funsuite icsbgc` on the same genome, *A. fumigatus* Af293 (`GCF_000002655.1`): the GenBank
reader on `GCF_000002655.1.gbff` and the FASTA+GFF3 reader on `GCF_000002655.1_ASM265v1_genomic.fna` + `.gff` (NCBI RefSeq,
`--skip-cassis`, scratch `T364/out/skip_branch/`). Both find the same four anchors (`AFUA_3G13690`, `AFUA_5G02660`,
`AFUA_4G01420`, `AFUA_4G01370`), but the GFF3 reader's loci are not the same genes:

| anchor | GenBank reader: span, bit score | GFF3 reader: span, bit score |
| --- | --- | --- |
| `AFUA_3G13690` | 3,610,635-3,612,376 (1,742 bp), 318.6 | 3,610,635-3,610,992 (358 bp), 108.8 |
| `AFUA_5G02660` (xanB) | 696,714-699,049 (2,336 bp), 310.7 | 698,287-699,049 (763 bp), 105.4 |
| `AFUA_4G01420` | 373,174-374,814 (1,641 bp), 273.7 | 373,174-374,814 (1,641 bp), 273.7 |
| `AFUA_4G01370` | 361,058-362,971 (1,914 bp), 196.9 | 362,611-362,971 (361 bp), 83.6 |

1. **One CDS per exon line (decision-free).** `icsbgc.parse_genome_inputs` (the `elif fasta_files and gff_files` branch) turns every
   `CDS` line of the GFF3 into a `CDSAnnotation` with that line's own interval and the translation of that interval alone. An NCBI
   GFF3 writes one `CDS` line per exon (same `ID=cds-XP_...`), so the Af293 file gives **30,114 CDS records for 9,823 locus tags**
   (7,918 tags on more than one record). The PF05141 scan then runs on exon fragments (a fragment can miss the domain, and an
   anchor's bit score and locus span are the exon's, as the table shows), a delimited locus lists a gene several times, and the
   region files hold one fragment of a multi-exon gene. Upstream does not do this: its `seqret` conversion merges the lines of
   one `ID` into one `join(...)` CDS (the published `Cluster_1.zip` of GCA_000001985.1 has `CDS join(complement(3909..4440),...)`).
   `consolidation/genome_io.py::create_records_from_fasta_gff` already groups the lines of one gene model (compound location in
   transcript order, `codon_start` from the first phase): reuse that, do not write a second grouping.
2. **GFF3 attribute values are not percent-decoded (decision-free).** The same branch splits `attr_s` on `;` and `=` and keeps the
   value as written: 503 of the 30,114 products carry an escape (`Pfs%2C NACHT and Ankyrin domain protein`), and the region files
   and the locus GFF3 write it so. GFF3 says `%2C`, `%3B`, `%3D`, `%26`, `%09` are escapes for `,`, `;`, `=`, `&` and tab. The
   locus GFF3 icsbgc writes encodes only `;` and `=` (`str.replace`): encode the same set the spec lists, decode on reading.
3. **A GFF3 `Name` is read as a gene label (decision needed).** The reader takes `gene`, else `Name`, as the gene label
   (`CDSAnnotation.gene_name`, then the `gene` feature's `/gene`), the order of `genome_io.GENE_NAME_QUALIFIERS`
   (`gene`, `gene_name`, `Name`, `gene_synonym`). On an NCBI GFF3 a `CDS` line's `Name` is the **protein accession**
   (`Name=XP_077660621.1`), not a gene name: of the 30,114 records, 25,333 have `Name == protein_id`. So the GFF3 reader of
   the Af293 run writes `/gene="XP_077660621.1"` for `AFUA_3G13690` and `AFUA_4G01370`, where the GenBank reader on the same
   genome writes no `/gene` (the gbff names neither gene). Upstream's `seqret` turns `Name` into `/note="*Name XP_..."`, never
   `/gene`. The convention is the project's, not icsbgc's: the consolidation's `extract_gene_identity` and the FASTA+GFF3
   synthesis of T309 (`create_records_from_fasta_gff`, `qualifiers["gene"] = merged_attrs["Name"]`) read it the same way
   (data dictionary §3 lists `Name (GFF3)` among the `gene_name` sources). Options: **A** (recommended for icsbgc and for the
   synthesis, which build their `gene` label from a CDS line) read `Name` only from a `gene` feature line, never from a `CDS`
   line, so a protein accession is never a gene symbol; **B** keep the convention and say in the docs that a GFF3 `Name`
   is the label the input gave, whatever it names. Change the consolidation reader and the synthesis in the same card if A is
   chosen, or the same genome gets two gene names in two outputs.

## Task card

Files: `src/funsuite_bgc_np/icsbgc.py` (`parse_genome_inputs`, the GFF3 branch; `export_cluster_artifacts` for the GFF3 encoding),
`src/funsuite_bgc_np/consolidation/genome_io.py` (reuse the grouping; part 3 option A only), `tests/test_icsbgc.py`,
`docs/bgc_mining.md` (the icsbgc section), `docs/data_dictionary.md` §3 / §12 (part 3 option A only).

Do:
1. Group the GFF3 `CDS` lines of one `ID` (or `Parent`) into one `CDSAnnotation`: compound location in transcript order, translation
   of the joined sequence (`/codon_start` from the first phase), the one locus tag, the labels of the first line. A gene model
   whose parts lie on both strands, or whose strand column is `.` / `?`, stays skipped and counted (T183). Test: two `CDS` lines of
   one `ID` give one CDS whose protein is the two exons' (with an intron between them in the FASTA), on both strands.
2. Percent-decode attribute values when reading and encode the spec's reserved set when writing the locus GFF3. Test: `product=a%2C b`
   reads as `a, b` and is written back as `a%2C b`.
3. Part 3 after the user's answer.

Verify:

```bash
python -m pytest tests/test_icsbgc.py -q -m "not integration" && ruff check src workflow tests
# real check: the GBK and the GFF3 route of Af293 must give the same four anchors with the same spans and scores
funsuite icsbgc <dir with GCF_000002655.1.gbff> --skip-cassis --output-dir $SCRATCH/a   # scratch, never the results/ of the checkout
funsuite icsbgc <dir with the .fna + .gff>      --skip-cassis --output-dir $SCRATCH/b
diff <(cut -f4-9 $SCRATCH/a/icsbgc/*_ics_summary.tsv | sort) <(cut -f4-9 $SCRATCH/b/icsbgc/*_ics_summary.tsv | sort)
```

Done when: the two routes give the same loci on Af293, no product or gene value carries a `%xx` escape, and (part 3) the answer is applied
everywhere the project reads a GFF3 label.

## Outcome

(empty until the card is run)
