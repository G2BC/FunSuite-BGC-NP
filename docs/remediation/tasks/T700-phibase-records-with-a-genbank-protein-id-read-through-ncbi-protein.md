# T700 · PHI-base records with a GenBank or EMBL protein id: read their sequences through NCBI Protein

**Status:** todo, deferred (2026-11-06, the user: run it with the next PHI-base release pin, not alone)

**Feature:** setup (`phibase_db.py`) · virulence submodule · Python · effort S · depends on: T678

## Why this card exists

T678 builds the PHI-base 4.19 database from the records that name a UniProtKB accession. 3,119 of the release's 24,122 records say `no data found` for the protein
(848 of them are Pezizomycotina, 1,992 Bacteria); they are listed in `phibase.skipped.tsv` with that reason and not dropped. For 702 of them the CSV holds a GenBank or EMBL
**protein** identifier in `GeneLocusID` (`IdentifierTypeOfGeneLocusID` `Genbank` 690, `EMBL` 12; 382 distinct identifiers such as `CAC22481`, `EAA72509`), which NCBI Protein serves.

## Evidence

- Measured on the pinned CSV on 2026-11-04: of the 3,119 records without a protein, 1,758 have no locus id at all, 702 a protein-shaped GenBank or EMBL id (`CAC22481`) and the other 659 an id of no
  protein-shaped form (494 typed `Genbank` that are not protein accessions, 83 Broad, 8 JGI, 7 MumDB, 7 Ensembl Genomes, 6 MIPS and a few more).
- A check of the assumption "this id is the protein of the record": 7,643 pairs where the CSV gives both a UniProt accession that PHI-base's FASTA holds and a protein-shaped
  GenBank or EMBL id; 40 chosen at random were fetched from NCBI Protein (`efetch.fcgi?db=protein&rettype=fasta`): **38 sequences identical, 2 different** (`Q8DPI7`/`AAK99947`, 286
  against 282 residues; `P52496`/`CAA64457`, same length, different residues), none missing. So it is a second source with its own caveat, not a rename.

## Task

1. A second sequence source in `phibase_db.resolve_sequences`: NCBI Protein by accession (`EFetch`, batches, at most 2.5 requests a second, the `tool` and the optional `email` / `api_key` of
   `ncbi_nuccore.py`'s client, every raw answer kept in `cache/ncbi_protein/` like `cache/uniprot/`), for the records whose `ProteinID` is `no data found` and whose locus id is a GenBank
   or EMBL protein accession. The protein is keyed by the accession with its version (`CAC22481.1`), `sequence_source` `ncbi_protein`, `sequence_origin` the versioned accession.
2. A record whose NCBI answer is missing, withdrawn (`replaced by`) or a different accession stays in `phibase.skipped.tsv` with that reason.
3. `PINNED_COUNTS`, `manifest.json`, `docs/phibase.md` §3 and the CHANGELOG say how many proteins and records this adds; `builder_version` moves to 2 (the cache keeps the downloads, the rebuild is offline
   for everything already read).
4. Decide with the user whether a protein that PHI-base maps by a locus id enters the same partitions as a UniProt one (it should: the interactions carry the same host and phenotype fields), and
   whether T679's `same_genus` reads these records' taxids like the others (it can).

## Files

`src/funsuite_bgc_np/phibase_db.py`, `tests/test_setup_phibase.py`, `tests/fixtures/phibase/`, `docs/phibase.md`, `README.md`, `CLAUDE.md`, `CHANGELOG.md`, `scripts/linux_host/check_host.sh` (already reads `eutils.ncbi.nlm.nih.gov`).

## Acceptance

`funsuite setup --tools phibase` on a tree built by T678 reads the cached UniProt answers, fetches the 382 identifiers, adds their records to the databases and the metadata, and lists what NCBI could not
give; a second run opens no connection; the unit tests use a stand-in server and well under a second.

## Decided

2026-11-06, the user ("follow recommendations"):

- **When:** together with the next PHI-base release pin, not on its own. Alone it moves `BUILDER_VERSION` to 2, which makes every installation re-run `funsuite setup --tools phibase`
  and searches every cached `phibase` chunk again, for about 61 fungal proteins (below).
- **Item 4:** yes to both. A protein read through NCBI Protein enters the same host-track partitions as a UniProt one (its interactions carry the same host and phenotype fields), and T679's
  `same_genus` reads its records' taxids like the others.
- **When it runs:** re-run T688's measurement 1 (24 s): `phibase_transfer_calibration.json` records the checksums of the builder-1 partitions (`source.phibase.partitions.*.fasta_sha256`), so
  its floors were measured on a database without these proteins.

## Measured (2026-11-06)

On the installed asset (`third_party/phibase`, builder 1) and the pinned CSV `phi-base_v4-19_2026-02-27.csv`: of the 3,119 records `phibase.skipped.tsv` lists as `no data found`, 692 have a
`GeneLocusID` of the form `AAA00000[.n]` typed `Genbank` or `EMBL` (the card's 702 counted a few other protein shapes). By `pathogen_group`: **Bacteria 596 records (311 distinct ids),
Pezizomycotina 84 (61), other Fungi 6 (3), Oomycota 6 (2).** So the card adds at most about 61 Pezizomycotina proteins to the 8,643 Pezizomycotina records the database already reads.
