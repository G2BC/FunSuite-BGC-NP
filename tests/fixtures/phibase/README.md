# PHI-base fixtures (T678)

Real excerpts of the PHI-base 4.19 data, for `tests/test_setup_phibase.py`. **Licence: CC BY 4.0** (the PHI-base/data repository's `LICENSE`);
attribution: Urban et al., PHI-base (https://www.phi-base.org/), doi:10.1093/nar/gkae1084.

| File | What it is |
| --- | --- |
| `phi-base_v4-19_excerpt.csv` | The header, the row of column labels and 23 interaction records of `releases/phi-base_v4-19_2026-02-27.csv` (40,398,816 bytes, sha256 `465082bd...`) at commit `d1170ed3e2ba59237fc797a3dd506c72b85809a8` (tag `PHIbase_release_v4.19`), cut to the file's 81 named columns (the other 940 are empty), unedited. Each record is there for a case the parser must handle (`RECORDS` in the trim script): a no-break space in a protein id and in a taxid, a taxid that is a name or empty, a taxid NCBI merged, a record with no protein, two ids that are not UniProt accessions, a host that is a fungus or not tested, a protein with a plant-host and an animal-host record, proteins the FASTA lacks (active, deleted and merged in UniProt). |
| `phi-base_current_excerpt.fas` | The 13 proteins of those records that PHI-base's `releases/phi-base_current.fas` holds (5,947,871 bytes, sha256 `7612e03e...`), unedited. |
| `uniprotkb_entries.json` | The UniProtKB search results (`format=json&fields=accession,sequence,sequence_version,date_sequence_modified`) that `funsuite setup --tools phibase` got on 2026-11-04 (UniProt release 2026_04) for the other proteins: A4I0F6 and Q03456 (active), Q59PD2 (deleted, "Redundant sequence"), B8N558 (merged into A0A7U2QZR2) and its target, unedited. |
| `uniparc_records.fasta` | The UniParc record UPI000042BF9C (the sequence of the deleted Q59PD2), as UniParc's search answered it. |
| `trim_phibase_fixture.py` | Cuts these files from the downloaded release files and the setup's `cache/uniprot/`. |

Nothing here is a model, a licensed copy or a made-up value.
