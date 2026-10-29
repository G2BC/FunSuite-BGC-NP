# Data delivered with the gene prediction pack

| File | Rows | sha256 | Content |
| --- | --- | --- | --- |
| `odb13_pezizomycotina_organisms.txt` | 1,425 | `f0d1faf5f41b6b29186016818e16bbb918eb1707a7dd9428637bd68c0266800f` | OrthoDB v13.0 organism ids of the Pezizomycotina partition (T562), one per line, sorted |
| `odb13_pezizomycotina_organisms_lineage.tsv` | 1,425 | `73fa0ad8267ea3c0e351c9b7832f81d9e6e12569cbf81f3f21b5d40f670c2a61` | the same organisms with their NCBI lineage (class, order, family, genus and species names; species, genus and order taxids), for T566's closeness order |

**Origin.** Claude Science selected these organisms on 2026-10-25, from `odb13v0_species.tab.gz` and the then-current NCBI
lineage. The selection was every OrthoDB v13.0 organism under Pezizomycotina (taxid 147538), which is not an OrthoDB
level. Selecting `odb13v0_aa_fasta.gz` records by these ids gives 16,547,483 proteins with md5
`b5c7a3ed8ab185401e76dc6c11089494` (T562 acceptance).

**Licence.** OrthoDB data are CC-BY-4.0 (Tegenfeldt et al., doi:10.1093/nar/gkae987); the NCBI Taxonomy is public.
