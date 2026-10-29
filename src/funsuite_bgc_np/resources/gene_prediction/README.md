# Step 0 · Gene Prediction: the OrthoDB v13.0 Pezizomycotina organism list (T562)

| File | Rows | sha256 | Content |
| --- | --- | --- | --- |
| `odb13_pezizomycotina_organisms.txt` | 1,425 | `f0d1faf5f41b6b29186016818e16bbb918eb1707a7dd9428637bd68c0266800f` | OrthoDB v13.0 organism ids of the Pezizomycotina partition, one per line, sorted |
| `odb13_pezizomycotina_organisms_lineage.tsv` | 1,425 | `73fa0ad8267ea3c0e351c9b7832f81d9e6e12569cbf81f3f21b5d40f670c2a61` | the same organisms with their NCBI lineage (class, order, family, genus and species names; species, genus and order taxids), for the closeness order of the related-species projection (T566) |

**What the list is.** Every OrthoDB v13.0 organism under Pezizomycotina (NCBI taxid 147538), which is not an OrthoDB level, so the
organisms were chosen from `odb13v0_species.tab.gz` and the then-current NCBI lineage. Claude Science made the selection on 2026-10-25;
it was reproduced by `funsuite setup --tools orthodb_pezizomycotina` on 2026-10-29 (16,547,483 of the 164,066,413 proteins of
`odb13v0_aa_fasta.gz`, 8,269,117,541 bytes, md5 `b5c7a3ed8ab185401e76dc6c11089494`).

**FunSuite never re-selects the organisms from the NCBI taxonomy** (board decision 65, T561 N4 option A): the list is pinned by its sha256
(`gene_prediction/evidence_sets.py`), so the partition does not drift when NCBI moves. A different list is a decision of the project, a new
pin and a new policy version, never an edit of this file. `funsuite setup` checks that every id of the list is in the release's own
`odb13v0_species.tab.gz` before it reads the 39.2 GB archive.

**The selection rule** is that of `selectClade.py` in tomasbruna/orthodb-clades (commit `3163c23f98417e20cddc5da42ce6e92ba0d18dc3`): a
record is kept when the second whitespace-separated field of its header, the OrthoDB organism id, is in this list; header and sequence
lines are copied verbatim.

**Licence and attribution.** OrthoDB data are CC-BY-4.0: Tegenfeldt F, Kuznetsov D, Manni M, Berkeley M, Zdobnov EM, Kriventseva EV.
*OrthoDB and BUSCO update: annotation of orthologs with wider sampling of genomes.* Nucleic Acids Research 53(D1):D516-D522 (2025), online
2024, doi:10.1093/nar/gkae987. This directory ships only the identifiers of the organisms and their NCBI lineage (the NCBI Taxonomy is
public); no OrthoDB sequence is shipped: `funsuite setup` builds the partition from the official files.
