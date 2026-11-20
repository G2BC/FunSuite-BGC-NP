# T700 · PHI-base records with a GenBank or EMBL protein id: read their sequences through NCBI Protein

**Status:** done (branch `t700-phibase-ncbi-protein-records`, one commit on `origin/main` 65c7c282; unit tier green and a live builder-2 build, an offline rebuild with every socket refused, measurements 1 and 1b measured again and a live `funsuite phibase` search on a copy of the asset; the installed `third_party/phibase` is untouched and fails its pre-flight until `funsuite setup --tools phibase` is run; measurements 2 and 3 not repeated, see Outcome)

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

**2026-11-20, the user: "do it T700 in parallel".** This reverses the timing of 2026-11-06 below: T700 is built now, on its own, not with the next PHI-base release pin. The user knows the cost (`BUILDER_VERSION` moves to 2, every installation re-runs `funsuite setup --tools phibase`, cached `phibase` chunks are searched again). The answers of 2026-11-06 to item 4 stand.

2026-11-06, the user ("follow recommendations"):

- **When (reversed on 2026-11-20, above):** together with the next PHI-base release pin, not on its own. Alone it moves `BUILDER_VERSION` to 2, which makes every installation re-run `funsuite setup --tools phibase`
  and searches every cached `phibase` chunk again, for about 61 fungal proteins (below).
- **Item 4:** yes to both. A protein read through NCBI Protein enters the same host-track partitions as a UniProt one (its interactions carry the same host and phenotype fields), and T679's
  `same_genus` reads its records' taxids like the others.
- **When it runs:** re-run T688's measurement 1 (24 s): `phibase_transfer_calibration.json` records the checksums of the builder-1 partitions (`source.phibase.partitions.*.fasta_sha256`), so
  its floors were measured on a database without these proteins.

## Measured (2026-11-06)

On the installed asset (`third_party/phibase`, builder 1) and the pinned CSV `phi-base_v4-19_2026-02-27.csv`: of the 3,119 records `phibase.skipped.tsv` lists as `no data found`, 692 have a
`GeneLocusID` of the form `AAA00000[.n]` typed `Genbank` or `EMBL` (the card's 702 counted a few other protein shapes). By `pathogen_group`: **Bacteria 596 records (311 distinct ids),
Pezizomycotina 84 (61), other Fungi 6 (3), Oomycota 6 (2).** So the card adds at most about 61 Pezizomycotina proteins to the 8,643 Pezizomycotina records the database already reads.

## Outcome (2026-11-20)

**Scope, measured on the pinned CSV** (the card's 692 counted the exact typing `Genbank` and `EMBL`; the card's first count, 702 records and 382 identifiers, is the right one): `GeneLocusID` typed `Genbank` (683), `GenBank` (7: the same database) or `EMBL` (12) and shaped like a GenBank, EMBL or DDBJ protein accession (three letters and five or seven digits: NCBI's own table) on a record whose `ProteinID` says `no data found`: **702 records, 382 accessions** (Pezizomycotina 86 records and 63 accessions, Bacteria 604, other Fungi 6, Oomycota 6). Four records are untyped (*Melampsora*, `MLP37347`...) and are not read: nothing is guessed from a shape.

**Built.** `ncbi_protein.py` (new: the request, its cache `cache/ncbi_protein/`, the FASTA parser and `resolve_proteins`, on the polite client of `ncbi_nuccore.py`, which only gained the error body on `NuccoreError`); `phibase_db.py` (`ncbi_protein_accession`, `assemble` with a third source, `build_database(protein_client=)`, the manifest block `fetch_ncbi_protein`, four pinned counts, `BUILDER_VERSION` 2); `tests/test_setup_phibase.py` (71 tests, each well under a second, a stand-in server answering from real NCBI records) and the fixture (six more records of the release CSV, five NCBI Protein records and NCBI's real HTTP 400 body); `docs/phibase.md`, `docs/setup_assets.md`, `NOTICE`, `docs/third_party_licenses.md`, `CHANGELOG.md`, `CLAUDE.md`.

**Live build** (a copy of the installed asset, `FUNSUITE_PHIBASE_DIR` pointing at it; the main checkout's `third_party/phibase` and `third_party/taxdump` are byte for byte what they were, checked by sha256): 4 NCBI requests for the 382 accessions, 8 s in all, **381 found**, one not: `CAQ50581.2` (*Staphylococcus aureus*, Record 4785), because NCBI holds `CAQ50581.1` only; it stays in `phibase.skipped.tsv` with the reason. **11,321 proteins (10,940 + 381), 21,690 of 24,122 records** (7,881 of 8,643 Pezizomycotina), plant 6,219, animal 5,103, `host_dual` 80; 2,418 records stay without a protein. A rebuild with every socket refused (`socket.connect` patched to raise) read the 21 UniProt and 4 NCBI answers from the cache and wrote every file byte for byte as the first build did. `funsuite phibase` on three of the new proteins finds `CAC22481.1` and `EDK04728.1` as E2 self-hits with a same-genus verdict (the CSV's pathogen taxid is read like any other). `funsuite setup --check-only --tools phibase` passes on the copy and the installed builder-1 asset fails with "built by builder version 1, this package's is 2. Run 'funsuite setup --tools phibase'".

**Calibration, measured again on the builder-2 partitions** (`tests/benchmark/virulence_calibration.py m1` 34 s and `m1b` 263 s, 3 CPUs): plant 3,861 queries (2,463 positive; was 3,799 and 2,415), animal 585 (471; was 584 and 470), 13,401 realistic negatives (was 13,402). **Every floor, every reason a stratum has none and the adopted table are unchanged** (`TOOL_DEFAULTS["bgc_annotate"]["phibase"]["floors"]` and the policies' P19 constants are the same); what changed is the date and the sha256 of the two records (`policies.P19.release_gate.measurements`, policies 1.50.0, `TOOL_DEFAULTS` `measurement.measured_on`), the counts in the records, and the numbers of `docs/benchmarks/virulence_calibration.md` (its tables are generated from the records and checked against the old tables first). The records now say how many proteins came from NCBI Protein.

**Gates.** `ruff check src workflow tests` 0 findings; `snakefmt --check` clean (no workflow file changed); the unit tier (`pytest -m "not integration"`, tests/benchmark ignored): 14,556 passed, 2 failed, both of them `tests/test_starbase_batch.py` Ctrl-C tests that fail under load and pass alone (the known flake, re-run alone: 3 passed). No `web/` file or data-contract model changed, so the web gates were not run.

**Not done.** Measurements 2 (EffectorP, needs its environment and a clone of its data repository) and 3 (FunVFPred, 522 s) were not repeated: their records still name the builder-1 partitions (`references_sha256` 3479985d...), and their constants are the caps, which a gold set that gains a few proteins cannot lower; the PI may want them re-run with the next calibration. 27 of the 381 new proteins have the sequence of another protein of the database (23 of a UniProt-sourced one: PHI-base records one gene under both identifiers), kept as written; merging identical sequences is a decision for the user.
