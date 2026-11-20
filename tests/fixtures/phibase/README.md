# PHI-base fixtures (T678, T700)

Real excerpts of the PHI-base 4.19 data, for `tests/test_setup_phibase.py`. **Licence: CC BY 4.0** (the PHI-base/data repository's `LICENSE`);
attribution: Urban et al., PHI-base (https://www.phi-base.org/), doi:10.1093/nar/gkae1084.

| File | What it is |
| --- | --- |
| `phi-base_v4-19_excerpt.csv` | The header, the row of column labels and 29 interaction records of `releases/phi-base_v4-19_2026-02-27.csv` (40,398,816 bytes, sha256 `465082bd...`) at commit `d1170ed3e2ba59237fc797a3dd506c72b85809a8` (tag `PHIbase_release_v4.19`), cut to the file's 81 named columns (the other 940 are empty), unedited. Each record is there for a case the parser must handle (`RECORDS` in the trim script): a no-break space in a protein id and in a taxid, a taxid that is a name or empty, a taxid NCBI merged, a record with no protein, two ids that are not UniProt accessions, a host that is a fungus or not tested, a protein with a plant-host and an animal-host record, proteins the FASTA lacks (active, deleted and merged in UniProt). |
| `phi-base_current_excerpt.fas` | The 13 proteins of those records that PHI-base's `releases/phi-base_current.fas` holds (5,947,871 bytes, sha256 `7612e03e...`), unedited. |
| `uniprotkb_entries.json` | The UniProtKB search results (`format=json&fields=accession,sequence,sequence_version,date_sequence_modified`) that `funsuite setup --tools phibase` got on 2026-11-04 (UniProt release 2026_04) for the other proteins: A4I0F6 and Q03456 (active), Q59PD2 (deleted, "Redundant sequence"), B8N558 (merged into A0A7U2QZR2) and its target, unedited. |
| `uniparc_records.fasta` | The UniParc record UPI000042BF9C (the sequence of the deleted Q59PD2), as UniParc's search answered it. |
| `ncbi_protein_records.fasta` | T700: the five FASTA records NCBI Protein returned on 2026-11-20 (`efetch.fcgi?db=protein&rettype=fasta`, definition lines included, unedited) for the GenBank and EMBL protein accessions of the six records that have no UniProt protein and are read through it: `CAC22481.1`, `CAI48090.1`, `EDK04728.1` (two records), `EAA49142.1` (typed `GenBank`, capital B) and `KAF5261274.1` (seven digits). The sixth accession, `CAQ50581.2` (Record 4785), is one NCBI does not hold (it holds `CAQ50581.1`). |
| `ncbi_protein_not_found_400.txt` | T700: the body NCBI sent, as received (HTTP 400, form-encoded, every letter of the message separated), on 2026-11-20 to `efetch.fcgi?db=protein&id=CAQ50581.2` alone; asked with other accessions the same accession is left out of an HTTP 200 answer. |
| `trim_phibase_fixture.py` | Cuts these files from the downloaded release files and the setup's `cache/uniprot/` and `cache/ncbi_protein/` (the 400 body was saved from one request by hand). |

Nothing here is a model, a licensed copy or a made-up value.
