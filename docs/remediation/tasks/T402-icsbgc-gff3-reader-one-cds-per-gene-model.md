# T402 · icsbgc: its FASTA+GFF3 reader makes one CDS of every exon line, does not decode GFF3 values, and reads an NCBI CDS `Name` (the protein accession) as a gene label

**Status:** done (parts 1 and 2: t402-icsbgc-gff3-reader-merges-exons-and-decodes-escapes, 60cc1a91; part 3: t402-part3-gff3-name-only-on-gene-lines, <this commit>; part 3 verified by the unit tests (new and changed, which fail on the part-2 tip) and by real runs of `funsuite icsbgc` (`--skip-cassis` and with the real cassis.pl tables), `create_records_from_fasta_gff` and `funsuite consolidate --only icsbgc` on Af293, GenBank and FASTA+GFF3, before and after; the GenBank route is byte-identical to before and the two routes now give the same region files, feature by feature, but for the sample name); follow-up T409 todo (Parent or ID as the grouping key, a decision)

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

## Decided (the user, 2026-10-22, decision 47)

Part 3, option A (the recommendation): **a GFF3 `Name` is a gene label only on a `gene` line, never a CDS's (an NCBI CDS `Name` is the protein accession), in icsbgc and every other FASTA+GFF3 reader together.** Implemented as:

