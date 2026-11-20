# PHI-base 4.19: the pathogen-host interaction database FunSuite installs (T678)

The asset half of the virulence submodule (board decision 79; `effector_review.md` §5.1 and §11.4 of the pack of 2026-11-04). **T678 installs and verifies the asset (T700 added the proteins read through NCBI Protein, builder version 2); the
DIAMOND search and the annotator that turns a hit into a `phi_hit` row are T679's** (`bgc_annotate/phibase.py`, `docs/bgc_annotate.md` §32.9, `docs/data_dictionary.md` §8.J6;
the standalone `funsuite phibase`, §8 below): `phibase` and `taxdump` are in the pre-flight of BGC Annotate since T679. Code: `src/funsuite_bgc_np/phibase_db.py`. Tests:
`tests/test_setup_phibase.py` (fixtures in `tests/fixtures/phibase/`) and `tests/test_annotation_phibase.py`.

PHI-base (https://www.phi-base.org/; Urban et al. 2025, *Nucleic Acids Res.* 53(D1):D826-D838, doi:10.1093/nar/gkae1084; earlier doi:10.1093/nar/gkz904 and
doi:10.1093/nar/gkab1037) catalogues genes whose mutation changed the outcome of a pathogen-host interaction. A record says that a pathogen gene was
deleted or mutated and that the pathogen's virulence was `reduced`, `lost` (loss of pathogenicity), `increased`, or `unaffected` (a **tested negative**),
on which host and on what experimental evidence. It is the phenotype of a mutant, not a molecular function: it is searched by its own annotator and
never through `reference_homology` (T679's `phibase` annotator).

## 1. Commands

```bash
conda activate funsuite-bgc-np
funsuite setup --tools phibase            # taxdump is installed first (it is required); about 46 MB from GitHub, ~1 MB from UniProt, 0.2 MB from NCBI Protein, 82 MB installed
funsuite setup --check-only --tools phibase   # the pre-flight: sizes, every sha256, the DIAMOND version
# a scratch installation, anywhere:
FUNSUITE_PHIBASE_DIR=/data/phibase funsuite setup --tools phibase
```

`FUNSUITE_PHIBASE_DIR` is the asset root (default `third_party/phibase`; strict when set). The step needs `taxdump` (the pathogen and host groups are read
from the pinned NCBI Taxonomy) and the DIAMOND of `funsuite-mibig-blast`; it has no environment of its own. Setup is resumable and a rebuild is offline:
every download and every UniProt and NCBI Protein answer is kept in `<root>/cache/`. A stale installation (another builder version, another DIAMOND) is rebuilt from
the cache in about a second, with no connection. An installation of builder version 1 (before T700) fails its pre-flight and asks for `funsuite setup --tools phibase`,
which reads the 382 GenBank and EMBL protein accessions from NCBI Protein (4 requests) and rebuilds the databases from the cache (8 seconds in all on the Mac). Nothing is downloaded at run time.

## 2. What is pinned

The release is the git tag `PHIbase_release_v4.19` of https://github.com/PHI-base/data (published 2026-03-05, "PHI-base v4.19 update", Martin Urban,
2026-02-27), commit `d1170ed3e2ba59237fc797a3dd506c72b85809a8`. The URLs name the commit, so the tag cannot move them. Release notes: 168 additional
curated articles, 353 pathogen genes and 614 interactions over 4.18. Licence **CC BY 4.0** (the repository's `LICENSE`, 18,650 bytes, and GitHub's
licence field, read 2026-11-04).

