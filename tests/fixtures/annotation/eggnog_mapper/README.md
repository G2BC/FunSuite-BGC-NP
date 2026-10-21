# Real eggNOG-mapper output for the eggNOG-mapper annotator (T271)

Genuine data, trimmed, not a hand-written approximation. It exists so that `eggnog_mapper`
(`src/funsuite_bgc_np/bgc_annotate/eggnog.py`) and the setup tool `eggnog` (`src/funsuite_bgc_np/eggnog.py`, spec
`docs/bgc_annotate.md` §18) are tested against what eggNOG-mapper 3.0.0-beta6 answers for real BGC proteins with the
eggNOG 7 data `funsuite setup --tools eggnog` installs, read with the taxonomy and the NCBI COG tables of that install.

## Provenance

| item | value |
| --- | --- |
| tool | eggNOG-mapper 3.0.0-beta6 (tag `v3.0.0-beta6`, commit `b3757a6`), DIAMOND 2.1.24, in a scratch build of `workflow/envs/eggnog.yaml` + `eggnog.post-deploy.sh` (2026-10-20) |
| data | eggNOG 7.0.0, data release `emapper-3.0` (`data.cgmlab.org/eggnog-mapper/emapper-3.0/data/`), fetched by upstream's `download_eggnog_data.py` and checked against the pins of `eggnog.py`; NCBI COG 2024 `cog-24.def.tab` and `cog-24.fun.tab` (`ftp.ncbi.nlm.nih.gov/pub/COG/COG2024/data/`) |
| run | `funsuite bgc-annotate --annotators eggnog_mapper --cpus 10` on the 177 BGC proteins of `NC_007199.1` (*A. fumigatus* Af293 chromosome 6, RefSeq `GCF_000002655.1`; T270's results tree), one chunk, queries named by sequence key; options of `TOOL_DEFAULTS["eggnog_mapper"]` |
| trimmed by | `python tests/fixtures/annotation/eggnog_mapper/trim_eggnog_fixture.py <results>/NC_007199.1 <eggnog data dir> tests/fixtures/annotation/eggnog_mapper` (with the funsuite package importable; the same input gives the same bytes) |

## What was kept

- `proteins.fasta`: thirteen BGC proteins, by locus tag, as the BGC Mining GenBank gives them; `bgcs.json`: their consolidated
  BGCs (BGC_001, BGC_003, BGC_007 the gliotoxin cluster, BGC_009 pyripyropene):
  - `AFUA_6G09630`, GliZ: KEGG K21546, GO "positive regulation of gliotoxin biosynthetic process", `COG_category` `S`, two
    groups of one family listed broadest first (`Zn_clus@131567|A-1*`, with a `*` mark, and `Zn_clus@2759|CTq-25`);
  - `AFUA_6G09660`, the NRPS GliP: K22118, GO "gliotoxin biosynthetic process", `COG_category` `COG1020` (NCBI: `Q`), three
    families each at cellular organisms (all three narrowest), one group in the `<cluster>|<subfamily>@<taxid>` form;
  - `AFUA_6G09690`, GliG: K22119, `COG0625` (`O`), EC `ec:2.5.1.18`, two KEGG pathways, its deepest group listed first;
  - `AFUA_6G09710`, GliA: K22134, `COG2814` (`G`), eleven GO terms;
  - `AFUA_6G09730`, GliF: K22122, a P450 whose groups run from cellular organisms to Fungi;
  - `AFUA_6G09610`, NRPS9: seven groups of three families, the narrowest at leotiomyceta;
  - `AFUA_6G09770`: six KEGG orthologs and eight EC numbers (low confidence), groups to leotiomyceta;
  - `AFUA_6G13945`, Pyr9: two KEGG orthologs, its narrowest group at Eurotiales;
  - `AFUA_6G09530`: a seed ortholog but no annotation (`.emapper.dropped`: `no_donor_orthologs`);
  - `AFUA_6G00380`: no seed ortholog at all ("searched, no row");
  - three of the five proteins of the run whose `CAZy` column is not `-`, added by T395 (decision 45) so that the
    `orthology_cazy` rows are tested on what eggNOG-mapper really wrote (the other two are GH55 and GH16 proteins):
    `AFUA_6G03570`, bglE, a GH3 beta-glucosidase (`GH3|Glycoside Hydrolase Family 3.`); `AFUA_6G09540`, an AA9 LPMO
    (`AA9|Auxiliary Activities 9.,CBM1|Carbohydrate-Binding Module Family 1.`); `AFUA_6G09780`, a GH18 chitinase
    (`CBM14|Carbohydrate-Binding Module Family 14.,GH18|Glycoside Hydrolase Family 18.`); the confidence of the
    column is `low` in all three.
- `emapper.emapper.annotations`, `.seed_orthologs`, `.dropped`: eggNOG-mapper's own rows for those queries (`query` the
  sequence key), unchanged, from the run's `bgc_annotate/raw/eggnog_mapper/<chunk>/`; of the comment lines only the
  applied-filters block and the `annotation_confidence` legend are kept (the others name the run's time, paths and
  command line).
- `go-basic.obo`: the header of the release's GO file (`data-version: releases/2026-03-25`) and the `[Term]` stanzas of
  the GO terms the rows name, each cut to its `id`, `name`, `namespace` and `alt_id` lines.
- `eggnog.taxa.db`: eggNOG's taxonomy (an ete `taxa.sqlite`: NCBI Taxonomy) cut to the 6 levels the groups name, its
  `species` table with its own schema and rows.
- `ncbi_cog/cog-24.fun.tab` (whole) and `ncbi_cog/cog-24.def.tab` (the lines of the three COGs the rows name).

## Licences

eggNOG-mapper is AGPL-3.0; the eggNOG 7 data state no licence (`docs/third_party_licenses.md` §3.4): the fixture holds
eggNOG-mapper's output for thirteen proteins (identifiers of eggNOG groups, KEGG orthologs and pathways, COG accessions, GO
terms and EC numbers, and the seed orthologs' names), not the database. The proteins are RefSeq's (NCBI, no restriction);
NCBI Taxonomy and NCBI COG are NCBI's, which places no restriction on their use; the Gene Ontology is CC BY 4.0
(geneontology.org). Recorded in `NOTICE` and `docs/third_party_licenses.md` §3.1.