- One function, `consolidation/genome_io.py::gff3_gene_label(models, parts, locus_tag)`, called by `funsuite icsbgc` (`parse_genome_inputs`) and by the FASTA + GFF3 synthesis (`create_records_from_fasta_gff`): the label is the `gene` attribute (the CDS line, else its mRNA, else its gene: an explicit symbol; NCBI writes it on the lines of a gene that has one), else the `Name` of the `gene` line the CDS belongs to (`Gff3GeneModels.ancestors`: the `Parent` chain, cycle-safe), never the `Name` of a `CDS` or `mRNA` line. `Gff3GeneModels.parents` now holds `Gff3ParentLine(feat_type, attrs, texts)`.
- The consolidation's identity extraction follows (`extract_gene_identity`): the `Name` of the `gene` feature is read, the CDS's is not. The synthesis does not copy a CDS or mRNA `Name` to the records it builds (`IDENTITY_QUALIFIERS` still lists `Name`, so a GenBank `gene` feature keeps it on export). The icsbgc GenBank reader reads `/gene` alone.
- **Interpretation to confirm (not in the user's words):** a gene-line `Name` that only repeats the gene's own `locus_tag` or `ID` (or the CDS's locus tag) is the identifier again and gives no label (`name_repeats_identifier`, the one place). NCBI writes the locus tag as the `Name` of a gene that has no symbol (Af293: 8,506 of 10,085 gene lines; the other 1,579 have a symbol, repeated as `gene=`), and the GenBank of the same genome writes no `/gene` for them (T364: "no locus tag as a gene symbol"). Without this rule the FASTA+GFF3 route would write `/gene=<locus tag>` on 25 of the 36 genes of Af293's four loci (20 of the 31 distinct genes) where the GenBank route writes none, and the two routes would still differ, the goal of the decision. Reading the decision literally (any gene-line `Name` is a label) is a one-line change: drop the `name_repeats_identifier` calls in `gff3_gene_label` and `extract_gene_identity`.
- Not changed, on purpose: the identifier chains, which pick a gene's key, not its name (`locus_tag`, else `ID`, else `Name` for icsbgc's locus tag of a CDS with neither; `cassis._GFF_ID_ATTRIBUTES` / `_GENBANK_ID_QUALIFIERS`, `starfish._GENE_ID_QUALIFIERS`, InterProScan's rule, `export_cluster_genbanks`' fallback tag of a CDS with no locus tag). "Keep `locus_tag` / `ID` handling as is."

## Outcome

Parts 1 and 2 are done on branch `t402-icsbgc-gff3-reader-merges-exons-and-decodes-escapes` (off T364's tip `f35b166f`); part 3 is not
implemented and nothing that reads a GFF3 `Name` as a gene label was touched.

**What changed**
- `consolidation/genome_io.py` is the one home of GFF3 reading: `read_gff3_gene_models` (the phase 1 of `create_records_from_fasta_gff`, moved
  as it was: the `CDS` lines grouped by `Parent`, else `ID`, else coordinates), `gff3_cds_location` (the parts in transcript order and the
  first part's phase, moved out of the synthesis), `parse_gff3_attributes` / `parse_gff3_attribute_texts`, `gff3_decode_value` (the new
  decoder, GFF3 v1.26: a run of `%XX` is UTF-8, one that is not stays as written) and `gff3_attribute_value` (the encoder T195 put in
  `etl.py`, moved here, still importable from `etl`). The synthesis and `funsuite icsbgc` read a GFF3 through them: never two parsers.
- `icsbgc.parse_genome_inputs` makes one `CDSAnnotation` per gene model (the span of the whole gene, a `join` location, the protein of the
  joined parts from the first part's phase through `derive_cds_translation`), takes its labels from the first line, and says what it skips
  (`GenomeData.notes`): parts on both strands, a strand column that is not `+` / `-`, parts on more than one record; a CDS with no
  derivable protein (an in-frame stop) is kept and not scanned, and said. The locus GFF3 writes values with `gff3_attribute_value` (`%`, `;`
  `=` `&` `,` and the control characters), not the two `str.replace` of before.
- Tests: 8 new in `tests/test_icsbgc.py`, 9 cases (one CDS per gene on both strands and in either line order, the phase, GenBank vs GFF3 reader
  parity, reader vs synthesis parity, the strand / record / stop notes, the decoded labels, the decode-encode round trip in the locus
  files; all 9 cases fail on the base) and 23 cases in `tests/test_consolidation.py::TestGff3Values`. Docs: `docs/bgc_mining.md` (icsbgc section, §3.2),
  `docs/data_dictionary.md` (`gene_name`, `product`), the `icsbgc.py` and `genome_io.py` docstrings.

**Verified (Af293 `GCF_000002655.1`, copies under the session scratchpad `T402/`)**
- Reader: base 30,114 CDS for 9,823 locus tags (7,918 tags on more than one record), 503 products with a `%2C`; branch 9,823 CDS, one per
  tag, no escape left. Against the GenBank reader, every one of the 9,823 CDS has the same contig, span, strand, protein id and protein
  sequence (4 products differ by the whitespace of a GenBank line wrap).
- `--skip-cassis`, base -> branch, FASTA+GFF3: `AFUA_3G13690` 3,610,635-3,610,992 (358 bp) 108.8 -> 3,610,635-3,612,376 (1,742 bp) 318.6;
  `AFUA_5G02660` 698,287-699,049 (763) 105.4 -> 696,714-699,049 (2,336) 310.7; `AFUA_4G01420` unchanged 373,174-374,814 273.7;
  `AFUA_4G01370` 362,611-362,971 (361) 83.6 -> 361,058-362,971 (1,914) 196.9. `diff <(cut -f4-9 ...)` of the GenBank and the FASTA+GFF3
  summaries is empty, and so are columns 2 to 23 (E-values included). The GenBank route is byte-identical to the base (summary, JSON,
  `.gbk`, `.fna`) except the locus `.gff`, where a comma of `/sec_met_domain` is now `%2C`.
- With the real cassis.pl (4 anchors, FASTA+GFF3): same borders, the loci hold 11 / 8 / 12 / 5 genes where the fragments gave 30 / 20 / 30 /
  14 records, 27 flanking genes searched against Pfam instead of 76 (`Z` 9,823 instead of 29,716); the GenBank route (cassis tables reused
  from this run) gives the same summary and region files, feature by feature, but for `/gene` (part 3: 25 genes whose GFF3 `Name` is
  their protein accession) and the sample name.
- Upstream: seqret itself is not installed here. Its GFF3 reader was read in the EMBOSS source (`ajfeatread.c`: lines with the same `ID` are
  one feature, `join(...)` on output, values percent-decoded) and the published `Cluster_1` (GFF3 in, GenBank out) was compared with the
  reader: 18 CDS (13 joins) vs seqret's 18 (13 joins), 18 / 18 equal exon parts, products (48 `%2C` in that GFF3, decoded) and proteins; the base
  reader gave 51 CDS.
- The synthesis (`create_records_from_fasta_gff`), base vs branch on Af293: 19,646 features, 164 differ, all and only by the 169 `%2C` now
  decoded.

**Found, not decided (card T409):** the shared reader groups by `Parent` first (the T309 rule, pinned by
`test_minus_strand_two_exon_cds_matches_biopython`); the specification and `seqret` group by `ID`. Identical on Af293 (9,823 groups either
way); different for a transcript with two CDS of different `ID` and for a GFF3 that numbers its exons.

### Part 3 (2026-10-22, branch `t402-part3-gff3-name-only-on-gene-lines`, off the tip of parts 1-2)

**What changed**
- `consolidation/genome_io.py`: `gff3_gene_label`, `Gff3ParentLine`, `Gff3GeneModels.ancestors`, `name_repeats_identifier`; the synthesis writes `/gene` from the label and no longer copies a `Name`; `extract_gene_identity` reads a `Name` on the gene feature only. `icsbgc.py`: the GFF3 branch calls `gff3_gene_label`; the GenBank branch drops its `quals.get("Name")`; the module docstring says so.
- Tests: `tests/test_consolidation.py` (`TestGff3GeneLabel`, 6 tests and 3 parametrized cases; `test_a_name_is_a_gene_label_only_on_the_gene_feature`; two assertions updated), `tests/test_icsbgc.py` (the labelled GFF3/GenBank fixtures gain an accession-only CDS, a gene-line label and an mRNA with an accession; the reader parity test now compares `gene_name`; `test_the_region_files_of_the_two_readers_are_the_same_feature_by_feature`; `test_a_gene_line_name_that_is_a_symbol_reaches_the_region_files`). 18 of the new or changed tests fail on the part-2 tip.
- Docs: `docs/data_dictionary.md` (`gene_name`, §12 note), `docs/bgc_mining.md` (§3.2 labels and the new paragraph on gene labels, the icsbgc T402 paragraph).

**Verified (Af293 `GCF_000002655.1`, copies under the session scratchpad `T402c/`; base = the tip of parts 1-2 from `git archive`, branch = this worktree, `CODE:` asserted in every run)**
- `funsuite icsbgc` `--skip-cassis` and with the real cassis.pl tables (the `boundaries/` of the part-2 run, cloned into each output; cassis reads the `gene` lines, which this card does not touch), GenBank and FASTA+GFF3: the GenBank route is byte-identical before and after (all 15 files, manifest included); the FASTA+GFF3 route differs only in `/gene` (2 genes with `--skip-cassis`, 25 gene instances with cassis.pl, all removals of an `XP_` accession) in the region `.gbk` and `.gff` files, its summaries, JSON, FASTA and manifest are byte-identical. After, the region GenBank files of the two routes are equal feature by feature, qualifier by qualifier (16 features `--skip-cassis`, 80 with cassis.pl: sequence, type, location and every qualifier), the region FASTA equal (the NCBI `.fna` is soft-masked), the locus GFF3 attributes equal, the summary equal but for the file-name column. Before: 2 and 25 `/gene` differences.
- `create_records_from_fasta_gff` + `extract_gene_identity` over all 9,823 CDS: `gene_name` was an `XM_` accession (the mRNA's `Name`) for 9,823 of 9,823; it is now `null` for 8,422 and the symbol for 1,401, equal to the native GenBank's for 9,823 of 9,823 (before: 0).
- `funsuite consolidate --only icsbgc --skip-corefinder --skip-bigscape --skip-mibig-blast` on the four loci (31 genes, 3 BGCs): GenBank route and FASTA+GFF3 route give the same `gene_name`, `product`, coordinates and strand for 31 of 31 genes (before: 31 of 31 differed in `gene_name`, the 11 symbols lost); the GenBank route is unchanged; the whole-assembly `fungi_bgc_consolidated.gbk` of the FASTA+GFF3 route had 19,646 `/gene="XM_..."` and 9,823 `/Name=` and has 0 of each.

