# T364 · icsbgc: its region GenBank writes no label the input did not give ("hypothetical protein", the locus tag as `/gene`)

**Status:** todo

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

(empty until the card is run)
