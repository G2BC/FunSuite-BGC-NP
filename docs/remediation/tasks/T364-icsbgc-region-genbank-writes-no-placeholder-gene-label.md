# T364 · icsbgc: its region GenBank writes no label the input did not give ("hypothetical protein", the locus tag as `/gene`)

**Status:** done (t364-icsbgc-region-files-write-no-placeholder-labels, <this commit>; 5,386 unit tests, ruff 0, real icsbgc runs base vs branch on GCF_000585535.1 (GenBank, with the real cassis.pl) and GCF_000002655.1 (GenBank and FASTA+GFF3, --skip-cassis), BiG-SCAPE 2.0.3 run for real on both region directories; the cassis.pl run of the branch reused the base's boundaries/; follow-up T402 todo)

**Feature:** BGC Mining (Step 1) / identity labels (follow-up of T310)

Backend · effort S · depends on: T310 · spec: `AGENTS.md` "Frontend Data Integrity & Mock Data Rule" (the same truthfulness for
files), decisions 34 and 38 (`gene` and `product` are identity labels, as the input gives them)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and the files listed under **Files**.

## Why this card exists (found by T310 on 2026-10-21, not changed there)

T310 stopped the web app printing "Uncharacterized protein" for a gene the input names no product, and stopped
`consolidation/genome_io.py::_cds_features_from_genes` writing `/product="hypothetical protein"` on a CDS it rebuilds. The
icsbgc wrapper still writes labels nobody recorded into the region GenBank files of its output
(`results/<sample>/icsbgc/*.gbk`, `icsbgc.export_cluster_artifacts`), checked on the T310 branch:

- `src/funsuite_bgc_np/icsbgc.py` ~686 (GenBank input) and ~769 (GFF3 input) read a CDS's product as
  `quals.get("product") or "hypothetical protein"` / `attrs.get("product", "hypothetical protein")`, and ~776 writes it back as
  `/product` on the CDS it builds from a GFF3; ~1295 writes `cds.product` on every CDS of a region file, so a CDS the input gave
  no product carries `/product="hypothetical protein"`.
- The same readers default the gene name to the locus tag (`quals.get("gene") or quals.get("Name") or locus_tag`,
  `attrs.get("gene", attrs.get("Name", locus_tag))`), and ~1287 writes it as `/gene` on the `gene` feature: a gene with no name
  gets its locus tag as a gene symbol.
- An anchor CDS (a PF05141 hit) has its `/product` replaced by `"isocyanide synthase"` (~1308), whatever the input called it; the
  call itself is already carried by `/gene_kind`, `/gene_functions` and `/sec_met_domain`. Whether upstream Fungal_ICSBGCs writes
  that product is not verified: check it before changing this point.

No result of the pipeline depends on these labels today: the consolidation takes a gene's identity from the input assembly
(`genome_io.extract_gene_identity`), and the tools that read icsbgc's region files read `/locus_tag`, `/translation` and the region
feature, not a CDS's `/product` (BiG-SCAPE 2.0.3 `genbank/cds.py`, the MIBiG search `mibig_blast.py` ~478-536). They are wrong in
the files a person opens.

## Task card

Files: `src/funsuite_bgc_np/icsbgc.py`, `tests/test_icsbgc.py`, `docs/bgc_mining.md` (the icsbgc section), `docs/data_dictionary.md`
§12 if it names the icsbgc files.

Do:
1. Keep `product` and `gene_name` as the input gives them, or `None` (the `CDSAnnotation` fields become optional), and write
   `/product` and `/gene` only when the input gave one.
2. Decide the anchor's `/product` with the upstream source in hand (keep the input's label and let `/gene_functions` carry the
   call, or keep upstream's wording if upstream writes it); never guess.
3. Tests: a CDS with no `/product` and no `/gene` in, none out, for the GenBank and the GFF3 readers.

Verify:

```bash
python -m pytest tests/test_icsbgc.py -q -m "not integration" && ruff check src workflow tests
```

Done when: no icsbgc output file carries a product or a gene name the input did not give.

## Outcome

Run on 2026-10-22 from `origin/main` 03395c26 (branch `t364-icsbgc-region-files-write-no-placeholder-labels`).

### Upstream check (the card's first step)

Fungal_ICSBGCs at `dd5d13e` (the commit the `pfam_biosynthetic.txt` pin names): the region GenBank files are `seqret`'s
conversion of the **input's own GFF3 lines** (`GffFilterer.py` cuts them by coordinates, `SeqretLooper.py` runs `seqret`,
`GBKEditor.py` repairs the header and the locations; `ReproducipleScripts.md` Step 3), and the only qualifier upstream adds is
`AddBiosyntheticFlags.py`'s `/gene_kind="biosynthetic"`. Upstream writes **no** `/product="isocyanide synthase"` (the published
`ICSBGCs/GCA_000001985.1/Cluster_1.zip`: the PF05141 anchor PMAA_034290 keeps the input's "conserved hypothetical protein"), no
`hypothetical protein` default, and no `/gene` from a locus tag (a `gene` feature carries `/locus_tag`, `/note` and `/partial`).
So all three labels were FunSuite's own and are removed, not kept.

