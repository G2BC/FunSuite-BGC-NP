# Truth sets of the held-out genomes

One folder per assembly with the experimentally characterised biosynthetic gene clusters of the genome, drafted from the installed MIBiG tables and
checked primary papers.

**Review status.** Every row says `curation_status: reviewed`. The 54 rows drafted on 2026-12-02 were accepted as they stand in the review of the
sets (2026-12-07). Five rows were added during that review, from the primary papers, for four well-known clusters that MIBiG does not hold in a form
the first drafts could use, and were accepted in it: `sterigmatocystin`, `austinol_cluster_A` and `austinol_cluster_B` (*A. nidulans*), `penicillin`
(*P. rubens*) and `zearalenone` (*F. graminearum*). A row drafted later says `curation_status: auto` until it is read, and **no metric is published
on an `auto` row** (`loader.load_clusters(assembly, reviewed_only=True)` gives the reviewed rows). The review accepted the rows; it did not derive
them again: a row can still be wrong in ways the checks below cannot see (see *What was not checked*).

| folder | genome | clusters | `reviewed` | `auto` | `experimentally_bounded` | `literature_gene_set` | gene set from MIBiG | gene set from the literature | MIBiG entries left out |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `GCF_000011425.1` | *Aspergillus nidulans* FGSC A4 | 22 | 22 | 0 | 2 | 20 | 19 | 3 | 8 |
| `GCF_000149615.1` | *Aspergillus terreus* NIH2624 | 18 | 18 | 0 | 1 | 17 | 18 | 0 | 6 |
| `GCF_000240135.3` | *Fusarium graminearum* PH-1 | 11 | 11 | 0 | 0 | 11 | 10 | 1 | 8 |
| `GCF_000143535.2` | *Botrytis cinerea* B05.10 | 3 | 3 | 0 | 0 | 3 | 1 | 2 | 3 |
| `GCF_000226395.1` | *Penicillium rubens* Wisconsin 54-1255 (the assembly the calibration uses) | 5 | 5 | 0 | 1 | 4 | 4 | 1 | 2 |
| `GCF_028828025.1` | *Penicillium rubens* IBT 27055 (not used by the calibration; kept as the record of why) | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 7 |

