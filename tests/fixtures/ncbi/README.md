# Recorded NCBI responses for Gene Prediction's host-genome models (T564)

Genuine answers, not a hand-written approximation: the files NCBI's services returned when `funsuite host-models` looked up the host of the Starbase
exports **SSB000003.1** (*Penicilliopsis zonata* CBS 506.65, host `GCF_001890105.1`), **SSB000004.1** (*P. roqueforti* CBS 147310, `GCA_023141305.1`)
and **SSB000002.1** (*P. flavigenum* IBT14082, found by the organism name), on **2026-10-30**. The layout is the layout of the run-time cache
(`~/.cache/funsuite/ncbi/`, `src/funsuite_bgc_np/gene_prediction/ncbi_fetch.py`): every response is a file, and the `.meta.json` beside it holds the
URL asked, the date, the size and the sha256. `tests/test_host_models_ncbi.py` serves them by URL through a stand-in `urlopen` and, with `--offline`, reads
them as the cache. Card T554 builds its own regression fixtures from the same kind of recording.

| file | service (URL) | what it is |
| --- | --- | --- |
| `datasets/dataset_report/GCF_001890105.1.json` | NCBI Datasets v2 `/genome/accession/GCF_001890105.1/dataset_report` | the RefSeq assembly report: `annotation_info` (name, provider, pipeline `NCBI Eukaryotic Annotation Propagation Pipeline`, status, release date 2017-10-03) and its pairing with `GCA_001890105.1` |
| `datasets/dataset_report/GCA_001890105.1.json` | the same for the GenBank twin | `paired_accession` `GCF_001890105.1` (current): the case where RefSeq outranks GenBank |
| `datasets/dataset_report/GCA_023141305.1.json` | the same | a GenBank assembly with no paired RefSeq assembly (annotation by Utrecht University) |
| `datasets/dataset_report/GCA_002072365.1.json`, `datasets/taxon_reports/penicillium_flavigenum-9e0eb8397d.p1.json` | `/genome/taxon/Penicillium%20flavigenum/dataset_report?filters.assembly_version=current&filters.has_annotation=true&page_size=1000` | the one current annotated assembly of the species (strain IBT 14082) |
| `datasets/sequence_report/GCF_001890105.1.p1.json` | `/genome/accession/GCF_001890105.1/sequence_reports?page_size=1000` | the 246 sequences of the assembly (GenBank accession, RefSeq accession, submitter name, length): `NW_019208946.1` = `KV878371.1` = `ASPZOscaffold_43`, 59,253 bp |
| `efetch/NW_019208946.1/fasta.whole.fa` | E-utilities `efetch.fcgi?db=nuccore&id=NW_019208946.1&rettype=fasta` | the RefSeq scaffold, whole |
| `efetch/NW_019208946.1/gbwithparts.1998-59253.gb` | `efetch.fcgi?...&rettype=gbwithparts&seq_start=1998&seq_stop=59253` | the window of the scaffold with its features (20 RefSeq CDS) |
| `minimap2/SSB000003.1_on_NW_019208946.1.paf` | minimap2 2.31-r1302 `-x asm5 -c --eqx --cs -N 50 --secondary=yes` | the real placement of SSB000003.1 on that scaffold: the whole 39,936 bp, 39,936 identical, minus strand, scaffold bases 11,998-51,933 |

**The Starship itself is not here.** SSB000003.1 is the reverse complement of bases 11,998-51,933 of `NW_019208946.1`; the test rebuilds it from the scaffold and checks that its
sha256 is the `Sequence-SHA256` Starbase wrote in the export (`7f09ea5e...3cfd`). The sequences of the other two Starships are not needed by any test.

The sequence report is not trimmed (77 KB); the answers are NCBI data (no restriction on their use; see `NOTICE`). To record again: run
`FUNSUITE_NCBI_CACHE_DIR=<empty directory> funsuite host-models --assembly <export.gbk> --output-dir <dir>` and copy the files of the cache that the card's tests name.