| File (under `releases/` unless noted) | Bytes | sha256 |
| --- | --- | --- |
| `phi-base_v4-19_2026-02-27.csv` (the release; the repository's `phi-base_current.csv` is the same bytes) | 40,398,816 | `465082bd2d8091f6a0d9546eac6ac8d780253b1c8d1957f47a0fac7a7d9b33dd` |
| `phi-base_current.fas` (PHI-base's protein FASTA of the tagged tree) | 5,947,871 | `7612e03e119e3ff8a3ee814be28053e4f0ba2394bbf9275f7131202434387b6d` |
| `LICENSE` (repository root) | 18,650 | `7e7170e3cebf88a9f60c7b8421418323c09304da1af4d5e90f4da1dc1c8a2661` |

The FASTA is pinned because the CSV carries no sequences (its `AA sequence` column is empty in all 24,122 records). PHI-base publishes no versioned FASTA for 4.19 (the last is
4.18's); `phi-base_current.fas` is the file of the 4.19 tree. It holds 9,676 records of 9,664 accessions (headers
`<UniProt accession>#PHI:<id>#<gene>#<taxid>#<species>#<phenotype>`), every one of them in the CSV, and **covers 88 % of the 10,940 UniProt accessions the
CSV names**. In a random 300 of its accessions, 240 are identical to UniProt's current sequence, none differs and 60 are entries UniProt has since deleted
or merged: the file is also the best record of those sequences, from before UniProt removed them.

## 3. Where the other 1,657 proteins come from

The CSV names a UniProtKB accession (`ProteinID`, typed `Uniprot`) for 20,989 of its 24,122 records. The 1,276 accessions the FASTA lacks are read from
UniProt **at setup only** (`rest.uniprot.org`, `phibase_db.resolve_sequences`): UniProtKB search, 100 accessions a request (the API's limit on OR conditions),
at most two requests a second, six attempts on a busy server, `User-Agent: FunSuite-BGC-NP`. Each answer is kept as received in `<root>/cache/uniprot/` (the
request, the HTTP status, the day, the UniProt release the server states, the `X-Total-Results` it states and the body) so a rebuild opens no connection; the
manifest holds the sha256 over those files.

| UniProt says | Count (2026-11-04, release 2026_04) | Sequence taken from |
| --- | --- | --- |
| active entry | 620 | the entry (`sequence_source` `uniprotkb`) |
| deleted entry (`Not part of a reference proteome` 420, `Deleted from sequence source (EMBL)` 144, `Redundant sequence` 33, `Excluded proteome` 8, ...) | 652 | its UniParc record, which never changes (`uniparc`) |
| merged entry | 4 | the target's entry (`uniprotkb_merged`; the origin names both accessions) |
| no entry, a demerged entry, a deleted entry with no UniParc record | 0 | none: skipped with the reason |

UniParc's search was intermittently unavailable (HTTP 503 `Backend fetch failed`, and HTTP 200 with an error text from its `stream` endpoint) during the
first build; the client retries, validates the answer against `X-Total-Results` and never records an error body as an answer. A setup that still cannot
get an answer stops with the URL and is resumed by running it again: it is not a skip.

**Records with a GenBank or EMBL protein accession are read through NCBI Protein (T700, builder version 2).** 702 of the 3,119 records that say `no data found`
for the protein hold, in `GeneLocusID`, a GenBank or EMBL **protein** accession: `IdentifierTypeOfGeneLocusID` typed `Genbank` (683), `GenBank` (7: the same database) or `EMBL` (12) and
the shape of NCBI's own protein accessions (three letters and five or seven digits, an optional version; `phibase_db.ncbi_protein_accession`). They name 382 distinct accessions (Pezizomycotina:
86 records, 63 accessions; Bacteria 604 records; other Fungi 6; Oomycota 6) and are read from NCBI Protein **at setup only**: `efetch.fcgi?db=protein&rettype=fasta`,
100 accessions a request, at most 2.5 requests a second, `tool=FunSuite-BGC-NP` and the optional `email` and `api_key` only when `FUNSUITE_NCBI_EMAIL` and `FUNSUITE_NCBI_API_KEY` are set
(`ncbi_protein.py`, on the client of `ncbi_nuccore.py`). Each answer is kept as received in `<root>/cache/ncbi_protein/` (the accessions asked, the HTTP status, the day and the body; never the
email or key), so a rebuild is offline; the manifest holds the sha256 over those files (`fetch_ncbi_protein`).

* A record whose accession NCBI returns is in the database under the **versioned accession of the record NCBI returned** (`CAC22481.1`; an accession written without a version gets the latest,
  one written with a version must be that version), `sequence_source` `ncbi_protein`, `sequence_origin` naming the accession and the record's PHI-base `GeneLocusID`. Two records of one accession
  are one protein with two interactions (`EDK04728`: Records 2166 and 2169). It enters the same databases and **host-track partitions** as a UniProt protein (its interactions carry the same
  host and phenotype fields), and its pathogen's taxid is read like any other (the genus verdict of `phibase` reads it as it reads a UniProt protein's).
* On 2026-11-20 NCBI returned 381 of the 382 accessions: **381 proteins, 701 of the 702 records** (Pezizomycotina: all 86 records, 63 proteins; in `phibase_plant` 96, in `phibase_animal` 286, in
  both 1). The one it did not is **`CAQ50581.2`** (*Staphylococcus aureus*, Record 4785): NCBI holds the accession at version 1 only, and a version it does not hold is not taken for another. A record whose
  answer is missing, is another accession's (a replaced record), or holds no usable sequence stays in `phibase.skipped.tsv` with the reason and in the manifest's `fetch_ncbi_protein.unresolved`.
* An identifier that is not typed `Genbank` or `EMBL` (39 records whose identifier PHI-base typed nothing, among them 4 *Melampsora* records that look like protein accessions; the genome databases Broad, JGI ...) or is typed so but
  is no protein accession (489 records typed `Genbank`: `XM_366014`, nucleotide and RefSeq accessions, locus tags) is not read: nothing is guessed from its shape.
* **Caveat.** A check of 40 pairs where the CSV gives both a UniProt accession and a GenBank identifier found 38 identical sequences and 2 different, so the GenBank sequence is a second source with its
  own caveat, not a rename. 27 of the 381 proteins have the sequence of another protein of the database (23 of a UniProt-sourced one: PHI-base records the same gene under both identifiers in different
  records); the two are kept as written, so a hit to one is a hit to its twin at the same identity.

**Records with no sequence are listed, never dropped.** Every interaction record whose protein is not in the database is a line of `phibase.skipped.tsv`
(record id, PHI id, the `ProteinID` cell, species, group, reason) and is counted by reason in `manifest.json`:

* 3,119 records say `no data found` for the protein (848 are Pezizomycotina, 1,992 Bacteria). 701 of the 702 that hold a GenBank or EMBL protein identifier in `GeneLocusID` are read through NCBI
  Protein (above); **2,418 stay without a protein** (the one NCBI does not hold, the identifiers that are no GenBank or EMBL protein accession, and the 1,758 with no identifier at all; Pezizomycotina 762, Bacteria
  1,389, other Fungi 162, Oomycota 78, other Eukaryota 27).
* 14 records hold something that is not a UniProt accession (13 distinct cells): `A0A060VRS3n`, `AA0A7G1JTG2`, `A0A0V3MA40.1`, `SSRP_XANCP` (an entry name),
  and the pairs of accessions PHI-base writes for toxin-antitoxin systems (`Q9KML4-Q9KML3`). A typing error is not guessed at.

## 4. What is built

All in the asset root; `manifest.json` is written last.

| File | Content |
| --- | --- |
| `phibase.faa` / `phibase.dmnd` | the whole set: 11,321 proteins (FASTA id = the UniProt accession PHI-base uses, or the versioned GenBank or EMBL protein accession NCBI Protein returned for a record with no UniProt protein: `CAC22481.1`) |
| `phibase_plant.faa` / `.dmnd` | the **plant-host partition**: 6,219 proteins with at least one interaction on a plant host (NCBI Viridiplantae) |
| `phibase_animal.faa` / `.dmnd` | the **animal-host partition**: 5,103 proteins with at least one interaction on an animal host (NCBI Metazoa) |
| `phibase.refs.tsv` | `<accession>\t<json>` for every protein, read with `refhits_db.read_references` (`phibase_db.installed_references`) |
| `phibase.skipped.tsv` | one line for each interaction record with no protein, with the reason |
| `manifest.json` | release, pins, DIAMOND version, taxonomy snapshot, counts, fetch record, size and sha256 of every file |
| `cache/downloads/`, `cache/uniprot/`, `cache/ncbi_protein/` | the pinned downloads and the raw UniProt and NCBI Protein answers (45 + 1 + 0.2 MB), kept for an offline rebuild |

A protein with interactions on both kingdoms is in both partitions and flagged `host_dual` (80 proteins). A protein whose hosts are neither (an amoeba, a
fungus), none or unresolved is in the whole set only (79 proteins). The partitions exist because a blended set would silently give plant-track coverage to
animal-track queries (`effector_review.md` §11.4): a track searches its own partition.

**A reference is a protein; its phenotypes and hosts are its interactions.** Each line of `phibase.refs.tsv` is one JSON object (sorted keys):
`accession`, `sequence_source` (`phibase_fasta` 9,664, `uniprotkb` 620, `uniparc` 652, `uniprotkb_merged` 4, `ncbi_protein` 381), `sequence_origin`, `length`, `partitions`
(`["all","plant","animal"]` or a subset), `host_dual`, `gene_names`, `pathogen_species`, `pathogen_taxids` and `interactions`: one object for each record of
the CSV for that protein, with

| Field | Meaning |
| --- | --- |
| `record_id`, `phi_id` | PHI-base's record (`Record 332`) and molecular-connection id (`PHI:315`) |
| `gene`, `pathogen_species`, `pathogen_taxid`, `pathogen_taxid_current` | the pathogen as PHI-base wrote it; the taxid NCBI has now (differs when NCBI merged it; `null` when PHI-base gives none or NCBI does not know it) |
| `pathogen_group` | `Pezizomycotina`, `other Fungi`, `Bacteria`, `Oomycota`, `other Eukaryota`, `other` or `not_assessed` (`funsuite-heuristic:phibase-taxon-groups`: the first of these taxa, by NCBI taxid 147538, 4751, 2, 4762, 2759, in the lineage in the pinned NCBI Taxonomy) |
| `host_species`, `host_taxid`, `host_description`, `disease` | the host as PHI-base wrote it ("Zea mays (related: maize)" is `Zea mays`) |
| `host_kingdom`, `host_class` | `plant` (Viridiplantae 33090), `animal` (Metazoa 33208), `other` (resolved, neither) or `not_assessed` (no taxid: `Lethal pathogen phenotype`, `No host tests done`, or unknown to the taxonomy); the NCBI class-rank taxon of the host (`Mammalia`, `Insecta`, `Magnoliopsida` ...), `null` when the lineage has none |
| `phenotype` | PHI-base's `Phenotype_of_mutant` as written (`reduced virulence`, `unaffected pathogenicity`, `loss of pathogenicity`, `increased virulence (hypervirulence)`, `effector (plant avirulence determinant)`, `lethal`, `chemistry target: ...`, `enhanced antagonism`) |
| `evidence` | `Experimental_evidence` as written ("Gene deletion: full; gene complementation") |
| `pubmed_id`, `doi` | the literature PHI-base cites (`null` where it records none) |

Whitespace, including the no-break spaces PHI-base's cells carry, is the only thing cleaned. A reader of a track filters a protein's interactions by their
own `host_kingdom` (and `host_class == "Mammalia"` for the mammalian-host set); the protein-level `partitions` only say which databases hold it.

## 5. The counts, and why they differ from the review's

`phibase_db.PINNED_COUNTS` are what the pinned CSV, FASTA and NCBI Taxonomy snapshot (`taxdmp_2026-10-01`) give. **The build refuses files that do not
reproduce them** (`CountMismatch`, nothing is built), so a change of format or of taxonomy pin cannot pass. UniProt's answers are not in that list
(UniProt moves); the build records what it got.

| Count | Pinned value |
| --- | --- |
| `csv_rows_below_header` | 24,123 |
| `csv_interactions` | 24,122 |
| `csv_raw_protein_cells` | 10,968 |
| `csv_uniprot_accessions` | 10,940 |
| `csv_interactions_no_protein` | 3,119 |
| `csv_interactions_ncbi_protein_candidates` | 702 |
| `csv_ncbi_protein_accessions` | 382 |
| `csv_interactions_bad_protein_id` | 14 |
| `csv_interactions_without_pathogen_taxid` | 6 |
| `csv_species_names` | 347 |
| `fasta_records` | 9,676 |
| `fasta_accessions` | 9,664 |
| `fasta_accessions_not_in_csv` | 0 |
| `interactions_pathogen_Pezizomycotina` | 8,643 |
| `interactions_pathogen_other_Fungi` | 2,515 |
| `interactions_pathogen_Bacteria` | 12,108 |
| `interactions_pathogen_Oomycota` | 441 |
| `interactions_pathogen_other_Eukaryota` | 409 |
| `interactions_pathogen_other` | 0 |
| `interactions_pathogen_not_assessed` | 6 |
| `interactions_host_plant` | 13,390 |
| `interactions_host_animal` | 10,543 |
| `interactions_host_other` | 109 |
| `interactions_host_not_assessed` | 80 |
| `pezizomycotina_ncbi_protein_candidates` | 86 |
| `pezizomycotina_ncbi_protein_accessions` | 63 |
| `pezizomycotina_species_names` | 130 |
| `pezizomycotina_uniprot_accessions` | 4,487 |

The figures of the pack's review and of the card (T678: 24,123 interactions, 10,968 protein identifiers, 348 species, Bacteria 12,083, Pezizomycotina 8,523
over 4,447 proteins in 126 species, other Fungi 2,512, Oomycetes 432) were checked against the real file on 2026-11-04. **They reproduce exactly, and only,
from a lossy reading**: counting every row below the header (the second row is PHI-base's row of column labels, not a record: 24,123 rows, 24,122
records), reading a taxid with a trailing no-break space as missing (22 records) and a taxid NCBI has merged into another as unclassified (130
records: *Rhynchosporium commune* 914237 is now 2792576, and four more). Done that way, the file gives Pezizomycotina 8,523 / 4,447 / 126, other Fungi
2,512, Oomycetes 432, other Eukaryota 409, `effector (plant avirulence determinant)` 3,458, and 24,123 rows with 10,968 distinct `ProteinID` cells (the label row's
"Protein ID" and `no data found` among them). Two review figures stay about 5 interactions off (Bacteria 12,083 against 12,088 and "Other" 135 against 130);
that part of the review's taxonomy lookup is not reproducible from what it records. FunSuite cleans the text, follows NCBI's merges and leaves the label
row out, which is the true reading of the file: 24,122 records, 10,940 UniProt accessions, 347 named species (one record has an empty species cell, which
is the review's 348th), Pezizomycotina 8,643 interactions (4,487 proteins, 130 species names), other Fungi 2,515, Oomycetes 441.

What the review says of the animal track stands in the built database. Pezizomycotina with a mammalian host (NCBI class `Mammalia`): 373 records (the
review's 372), of which 358 have a protein; **258 distinct proteins, 182 of them with `reduced virulence` or `loss of pathogenicity`** (the review's figures),
all in `phibase_animal`. Pezizomycotina records with a protein: 7,881 of 8,643 (the 762 without are `no data found` ones; builder version 1 had 7,795, the 86 read through NCBI Protein are the difference); 6,969 on plant hosts, 859 on
animal hosts (358 on mammals; the NCBI Protein records add no mammalian-host protein). Phenotypes, all taxa: `reduced virulence` 11,814, `unaffected pathogenicity` 5,851, `effector (plant avirulence
determinant)` 3,458, `loss of pathogenicity` 1,389, `increased virulence (hypervirulence)` 1,370, `lethal` 184, `chemistry target: ...` 50, `enhanced antagonism` 4,
none recorded 2.

## 6. What T679 may rely on

* `phibase_db.database_files(partition)` names `phibase`, `phibase_plant` or `phibase_animal` (`.faa`, `.dmnd`); `check_phibase_health()` is the pre-flight and
  `installed_references(accessions)` the metadata of the proteins a search hit.
* The DIAMOND that searches must be the DIAMOND that built the databases (the manifest records `diamond_version`; the pre-flight compares it with
  `diamond version`, T487). The databases are plain `diamond makedb` output of the FASTA files, ids = accessions.
* `unaffected pathogenicity` records are in the database: a hit to a protein whose interactions are all tested negatives is evidence against a virulence
  association (T679 item 4); do not filter them out.
* The release is `manifest["release_tag"]` (`PHIbase_release_v4.19`) and `manifest["release_commit"]`; a tool run quotes them as its database version.

## 7. Known limits

* 3,119 records (13 %) have no UniProt protein; 701 of the 702 that hold a GenBank or EMBL protein id are read through NCBI Protein (builder version 2, T700), 2,418 (10 %) stay without a protein.
* The sequence of the 381 proteins read from NCBI Protein is NCBI's of the day its answer was recorded (2026-11-20; the cache holds the day): an accession written without a version gets the latest version then.
* The sequence of the 620 proteins read from UniProtKB is UniProt's of release 2026_04, not PHI-base's of 2026-02: a later setup may read another release for
  a protein UniProt has updated since (the manifest and the cache record the release). The other 10,320 are fixed by sha256 or by UniParc's immutable ids.
  The maintainers' Zenodo record of pinned data (T673) can carry the cache for exact reproducibility on a host that sets up later.
* The pathogen and host groups depend on the NCBI Taxonomy snapshot (`taxdmp_2026-10-01`); the build records its sha256 and the pre-flight refuses an
  installation made from another.
* PHI-base 5 (`ensembl/phibase5_interactions_export.csv`, 2,396 rows) is two orders of magnitude smaller than PHI-base 4 today; follow 5.x when it grows.

## 8. The search (T679)

```bash
funsuite phibase results/NC_007199.1 --host-context both --cpus 4          # a sample's BGC proteins -> results/NC_007199.1/phibase/
funsuite phibase --fasta proteins.faa -o out/ --host-context plant --organism "Fusarium graminearum" --cpus 2   # a protein FASTA, the genome named for the genus verdict
funsuite bgc-annotate results/NC_007199.1 --host-context animal --annotators phibase   # the annotator alone, beside the others in a real run
```

One DIAMOND search (`--ultra-sensitive --evalue 1e-5 --max-target-seqs 25 --max-hsps 1 --query-cover 50 --subject-cover 50`, `TOOL_DEFAULTS["phibase"]`) per partition the host
context allows: `plant` the plant-host partition, `animal` the animal-host partition, `both` and `unknown` both. The whole-set database `phibase` is not searched, so the 79
proteins whose hosts are neither plant nor animal (a fungus, an amoeba) are not found by it. A hit protein is read through `phibase.refs.tsv`: its interactions on the partition's
host kingdom, grouped by phenotype class and by whether the pathogen is of the genome's genus, give one `phi_hit` row for each group (a claim), with PHI-base's record ids, species,
hosts, evidence and PubMed ids kept in the row. A hit to a tested negative (`unaffected pathogenicity`) is a row of `polarity` `negative`, evidence against a virulence
association. See `docs/bgc_annotate.md` §32.9 for the level rule and `docs/data_dictionary.md` §8.J6 for the row.

**The level of a row (T688).** The floors that give a `phi_hit` its level are measured, on PHI-base's own proteins (a leave-one-out search with the query and its >= 95 % neighbours removed; the hits at >= 95 % to
another record measured apart), by host track, phenotype class and relation of the pathogens: `docs/benchmarks/virulence_calibration.md` is the report, `docs/bgc_annotate.md` §32.14 the specification,
`resources/virulence/phibase_transfer_calibration.json` the record. In short: on the plant track a strong phenotype is E3 from identity 0.30 and E2 for a copy of the query (>= 0.95); on the animal track and for a
tested negative no floor is reliable (E4). The numbers of this document's section 5 (24,122 records, 8,643 Pezizomycotina interactions, 4,487 UniProt accessions) are the ones the calibration reads from the CSV; its proteins are those of builder version 2 (the 63
Pezizomycotina proteins read through NCBI Protein are queries and references too; the records of measurements 1 and 1b were measured again on them on 2026-11-20 and chose the same floors).