The sixth genome of the calibration, *Aspergillus fumigatus* Af293, has its 21 rows in `tests/fixtures/af293/` (the project's regression fixture);
they were accepted in the same review.

**The *P. rubens* assembly.** The calibration uses `GCF_000226395.1`, the RefSeq assembly of Wisconsin 54-1255 (NCBI taxid 500485, locus tags
`Pc..g.....`): all five MIBiG entries of *P. rubens* are of that strain, and its set is in `GCF_000226395.1/`. `GCF_028828025.1` is strain
IBT 27055 (taxid 1108849, locus tags `N7525_...`), not Wisconsin 54-1255, and is not used: 16 of the 40 proteins of those entries are identical to a
protein of its annotation (0 of 1, 2 of 7, 2 of 7, 12 of 23, 0 of 2), so no row can be drafted there without guessing. Its folder is kept as the
record of that: `GCF_028828025.1/clusters.csv` is empty and its `not_included.csv` says why.

## Files of a folder

| file | what it holds |
| --- | --- |
| `clusters.csv` | one row per cluster; the columns are below |
| `compounds.csv` | one row per compound of a cluster: `cluster`, `compound`, `inchikey`, `key_source`, `mibig_accession`, `note` |
| `not_included.csv` | every MIBiG entry of the strain or species that is not a row, and every cluster that was dropped, with the reason |
| `mibig_entries.csv` | every MIBiG entry whose organism is the strain, the species or (for *P. rubens*) the species complex, how its organism relates to the assembly, how many of its proteins are identical to a protein of the annotation, and its disposition |
| `locus_tag_coordinates.tsv` | contig, strand, CDS extent (1-based inclusive, as the GFF3 gives them), gene symbol, `old_locus_tag` and product of every locus tag a row uses |
| `literature_genes.tsv` | only in the three folders that have a row drafted from the primary papers: one line per locus tag of such a row, with the gene the paper names, the annotation's protein, the reviewed UniProtKB entry of the gene, the locus names and the RefSeq protein that entry gives, the references of the row that entry cites, and how the entry's sequence compares with the annotation's protein |
| `locus_tags.txt.gz` | every locus tag of the assembly's RefSeq annotation (the list the unit test checks the rows against) |
| `antismash_input_dropped.tsv.gz` | only in `GCF_000143535.2` and `GCF_000226395.1`, the two RefSeq files antiSMASH 8.0.4 refuses as published: every CDS feature `tests/benchmark/derive_antismash_input.py` leaves out of the copy the calibration campaign gives antiSMASH instead (record, locus tag, protein id, location, reason, kept feature), made from the unmodified files. `tests/test_derive_antismash_input.py` checks that no gene of the draft set is lost from the copy |
| `loader.py` (this folder) | reads the files; `tests/test_truth_sets.py` checks them |

`clusters.csv` has the columns `tests/benchmark/curated_holdout_af293.py` reads (`cluster`, `contig`, `start`, `end`, `locus_tags`, `backbone_genes`,
`mibig_accession`), so the script reads a set with its optional genome arguments. It leaves out a row that says `curation_status: auto` and
says which:

```bash
PYTHONPATH=src python tests/benchmark/curated_holdout_af293.py src <tree> \
  tests/benchmark/truth_sets/GCF_000011425.1/clusters.csv <out dir> 227321 nidulans
```

## Columns of `clusters.csv` and where each comes from

| column | source |
| --- | --- |
| `cluster` | a name chosen from the compound or pathway the primary paper gives; unique in the file |
| `product`, `compounds.csv` | the compounds of the MIBiG entry (`third_party/curated_bgc/compounds.tsv`, built by `funsuite setup --tools curated_bgc`); the two literature-only rows use the compound of the primary paper's title |
| `product_class` | the biosynthetic classes of the MIBiG entry (`mibig_entries.jsonl`); empty for the two *B. cinerea* literature rows; for a `literature_gene_names` row the class of the core enzyme the primary paper names (MIBiG calls the zearalenone entry NRPS+PKS because it holds a flanking NRPS gene) |
| `backbone_genes`, `backbone_basis` | the gene or genes of the cluster's core enzyme. `mibig_module_gene`: the entry's module genes (a protein identical to one of the annotation, or a locus tag the annotation holds); `mibig_protein_name`: a mapped gene whose MIBiG protein name or gene annotation names a synthase or cyclase; `long_protein_rule`: for PKS and NRPS entries, the mapped proteins of 1,200 residues or more and at least half the longest whose RefSeq product is generic or names a synthase; `only_gene_of_entry`; `abstract_gene_symbol`: the genes the primary paper's abstract names, found by the annotation's own gene symbol; `literature_gene_names`: the synthase or prenyltransferase gene the primary paper's abstract names, placed as the row's other genes are; `not_determined` (terpene clusters whose MIBiG entry names no synthase): left empty, never guessed |
| `backbone_only` | `true` when the row has one gene: the one gene the sources give is the backbone, the cluster counts for recall only and its boundary is never scored |
| `contig`, `start`, `end` | the contig and the minimum start and maximum end of the CDS extents of the row's locus tags in the RefSeq GFF3 (1-based inclusive); the unit test recomputes them from `locus_tag_coordinates.tsv` |
| `n_genes`, `locus_tags` | the locus tags of the cluster's genes on the assembly, separated by `;` |
| `locus_tag_basis` | `exact_protein_sequence`: each MIBiG protein of the entry (`third_party/refhits/mibig.faa`) is looked up by its full sequence among the proteins of the assembly's annotation (`*_translated_cds.faa`); a unique hit gives the tag, no hit leaves the protein unmapped, several hits leave it ambiguous (listed in `ambiguous_proteins`, not used). `annotation_gene_symbol` (two *B. cinerea* rows): the genes the annotation itself names `Bcboa<n>` or `Bcaba<n>`, the names the primary papers give; no tag was taken from a position. `literature_gene_names` (the five rows added from the primary papers): the genes the primary paper names, each placed through the reviewed UniProtKB entry of that gene (see *The rows added from the primary papers*); no tag was taken from a position or from a similarity search |
| `locus_tags_complete`, `mibig_proteins`, `mibig_proteins_mapped`, `unmapped_proteins`, `ambiguous_proteins` | how many of the entry's proteins were mapped and which were not (MIBiG accession and name); the four counts are empty for a row whose gene set is not a MIBiG entry's. A row with `locus_tags_complete: false` has fewer genes than the entry (or, for `sterigmatocystin`, than the paper reports); `unlisted_genes_inside_span` counts the annotation's genes between `start` and `end` that are not in the row |
| `evidence_class` | `experimentally_bounded` only where the paper in `boundary_doi` states a boundary experiment for the gene set the row holds: the intact cluster expressed heterologously (`geodin`, abstract), the row's genes alone restoring production in a mutant that lacks the whole region (`penicillin`, abstract), or the genes on both sides deleted without effect (`austinol_cluster_A` and `austinol_cluster_B`, full text). Where a boundary paper's region is not the row's gene set (`terrequinone_A`: a seven-gene region against five genes) or the boundary rests on expression (`pimara_8_14_15_diene`, `sterigmatocystin`, `zearalenone`) the row stays `literature_gene_set` and its `notes` or `class_basis` say so. `class_basis` states the experiment and whether it was read in the abstract or in the full text. One full text was read (Lo 2012, for the two austinol rows); everywhere else a row is `literature_gene_set` when the abstract is silent |
| `boundary_doi` | the paper that states the boundary experiment (empty for `literature_gene_set`) |
| `organism_match` | what the MIBiG entry's organism says of the assembly's strain: `strain` (the entry's NCBI taxid is the strain's), `species_level_strain_not_stated` (the entry's taxid is the species, so MIBiG does not say which strain), `strain_by_sequence_record` (a `literature_gene_names` row only: the entry is filed under the species, or under *Penicillium chrysogenum*, and the GenBank record of its locus names the strain: `zearalenone`, `penicillin`), `not_assessed` (a row with no MIBiG entry). A gene set is never taken from an entry of another strain of the species: such an entry is listed in `not_included.csv` |
| `mibig_accession`, `mibig_status` | for an `exact_protein_sequence` row, the entry (or entries) the gene set comes from; for a `literature_gene_names` row, the entry of the same cluster, named for its compounds and its references (its gene set is not the row's); only `active` entries have a protein table |
| `mibig_locus`, `mibig_locus_evidence` | the entry's own locus (sequence accession and coordinates) and the methods MIBiG records for it |
| `primary_doi`, `primary_reference`, `doi_check` | the paper that links the cluster to the compound, chosen from the entry's references (MIBiG's `legacy_references` hold wrong PubMed identifiers for some entries, so each was read, and for one entry the reference was replaced); `doi_check` records the check below |
| `other_dois` | further papers of the same cluster, checked the same way |
| `curation_status` | `reviewed`: the row was accepted in the review of the sets (2026-12-07); every row today. `auto`: a row drafted and not yet read |
| `notes` | what a reviewer should look at |

## How the checks were made (2026-12-02)

These are the checks of the 54 rows of the first drafts; the next section gives those of the five rows added in the review.

* **Organism.** Entries come from `mibig_entries.jsonl` (MIBiG 5.0rc1 pre-release as the installed tables hold it). An entry is of the strain when its
  `taxid` is the strain's, and of the species level when its `taxid` is the species' (NCBI taxdump pinned by the installed `taxdump`). An entry of
  another strain (*A. nidulans* NRRL 8112, *A. terreus* var. *terreus*) or of a sibling species (*P. chrysogenum*) is listed apart, even where some of
  its proteins are identical. Four *A. nidulans*, five *A. terreus* and six *F. graminearum* entries are species-level; of them only three became rows,
  flagged in `organism_match`: `lovastatin` (all 17 proteins identical in NIH2624), `fusarielin_H` (5 of 8) and `trichothecene_15ADON` (14 of 22), the last two with
  `locus_tags_complete: false` and their backbone gene among the mapped ones. Three more entries are named by a row added from the primary papers,
  which does not take its genes from them: the species-level entries of sterigmatocystin and zearalenone, and a penicillin entry filed under
  *P. chrysogenum*.
* **Locus tags.** The annotation of each assembly was fetched once from NCBI's FTP (`*_genomic.gff.gz`, `*_translated_cds.faa.gz`,
  `*_genomic.gbff.gz`, checked against the directory's `md5checksums.txt`) and kept outside the repository. The unit test checks every tag against
  `locus_tags.txt.gz`.
* **Agreement with MIBiG's own loci.** For 51 rows MIBiG records its locus as a sequence accession and coordinates. Where that sequence is a scaffold of the
  assembly in the same coordinate frame, the row's span (minimum start to maximum end of its tags) equals the entry's locus within 3 bp for 26 rows and
  within 1.1 kb for 21 more (a locus drawn with a margin); in four rows (`asperfuranone`, `orsellinic_acid_F9775`, `aspernidgulene`, `fusarielin_H`) the
  entry's locus is on another sequence and the coordinates cannot be compared. The span of each row is in `start` and `end`, the entry's in `mibig_locus`.
* **DOIs.** Every DOI of `primary_doi`, `boundary_doi` and `other_dois` was fetched with
  `curl -sL -H 'Accept: application/vnd.citationstyles.csl+json' https://doi.org/<doi>` and its title, first author, year and journal were compared with the
  PubMed record of the paper (title similarity of at least 0.98, same first author, same journal; the year within one, as the online and the issue year can differ); the DOI the record returns equals the DOI
  written. Re-check one with the same command.
* **InChIKeys.** From the MIBiG compound record (`key_source: MIBiG`). Where MIBiG has no structure, the key is the PubChem answer to the exact
  compound name (`PubChem (exact name)`), asked by the installed table builder and asked again here for every name used. Left empty (with a note)
  where PubChem knows no compound for the name, where two names of a cluster resolved to one key, and for `naphthopyrone`, whose name PubChem resolves to
  the parent ring system and not to the product of the *wA* gene. Several MIBiG compounds of a cluster can share a key where MIBiG draws them without
  stereochemistry; the row's `note` says so.

## The rows added from the primary papers (2026-12-07)

Five rows hold clusters whose MIBiG entry could not give the gene set: too few of its proteins are identical to a protein of the pinned annotation
(sterigmatocystin 4 of 17, zearalenone 4 of 11, penicillin 3 of 16), or the entry is retired (austinol). They are `locus_tag_basis:
literature_gene_names`, and `literature_genes.tsv` holds the evidence for each of their 41 locus tags.

* **Genes.** The genes are those the primary paper names: for austinol the 14 genes whose deletion abolished production, in two loci on two
  chromosomes, so two rows (Lo 2012, full text read in PubMed Central); for penicillin the three genes that alone restore production (van den Berg 2007,
  abstract); for zearalenone the four genes of the abstract of Kim 2005; for sterigmatocystin the genes of the paper's own sequence record (U34740.1)
  and two named by later papers of the same cluster (stcN, stcG).
* **Locus tags.** Each gene was taken to the assembly through its reviewed UniProtKB entry, fetched from the UniProt REST service
  (`https://rest.uniprot.org/uniprotkb/search?query=(gene:ausA) AND (organism_id:227321)`): the entry cites a reference of the row, and one of its
  locus names is a locus tag of the annotation (`FGSG_02395`), the annotation's `old_locus_tag` without its version (`AN8383`), or the tag with the
  prefix of the sequence submission (`PCH_Pc21g21390`). Where the entry cross-references a RefSeq protein (34 of the 40 entries), that protein is the
  annotation's protein of the same tag.
* **Sequences.** The entry's sequence was compared with the annotation's protein: identical for 36 of the 41 tags. The annotation's model of pcbAB
  is longer at both ends (3,790 residues against 3,746) and differs from the reviewed protein at seven of its first ten residues and at one residue
  further on (3,737 of the 3,745 aligned residues identical, 99.8 %). The annotation's models of the two zearalenone synthase genes are shorter than
  the reviewed proteins, and it splits ZEB1 into two gene models (`FGSG_12127`, `FGSG_02397`), so the four genes are five locus tags; every residue
  the local alignment places is identical (for PKS4, 2,213 of the model's 2,232 residues are placed).
* **Not placed.** The sterigmatocystin paper reports 25 coregulated transcripts; 19 genes are placed. The others have no reviewed entry that names a
  locus tag (stcP among them), and five annotated genes inside the span are not in the row (`locus_tags_complete: false`).
* **Strain.** The GenBank records of the MIBiG loci were read for their source strain: EF601124.1 (penicillin) states Wisconsin 54-1255, DQ019316.1
  (zearalenone) states PH-1, DQ192518.1 (the other penicillin entry) states AS-P-78, U34740.1 (sterigmatocystin) states none.
* **Compounds.** From the MIBiG compound record where its structure is the compound's; from PubChem by exact name for benzylpenicillin (MIBiG draws
  the sodium salt, whose key has another first block) and phenoxymethylpenicillin (MIBiG has no structure). MIBiG's dehydroaustinol key and PubChem's
  share the first block and differ in the stereo block.
* **DOIs.** The 15 DOIs of these rows were checked as the first drafts' were.

## What was not checked

* The full texts of the papers were not read, but one (Lo 2012, for the two austinol rows); classes rest on abstracts, and the gene set of an
  `exact_protein_sequence` row is the MIBiG entry's, not a gene set re-derived from the paper.
  Where a paper reports more genes than the entry holds (`cichorine`: seven genes against one) the row says so in `notes`.
* A MIBiG gene set can include neighbours that are not biosynthetic genes (the `isoflavipucine` entry holds `hsp78`, an elongation factor and a
  ubiquitin-conjugating enzyme); the row keeps the entry's set, and `unlisted_genes_inside_span` shows where a set has gaps.
* No tool was run: the clusters were not compared with any prediction, and a gene model that differs between MIBiG's submission and the RefSeq annotation
  leaves a protein unmapped (11 *F. graminearum*, 5 *A. nidulans* proteins), not mapped by similarity.
* Whether an entry attributed by MIBiG to the strain was experimentally characterised in that strain (`citreoviridin` is from *A. terreus* var. *aureus*,
  the proteins being identical in NIH2624) is a statement of MIBiG and the primary paper, read from the title and abstract only.
* Retired and pending MIBiG entries have no protein table in the installed tables; their clusters are in `not_included.csv`, but austinol, whose two rows
  come from its paper, and the two *B. cinerea* literature rows.
* Characterised clusters that MIBiG does not hold for these strains are not drafted, but the four added from the primary papers: the locus tags of
  any other would have to be read from the papers (`not_included.csv` lists the MIBiG entries left out and why).
* For a `literature_gene_names` row, a gene the paper names that has no reviewed UniProtKB entry is not placed, and the reviewed entry's link of a gene
  name to a locus tag is UniProt's curation, checked here by sequence and not against the paper's own tables.