### What changed

- `icsbgc.py`: `CDSAnnotation.gene_name` and `.product` are `str | None` (`_input_label`: the label the input wrote, `None` for none
  or an empty one) in both readers (GenBank and FASTA+GFF3); the GFF3 reader builds its CDS feature with a `/product` only when
  the GFF3 gave one; `export_cluster_artifacts` writes `/gene` on the `gene` feature and `/product` on the CDS only when there is a
  label, and no longer overwrites an anchor's `/product`: the call is carried by `/gene_kind`, `/gene_functions` and
  `/sec_met_domain`. The `region` feature (`/product="isocyanide"`, `/rules`, `/tool`, the method qualifiers) is FunSuite's record
  of the locus and is unchanged. The summary TSV/JSON and the run manifest do not read these labels and are byte-identical.
- `tests/test_icsbgc.py`: five new tests (GenBank reader, GFF3 reader, the region GenBank/GFF3 of a locus from either reader, an
  anchor with no product); they fail on the base (5 of 5) and pass on the branch.
- `docs/bgc_mining.md` (icsbgc reading table), `README.md` (icsbgc section, new bullet), the module docstring.

### Readers of icsbgc's region GenBank files

| reader | reads | affected |
| --- | --- | --- |
| BiG-SCAPE 2.0.3 (`funsuite bigscape`, the Snakemake `bigscape_clustering` rule: the only automatic reader) | a CDS's `/gene_kind`, `/sec_met`, `/translation`, `/transl_table` and location (`genbank/cds.py`); `/product` only from a `cluster` / `region` feature (`genbank/bgc_record.py`); the files carry no antiSMASH structured comment, so they are read as antiSMASH 4 records with `--force-gbk` | no |
| MIBiG search (`mibig_blast.collect_bgc_cds_proteins`) | `/locus_tag`, `/gene`, `/protein_id`, `/translation` of a file named by `RawBGC.gbk_path`; only the antiSMASH parser sets it | no (icsbgc's files are never read) |
| CoreFinder | antiSMASH `*.region*.gbk` | no |
| consolidation (`ICSBGCParser`) | the summary TSV/JSON and the manifest only | no |
| `funsuite bgc-mac` pointed at the directory | `/protein_id`, `/locus_tag`, `/gene`, `/gene_kind`, `/gene_functions`, `/translation` of a CDS, each identifier only when present; never `/product` | no (icsbgc's `/gene` was on the `gene` feature) |

### Measured (scratch `T364/out/`, base = `git archive origin/main`, branch = the worktree; the module path asserted in every run)

- **GCF_000585535.1, GenBank input, real `cassis.pl`** (MEME 4.11.2 scratch env, `--cpus 8`; the base ran `cassis.pl` for 32 min, the
  branch reused its `boundaries/`): 2 loci. Summary TSV, summary JSON, run manifest and both FASTA files byte-identical. Region
  GenBank, 36 features compared (same sequence, locations, description): `/product` of the 2 anchors `isocyanide synthase` ->
  `uncharacterized protein` (NCBI's own label, now kept) and `/gene` removed from 16 `gene` features (it was the locus tag). Nothing
  else differs.
- **GCF_000002655.1 (Af293), GenBank input, `--skip-cassis`**: the 4 anchors' `/product` is the input's, `/gene` appears only where
  the gbff names the gene (`xanB`, `icsB`).
- **GCF_000002655.1, FASTA+GFF3 input, `--skip-cassis`**: summary and manifest byte-identical; 4 anchor products
  `isocyanide synthase` -> `isocyanide synthase family protein`, `ICS-NRPS-like enzyme crmA`, `isocyanide synthase xanB`.
- **BiG-SCAPE 2.0.3, run for real on the two region directories** (`funsuite bigscape`, 2 CPUs, base and branch): the canonical
  content of the databases is identical for the CDS table (coordinates, strand, `gene_kind`, translation; 16 rows), the HSPs (20),
  the pairwise distance (1) and the record products; only the files' own hash differs.

### Found, not changed: T402

Comparing the two readers on Af293 showed the FASTA+GFF3 reader makes one CDS of every exon line (30,114 records for 9,823 locus
tags), so two of the four anchors get an exon's span and bit score (e.g. AFUA_3G13690: 358 bp / 108.8 against the GenBank
reader's 1,742 bp / 318.6), does not decode `%2C` in attribute values (503 products), and reads an NCBI CDS `Name` (the protein
accession) as the gene label. It is a loci difference, not a label one: card T402 (decision-free for parts 1 and 2, a decision for part 3).
