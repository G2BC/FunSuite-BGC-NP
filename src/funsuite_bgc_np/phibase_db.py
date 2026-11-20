"""The PHI-base 4.19 pathogen-host interaction database ``funsuite setup --tools phibase`` installs (T678, board decision 79; the
search and the annotator that reads it are T679's).

PHI-base (https://www.phi-base.org/, Urban et al.) is the manually curated catalogue of genes whose mutation changes the outcome of
a pathogen-host interaction: each record says that a pathogen gene was deleted or mutated and that the pathogen's virulence was
reduced, lost, increased or unaffected (``unaffected pathogenicity`` is a tested negative), on which host and on what experimental
evidence. It is a **phenotype of a mutant**, not a molecular function: BGC Annotate's ``phibase`` annotator (T679) transfers it as
its own feature type, never through ``reference_homology``. This module builds only the pinned, searchable asset.

**What is pinned.** The release is the git tag ``PHIbase_release_v4.19`` of https://github.com/PHI-base/data (published
2026-03-05, commit :data:`RELEASE_COMMIT`; the URLs name the commit, which cannot move). Three of its files are pinned by size and
sha256 and downloaded only by ``funsuite setup --tools phibase`` (:func:`bootstrap_phibase`) into the asset root
``FUNSUITE_PHIBASE_DIR`` (default ``third_party/phibase``), where they stay in ``cache/downloads/`` so a rebuild is offline:

* ``releases/phi-base_v4-19_2026-02-27.csv`` (40,398,816 bytes): the 4.19 release, one row for each interaction record. Its second
  row is a row of column labels (``Record ID``, ``Protein ID`` ...), not a record, so it holds 24,122 records in 24,123 rows below
  the header (the 24,123 of the pack's review counts that label row).
* ``releases/phi-base_current.fas`` (5,947,871 bytes): PHI-base's own protein FASTA (headers
  ``<UniProt accession>#PHI:<id>#<gene>#<taxid>#<species>#<phenotype>``), the sequences its curators used. It covers 9,664 of the
  10,940 UniProt accessions the CSV names (88 %): PHI-base publishes no versioned FASTA for 4.19 (the last is 4.18's), so this is the
  file the tag's tree carries. About 20 % of its accessions are entries UniProt has since deleted or merged, so it is also the best record of
  those sequences.
* ``LICENSE`` (18,650 bytes): the repository's licence text, **Creative Commons Attribution 4.0 International** (read 2026-11-04;
  GitHub's licence field says ``CC-BY-4.0`` too).

**Where the other proteins come from.** The CSV names a UniProtKB accession for 87 % of its records (``ProteinID``, 20,989 records
of 24,122; the rest say ``no data found`` or hold a typing error). The 1,276 accessions the FASTA lacks are fetched from UniProt at
setup only (:func:`resolve_sequences`, one request for each 100 accessions, at most two a second, the answer kept as received in
``cache/uniprot/``): an active UniProtKB entry gives its sequence; an entry UniProt deleted (``Not part of a reference proteome``
and similar, 652 of them) gives its UniParc record's sequence, which never changes; a merged entry gives its target's. An accession
that cannot be resolved is **recorded as skipped with the reason** (``phibase.skipped.tsv`` and the manifest), never dropped.

**A record with no UniProt accession but a GenBank or EMBL protein accession** (T700, builder version 2: 702 records, 382 distinct
accessions in ``GeneLocusID`` typed ``Genbank`` or ``EMBL``, whose ``ProteinID`` says ``no data found``; :func:`ncbi_protein_accession`)
is read through NCBI Protein (:mod:`funsuite_bgc_np.ncbi_protein`: EFetch in batches of 100 identifiers, at most 2.5 requests a second, the raw answers kept
in ``cache/ncbi_protein/``), at setup only. The protein is keyed by the accession with its version NCBI returned (``CAC22481.1``), its
``sequence_source`` is ``ncbi_protein`` and its ``sequence_origin`` names the record; it enters the same databases and host-track partitions
as a UniProt protein (its interactions carry the same host and phenotype fields) and a reader takes its pathogen's taxid like any other. A
check of 40 pairs where the CSV gives both a UniProt accession and a GenBank one found 38 identical sequences and 2 different, so this is a second source with its own
caveat. An identifier NCBI does not hold (or holds at another version) leaves its records in ``phibase.skipped.tsv`` with the reason.

**What is built** (all in the asset root, ``manifest.json`` last):

* ``phibase.faa`` / ``phibase_plant.faa`` / ``phibase_animal.faa`` and their DIAMOND databases (``.dmnd``, built with the DIAMOND
  of ``funsuite-mibig-blast``, whose version the manifest records and the pre-flight compares with the runtime's, T487): the whole set
  and its two **host-track partitions**. A protein is in ``phibase_plant`` when at least one of its interactions has a plant host
  (NCBI Viridiplantae), in ``phibase_animal`` when one has an animal host (Metazoa), and in both when it has both (``host_dual``).
  A blended set would give plant-track coverage to animal-track queries (``effector_review.md`` §11.4), so a track searches its own
  partition. An interaction whose host is neither (an amoeba, a fungus), has none (``Lethal pathogen phenotype``) or whose taxid the
  pinned taxonomy cannot resolve is in the whole set only, with ``host_kingdom`` ``other`` / ``not_assessed``.
* ``phibase.refs.tsv`` (``<accession>\\t<json>``, read with :func:`funsuite_bgc_np.refhits_db.read_references`): for each protein its
  sequence source, the partitions it is in, ``host_dual`` and **every interaction** with PHI-base's record id and PHI id, gene,
  pathogen species and taxid (the pathogen's group from the pinned NCBI lineage), disease, host species, taxid, kingdom and class
  (``Mammalia`` ...), the phenotype, the experimental evidence, the PubMed id and the DOI. A hit is a protein, so the phenotype
  and the host of each reference are read from these lists, and a partition's track reads the interactions of its own host kingdom.
* ``phibase.skipped.tsv``: one line for each interaction record whose protein is not in the database, with the reason.
* ``manifest.json``: the release, the pins, the DIAMOND version, the NCBI Taxonomy snapshot the groups were read from, the counts, the
  fetch record (UniProt release, requests, sha256 of the cached answers) and the size and sha256 of every installed file.

**Counts.** :data:`PINNED_COUNTS` are the values the pinned CSV, FASTA and NCBI Taxonomy give; the build refuses a file that does
not reproduce them (:class:`CountMismatch`), so an upstream format change cannot pass silently. The figures of the pack's review
(24,123 interactions, 10,968 protein identifiers, 348 species, Pezizomycotina 8,523 / 4,447 / 126) reproduce exactly, and only, from
a lossy reading: counting the label row as a record, a taxid with a trailing no-break space (22 rows) as missing and a taxid NCBI
has merged into another (130 records) as unclassified. FunSuite cleans the text, follows NCBI's merges and leaves the label row
out: 24,122 records, and Pezizomycotina 8,643 interactions (the table in ``docs/phibase.md`` has both readings).

A run only verifies (:func:`check_phibase_health`: sizes; ``funsuite setup`` and ``--check-only`` also compare every sha256,
:func:`phibase_deep_problems`) and searches; nothing is downloaded or built at run time.
"""

from __future__ import annotations

import csv
import hashlib
import http.client
import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

from .annotation_contract import NoUsableTranslation, normalize_translation, sequence_key
from .defaults import available_cpus
from . import ncbi_protein as ncp
from .mibig_blast import MIBIG_BLAST_ENV_FILE, MIBIG_BLAST_ENV_NAME, MIBIG_BLAST_ENV_VAR, diamond_build_problem, resolve_binary
from .ncbi_protein import PROTEIN_ACCESSION, NcbiProteinClient, ProteinCache, ProteinFetchError, ProteinResolution, resolve_proteins
from .refhits_db import PinMismatch, PinnedFile, download, fetch_pinned, read_references
from .reporting import PipelineReporter, TimeLimit, run_process
from .taxonomy import Lineage, Taxonomy
from .tool_assets import asset_root_hint, tool_asset_root
from .tool_envs import env_bin_dir, unset_variable_note

#: The ``funsuite setup`` tool, the pre-flight's name and the asset root's key (``FUNSUITE_PHIBASE_DIR``).
TOOL = "phibase"
#: Where ``funsuite phibase`` (T679) writes in a sample's results tree.
PHIBASE_DIR = "phibase"
#: The version of the parsing and building rules below: in the manifest, so a change rebuilds the database (the pre-flight asks for
#: it). Cached downloads and answers are kept, so a rebuild opens no connection. Version 2 (T700) adds the proteins read through NCBI Protein
#: (version 1 skipped their 702 records); a change of this number changes the databases, and so the cache key of every ``phibase`` chunk.
BUILDER_VERSION = "2"
SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (nothing is downloaded or built at run time)."
MANIFEST_FILE = "manifest.json"
DB_NAME = "PHI-base"
USER_AGENT = "FunSuite-BGC-NP"

# --------------------------------------------------------------------------------------------------------------------
# The release and the pins

RELEASE = "4.19"
RELEASE_TAG = "PHIbase_release_v4.19"
#: The commit the tag points at ("PHI-base v4.19 update", Martin Urban, 2026-02-27; read from the GitHub API on 2026-11-04). The
#: URLs below name it, so they cannot move with the tag.
RELEASE_COMMIT = "d1170ed3e2ba59237fc797a3dd506c72b85809a8"
#: The date in the release file's name; the tag was published on 2026-03-05.
RELEASE_DATE = "2026-02-27"
RELEASE_NOTE = (
    "PHI-base release 4.19: the release file of 2026-02-27, git tag PHIbase_release_v4.19 published 2026-03-05; its notes record "
    "168 additional curated articles, 353 pathogen genes and 614 interactions over 4.18."
)
REPOSITORY = "https://github.com/PHI-base/data"
_RAW = f"https://raw.githubusercontent.com/PHI-base/data/{RELEASE_COMMIT}"
CSV_NAME = "phi-base_v4-19_2026-02-27.csv"
#: The release file: the interaction records (read 2026-11-04: also the repository's ``phi-base_current.csv``, byte for byte).
RELEASE_CSV = PinnedFile(
    CSV_NAME,
    f"{_RAW}/releases/{CSV_NAME}",
    40398816,
    "465082bd2d8091f6a0d9546eac6ac8d780253b1c8d1957f47a0fac7a7d9b33dd",
)
#: PHI-base's protein FASTA of the tagged tree (``current``: PHI-base publishes no versioned FASTA for 4.19).
RELEASE_FASTA = PinnedFile(
    "phi-base_current.fas",
    f"{_RAW}/releases/phi-base_current.fas",
    5947871,
    "7612e03e119e3ff8a3ee814be28053e4f0ba2394bbf9275f7131202434387b6d",
)
#: The repository's licence text, kept beside the data.
LICENCE_FILE = PinnedFile(
    "LICENSE",
    f"{_RAW}/LICENSE",
    18650,
    "7e7170e3cebf88a9f60c7b8421418323c09304da1af4d5e90f4da1dc1c8a2661",
)
PINNED_FILES: tuple[PinnedFile, ...] = (RELEASE_CSV, RELEASE_FASTA, LICENCE_FILE)
LICENCE = (
    "Creative Commons Attribution 4.0 International (CC BY 4.0): the licence text of the PHI-base/data repository "
    "(LICENSE, 18,650 bytes, sha256 7e7170e3...) and GitHub's licence field `CC-BY-4.0`, read 2026-11-04 at commit "
    f"{RELEASE_COMMIT}. Attribution: Urban et al. and the PHI-base curators (https://www.phi-base.org/)."
)
CITATION = (
    "Urban, M., Cuzick, A., Seager, J., Nonavinakere, N., Sahoo, J., Sahu, P., Iyer, V.N., Khamari, L., Martinez, M.C., "
    "Hammond-Kosack, K.E. (2025) PHI-base - the multi-species pathogen-host interaction database in 2025. Nucleic Acids Res. "
    "53(D1):D826-D838 (online 2024-11-26), doi:10.1093/nar/gkae1084; earlier descriptions doi:10.1093/nar/gkz904 (2019) and "
    "doi:10.1093/nar/gkab1037 (2021)"
)
#: Where the cached downloads and the raw UniProt answers are kept (under the asset root): a rebuild reads them and opens no connection.
DOWNLOADS_SUBDIR = Path("cache") / "downloads"
UNIPROT_SUBDIR = Path("cache") / "uniprot"
#: The raw NCBI Protein answers (T700), kept the same way.
NCBI_PROTEIN_SUBDIR = Path("cache") / "ncbi_protein"

# --------------------------------------------------------------------------------------------------------------------
# The databases and their partitions

PARTITION_ALL = "all"
PARTITION_PLANT = "plant"
PARTITION_ANIMAL = "animal"
PARTITIONS: tuple[str, ...] = (PARTITION_ALL, PARTITION_PLANT, PARTITION_ANIMAL)
#: The DIAMOND database (and ``.faa``) name of each partition.
DATABASE_NAMES: dict[str, str] = {PARTITION_ALL: "phibase", PARTITION_PLANT: "phibase_plant", PARTITION_ANIMAL: "phibase_animal"}
REFS_FILE = "phibase.refs.tsv"
SKIPPED_FILE = "phibase.skipped.tsv"
#: Every file a build installs besides the manifest, by role.
DATABASE_FILES: dict[str, str] = {
    **{f"faa_{p}": f"{DATABASE_NAMES[p]}.faa" for p in PARTITIONS},
    **{f"dmnd_{p}": f"{DATABASE_NAMES[p]}.dmnd" for p in PARTITIONS},
    "refs": REFS_FILE,
    "skipped": SKIPPED_FILE,
}

HOST_PLANT = "plant"
HOST_ANIMAL = "animal"
#: The host is a taxon that is neither (an amoeba, a fungus): in the whole set only.
HOST_OTHER = "other"
#: PHI-base names no host taxid (``Lethal pathogen phenotype``, ``No host tests done``) or the pinned taxonomy cannot resolve it.
NOT_ASSESSED = "not_assessed"

#: NCBI taxa that decide a pathogen's group, in priority order (the first whose taxid is in the lineage wins): FunSuite's grouping
#: (``funsuite-heuristic:phibase-taxon-groups``), read from the pinned NCBI Taxonomy; the name is checked against the taxonomy so a
#: wrong taxid cannot pass.
PATHOGEN_GROUP_TAXA: tuple[tuple[int, str, str], ...] = (
    (147538, "Pezizomycotina", "Pezizomycotina"),
    (4751, "Fungi", "other Fungi"),
    (2, "Bacteria", "Bacteria"),
    (4762, "Oomycota", "Oomycota"),
    (2759, "Eukaryota", "other Eukaryota"),
)
GROUP_OTHER = "other"
PEZIZOMYCOTINA = "Pezizomycotina"
#: NCBI taxa that decide a host's kingdom.
HOST_KINGDOM_TAXA: tuple[tuple[int, str, str], ...] = ((33090, "Viridiplantae", HOST_PLANT), (33208, "Metazoa", HOST_ANIMAL))
GROUPING_METHOD = "funsuite-heuristic:phibase-taxon-groups"
GROUPING_RULE = (
    "a pathogen's group is the first of Pezizomycotina (NCBI 147538), other Fungi (4751), Bacteria (2), Oomycota (4762), other "
    "Eukaryota (2759) whose taxid is in the lineage of its PHI-base species taxid in the pinned NCBI Taxonomy (a merged taxid is "
    "followed to its current one), else 'other'; a host's kingdom is plant when Viridiplantae (33090) is in the lineage of its taxid, "
    "animal when Metazoa (33208) is, else 'other'; a missing or unresolved taxid is 'not_assessed'. The host's class is the "
    "NCBI class-rank taxon of its lineage (Mammalia, Insecta ...), null where the lineage has none."
)

# --------------------------------------------------------------------------------------------------------------------
# The CSV

#: PHI-base's own typing: a UniProtKB accession (https://www.uniprot.org/help/accession_numbers), nothing else.
UNIPROT_ACCESSION = re.compile(r"^(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})$")
NO_DATA = "no data found"
#: The columns the build reads (their names in the CSV, ``Host_descripton`` as PHI-base misspells it), by what they are called here.
COLUMNS: dict[str, str] = {
    "record_id": "Record ID",
    "phi_id": "PHI_MolConn_ID",
    "protein": "ProteinID",
    "locus_type": "IdentifierTypeOfGeneLocusID",
    "locus_id": "GeneLocusID",
    "gene": "Gene_name",
    "pathogen_taxid": "Pathogen_NCBI_species_Taxonomy ID",
    "pathogen_species": "Pathogen_species",
    "disease": "Disease_name",
    "host_description": "Host_descripton",
    "host_taxid": "Host_NCBI_Taxonomy_ID",
    "host_species": "Experimental_host_species",
    "phenotype": "Phenotype_of_mutant",
    "evidence": "Experimental_evidence",
    "literature_id": "Literature_ID",
    "literature_source": "Literature_source",
    "doi": "DOI",
}
#: What the row below the header must hold in the columns the build reads: PHI-base's human-readable column labels (a row of the file
#: that is not a record). A file without it, or whose columns are not these, is not the pinned release.
LABEL_ROW: dict[str, str] = {
    "record_id": "Record ID",
    "phi_id": "PHI_MolConn_ID",
    "protein": "Protein ID",
    "locus_type": "Gene ID source",
    "locus_id": "Gene ID",
    "gene": "Gene",
    "pathogen_taxid": "Pathogen ID",
    "pathogen_species": "Pathogen species",
    "disease": "Disease",
    "host_description": "Host description",
    "host_taxid": "Host ID",
    "host_species": "Host species",
    "phenotype": "Mutant Phenotype",
    "evidence": "Exp. Technique-stable",
    "literature_id": "PMID",
    "literature_source": "Ref. Source",
    "doi": "DOI",
}
HOST_SPECIES_COMMON_NAME = re.compile(r"\s*\(related:.*\)\s*$")


def clean(text: str | None) -> str:
    """A cell's text with no-break spaces and runs of white space made one space (PHI-base's cells carry ``\\xa0``)."""
    return " ".join((text or "").split())


def _taxid(cell: str) -> int | None:
    return int(cell) if cell.isascii() and cell.isdigit() else None


@dataclass
class Interaction:
    """One interaction record of the CSV. ``*_cell`` is the cleaned text PHI-base wrote; the groups are read from the NCBI Taxonomy."""

    record_id: str
    phi_id: str | None
    protein_cell: str
    gene: str | None
    pathogen_species: str | None
    pathogen_taxid: int | None
    pathogen_taxid_cell: str
    disease: str | None
    host_description: str | None
    host_species: str | None
    host_taxid: int | None
    host_taxid_cell: str
    phenotype: str | None
    evidence: str | None
    pubmed_id: str | None
    doi: str | None
    pathogen_taxid_current: int | None = None
    pathogen_group: str = NOT_ASSESSED
    host_kingdom: str = NOT_ASSESSED
    host_class: str | None = None
    #: ``IdentifierTypeOfGeneLocusID`` and ``GeneLocusID`` (cleaned): what T700 reads a GenBank or EMBL protein accession from.
    locus_type_cell: str = ""
    locus_id_cell: str = ""

    def record(self) -> dict[str, Any]:
        """The interaction as ``phibase.refs.tsv`` keeps it (sorted keys; the cells are the reasons of the ``not_assessed`` ones)."""
        return {
            "disease": self.disease,
            "doi": self.doi,
            "evidence": self.evidence,
            "gene": self.gene,
            "host_class": self.host_class,
            "host_description": self.host_description,
            "host_kingdom": self.host_kingdom,
            "host_species": self.host_species,
            "host_taxid": self.host_taxid,
            "pathogen_group": self.pathogen_group,
            "pathogen_species": self.pathogen_species,
            "pathogen_taxid": self.pathogen_taxid,
            "pathogen_taxid_current": self.pathogen_taxid_current,
            "phenotype": self.phenotype,
            "phi_id": self.phi_id,
            "pubmed_id": self.pubmed_id,
            "record_id": self.record_id,
        }


@dataclass
class CsvTable:
    """The release file as read: the records below the label row, and the counts of the file's own rows."""

    interactions: list[Interaction]
    #: Rows below the header, the label row included (the "24,123 records" of the pack's review).
    rows_below_header: int
    #: Distinct ``ProteinID`` cells of those rows as written (label row and ``no data found`` included): the review's "10,968".
    raw_protein_cells: int
    columns: int


def parse_csv(path: Path) -> CsvTable:
    """Read the release CSV. The header must name every column of :data:`COLUMNS` and the row below it must be PHI-base's row of column
    labels (:data:`LABEL_ROW`): a file that is neither is not the pinned release (``ValueError``)."""
    with Path(path).open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if header is None:
            raise ValueError(f"{path} is empty")
        position: dict[str, int] = {}
        for index, name in enumerate(header):
            position.setdefault(name, index)
        missing = [name for name in COLUMNS.values() if name not in position]
        if missing:
            raise ValueError(f"{path}: the header lacks the column(s) {', '.join(missing)}: this is not the PHI-base release file the build reads")
        cell = {key: position[name] for key, name in COLUMNS.items()}

        def value(row: Sequence[str], key: str) -> str:
            index = cell[key]
            return clean(row[index]) if index < len(row) else ""

        rows = list(reader)
    if not rows:
        raise ValueError(f"{path} has a header and no rows")
    for key, label in LABEL_ROW.items():
        if value(rows[0], key) != label:
            raise ValueError(f"{path}: the row below the header holds {value(rows[0], key)!r} in column {COLUMNS[key]!r}, not PHI-base's label {label!r}")
    interactions: list[Interaction] = []
    for row in rows[1:]:
        pathogen_cell = value(row, "pathogen_taxid")
        host_cell = value(row, "host_taxid")
        source = value(row, "literature_source").lower()
        literature = value(row, "literature_id")
        doi = value(row, "doi")
        interactions.append(
            Interaction(
                record_id=value(row, "record_id"),
                phi_id=value(row, "phi_id") or None,
                protein_cell=value(row, "protein"),
                locus_type_cell=value(row, "locus_type"),
                locus_id_cell=value(row, "locus_id"),
                gene=value(row, "gene") or None,
                pathogen_species=value(row, "pathogen_species") or None,
                pathogen_taxid=_taxid(pathogen_cell),
                pathogen_taxid_cell=pathogen_cell,
                disease=value(row, "disease") or None,
                host_description=value(row, "host_description") or None,
                host_species=HOST_SPECIES_COMMON_NAME.sub("", value(row, "host_species")) or None,
                host_taxid=_taxid(host_cell),
                host_taxid_cell=host_cell,
                phenotype=value(row, "phenotype") or None,
                evidence=value(row, "evidence") or None,
                pubmed_id=literature if source == "pubmed" and literature.isascii() and literature.isdigit() else None,
                doi=None if doi.lower() == NO_DATA else (doi or None),
            )
        )
    raw_cells = {row[cell["protein"]] if cell["protein"] < len(row) else "" for row in rows}
    return CsvTable(interactions, len(rows), len(raw_cells), len(header))


# --------------------------------------------------------------------------------------------------------------------
# The NCBI Taxonomy: pathogen groups, host kingdoms and classes


class TaxonClassifier:
    """Reads :data:`PATHOGEN_GROUP_TAXA` and :data:`HOST_KINGDOM_TAXA` from a taxonomy (:class:`~funsuite_bgc_np.taxonomy.Taxonomy`).
    Each decisive taxon's scientific name is checked first: a taxonomy that does not name 147538 Pezizomycotina is not NCBI's."""

    def __init__(self, taxonomy: Taxonomy) -> None:
        self.taxonomy = taxonomy
        for taxid, name, _label in (*PATHOGEN_GROUP_TAXA, *HOST_KINGDOM_TAXA):
            node = taxonomy.node(taxid)
            if node is None or node.name != name:
                raise ValueError(f"the taxonomy does not name taxid {taxid} {name!r} (it has {node.name if node else 'no such taxon'!r}): this is not the NCBI Taxonomy PHI-base's groups are read from")
        self._lineages: dict[int, Lineage] = {}

    def _lineage(self, taxid: int) -> Lineage:
        if taxid not in self._lineages:
            self._lineages[taxid] = self.taxonomy.lineage(taxid)
        return self._lineages[taxid]

    def pathogen(self, taxid: int | None) -> tuple[str, int | None]:
        """``(group, current taxid)``; ``("not_assessed", None)`` for a missing or unresolved taxid."""
        if taxid is None:
            return NOT_ASSESSED, None
        lineage = self._lineage(taxid)
        if not lineage.found:
            return NOT_ASSESSED, None
        taxids = {node.taxid for node in lineage.nodes}
        for group_taxid, _name, label in PATHOGEN_GROUP_TAXA:
            if group_taxid in taxids:
                return label, lineage.taxid
        return GROUP_OTHER, lineage.taxid

    def host(self, taxid: int | None) -> tuple[str, str | None]:
        """``(kingdom, class name)``."""
        if taxid is None:
            return NOT_ASSESSED, None
        lineage = self._lineage(taxid)
        if not lineage.found:
            return NOT_ASSESSED, None
        taxids = {node.taxid for node in lineage.nodes}
        node = lineage.at_rank("class")
        class_name = node.name if node is not None else None
        for kingdom_taxid, _name, kingdom in HOST_KINGDOM_TAXA:
            if kingdom_taxid in taxids:
                return kingdom, class_name
        return HOST_OTHER, class_name


def annotate_taxa(interactions: Iterable[Interaction], classifier: TaxonClassifier) -> None:
    """Fill each interaction's pathogen group, current taxid, host kingdom and class from the taxonomy."""
    for item in interactions:
        item.pathogen_group, item.pathogen_taxid_current = classifier.pathogen(item.pathogen_taxid)
        item.host_kingdom, item.host_class = classifier.host(item.host_taxid)


# --------------------------------------------------------------------------------------------------------------------
# PHI-base's FASTA


@dataclass(frozen=True)
class FastaStats:
    records: int
    accessions: int


def parse_fasta(path: Path) -> tuple[dict[str, str], FastaStats]:
    """PHI-base's protein FASTA: the sequence of each accession (the header's first ``#`` field), as written. An accession named by
    several records (one for each PHI id) must hold the same sequence each time (``ValueError`` otherwise)."""
    sequences: dict[str, str] = {}
    records = 0
    accession: str | None = None
    chunks: list[str] = []

    def close() -> None:
        nonlocal records
        if accession is None:
            return
        records += 1
        sequence = "".join(chunks)
        if accession in sequences and sequences[accession] != sequence:
            raise ValueError(f"{path}: two records of {accession} hold different sequences")
        sequences[accession] = sequence

    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            line = line.rstrip("\r\n")
            if line.startswith(">"):
                close()
                accession = line[1:].split("#", 1)[0].strip()
                if not accession:
                    raise ValueError(f"{path}: a FASTA record with no accession: {line[:120]!r}")
                chunks = []
            elif accession is not None and line.strip():
                chunks.append(line.strip())
        close()
    return sequences, FastaStats(records, len(sequences))


# --------------------------------------------------------------------------------------------------------------------
# UniProt (setup only): the sequences PHI-base's FASTA lacks

UNIPROT_REST = "https://rest.uniprot.org"
#: UniProt's search takes at most 100 OR conditions in a query ("Too many OR conditions in query. Maximum allowed is 100.").
BATCH_SIZE = 100
#: At most two requests a second (UniProt states no hard limit for this volume: 20 or so requests in all).
MIN_INTERVAL_S = 0.5
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
KIND_UNIPROTKB = "uniprotkb"
KIND_UNIPARC = "uniparc"
#: How many merges are followed (a merged entry names its target; a target that was itself merged names another).
MAX_MERGE_DEPTH = 3

SOURCE_FASTA = "phibase_fasta"
SOURCE_UNIPROTKB = "uniprotkb"
SOURCE_UNIPROTKB_MERGED = "uniprotkb_merged"
SOURCE_UNIPARC = "uniparc"
SOURCE_NCBI_PROTEIN = "ncbi_protein"
SEQUENCE_SOURCES: tuple[str, ...] = (SOURCE_FASTA, SOURCE_UNIPROTKB, SOURCE_UNIPROTKB_MERGED, SOURCE_UNIPARC, SOURCE_NCBI_PROTEIN)
#: PHI-base's own typing of a ``GeneLocusID`` read as a GenBank or EMBL protein accession (compared in lower case: ``Genbank`` 690 and ``GenBank``
#: 7 are one database). An untyped identifier, or one typed for a genome database (``Broad``, ``JGI``), is not read: nothing is guessed.
NCBI_PROTEIN_LOCUS_TYPES = frozenset({"genbank", "embl"})

REASON_NO_ACCESSION = "PHI-base names no protein for the record (ProteinID is 'no data found')"
REASON_NOT_UNIPROT = "ProteinID is not a UniProtKB accession"
REASON_UNUSABLE_SEQUENCE = "no usable sequence"
REASON_NCBI_NOT_READ = "the GenBank or EMBL protein accession of the record was not read from NCBI Protein"


class FetchError(RuntimeError):
    """UniProt could not be asked, or answered something this package does not understand."""


@dataclass(frozen=True)
class FetchRequest:
    """One question to UniProt: a batch of UniProtKB accessions or of UniParc identifiers (sorted, at most :data:`BATCH_SIZE`)."""

    kind: str
    ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.kind not in (KIND_UNIPROTKB, KIND_UNIPARC):
            raise ValueError(f"unknown UniProt request kind {self.kind!r}")
        if not self.ids or len(self.ids) > BATCH_SIZE or list(self.ids) != sorted(set(self.ids)):
            raise ValueError("a UniProt request names 1 to 100 distinct identifiers, sorted")

    def url(self) -> str:
        if self.kind == KIND_UNIPROTKB:
            query = "accession:(" + " OR ".join(self.ids) + ")"
            params = {"query": query, "format": "json", "fields": "accession,sequence,sequence_version,date_sequence_modified", "size": 500}
            return f"{UNIPROT_REST}/uniprotkb/search?{urllib.parse.urlencode(params)}"
        query = "upi:(" + " OR ".join(self.ids) + ")"
        return f"{UNIPROT_REST}/uniparc/search?{urllib.parse.urlencode({'query': query, 'format': 'fasta', 'size': 500})}"

    def filename(self) -> str:
        digest = hashlib.sha256("\n".join(self.ids).encode("utf-8")).hexdigest()
        return f"{self.kind}-{digest}.json"


@dataclass(frozen=True)
class FetchResponse:
    """A recorded answer: what was asked, the HTTP status, the day, the UniProt release the server states and the body as received."""

    request: FetchRequest
    http_status: int
    retrieved: str
    release: str | None
    body: str
    #: The ``X-Total-Results`` header: how many results the server says it holds for the query (checked against the body).
    total: int | None = None

    def record(self) -> dict[str, Any]:
        return {
            "kind": self.request.kind,
            "ids": list(self.request.ids),
            "url": self.request.url(),
            "http_status": self.http_status,
            "retrieved": self.retrieved,
            "uniprot_release": self.release,
            "total_results": self.total,
            "body": self.body,
        }

    @classmethod
    def from_record(cls, record: Mapping[str, Any]) -> FetchResponse:
        return cls(
            FetchRequest(record["kind"], tuple(record["ids"])),
            int(record["http_status"]),
            record["retrieved"],
            record.get("uniprot_release"),
            record["body"],
            record.get("total_results"),
        )


class FetchCache:
    """The raw answers in a directory (``<asset root>/cache/uniprot/``), one file per request: UniProt has no release to pin, so these
    files ARE the record of the sequences used, and a rebuild reads them instead of asking again."""

    def __init__(self, directory: Path) -> None:
        self.directory = Path(directory)

    def path(self, request: FetchRequest) -> Path:
        return self.directory / request.filename()

    def get(self, request: FetchRequest) -> FetchResponse | None:
        path = self.path(request)
        if not path.is_file():
            return None
        try:
            response = FetchResponse.from_record(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError) as exc:
            raise FetchError(f"{path} is not a recorded UniProt response ({exc}); delete it and run setup again") from exc
        if response.request != request:
            raise FetchError(f"{path} records another request than the one it is named for")
        return response

    def put(self, response: FetchResponse) -> Path:
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.path(response.request)
        part = path.with_name(f".{path.name}.part")
        part.write_text(json.dumps(response.record(), sort_keys=True, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.replace(part, path)
        return path

    def digest(self) -> tuple[int, str]:
        """``(files, sha256 over each file's name, status, day, release and the sha256 of its body)``: the exact answers a build used."""
        digest = hashlib.sha256()
        count = 0
        if self.directory.is_dir():
            for path in sorted(self.directory.glob("*.json")):
                try:
                    record = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, ValueError) as exc:
                    raise FetchError(f"{path} is not a recorded UniProt response ({exc})") from exc
                line = "\t".join((path.name, str(record["http_status"]), record["retrieved"], str(record.get("uniprot_release")), hashlib.sha256(record["body"].encode("utf-8")).hexdigest()))
                digest.update(line.encode("utf-8") + b"\n")
                count += 1
        return count, digest.hexdigest()


class UniprotClient:
    """GET of UniProt's search endpoints, politely: at most one request every :data:`MIN_INTERVAL_S` seconds, a few attempts on a busy
    server, the ``User-Agent`` naming the software. ``opener``, ``sleep`` and ``monotonic`` are the seams of the unit tier."""

    def __init__(
        self,
        *,
        opener: Callable[..., Any] = urllib.request.urlopen,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        min_interval_s: float = MIN_INTERVAL_S,
        timeout_s: float = 120.0,
        attempts: int = 6,
    ) -> None:
        self._opener = opener
        self._sleep = sleep
        self._monotonic = monotonic
        self._now = now
        self.min_interval_s = min_interval_s
        self.timeout_s = timeout_s
        self.attempts = max(1, attempts)
        self._last_start: float | None = None
        self.requests = 0

    def _wait_for_turn(self) -> None:
        if self._last_start is not None:
            remaining = self.min_interval_s - (self._monotonic() - self._last_start)
            if remaining > 0:
                self._sleep(remaining)
        self._last_start = self._monotonic()
        self.requests += 1

    def _day(self, headers: Any) -> str:
        stamp = headers.get("Date") if headers is not None else None
        try:
            if stamp:
                return parsedate_to_datetime(stamp).astimezone(timezone.utc).date().isoformat()
        except (TypeError, ValueError):
            pass
        return self._now().date().isoformat()

    def fetch(self, request: FetchRequest) -> FetchResponse:
        url = request.url()
        last: Exception | None = None
        for attempt in range(1, self.attempts + 1):
            self._wait_for_turn()
            call = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            try:
                with self._opener(call, timeout=self.timeout_s) as response:
                    if "next" in (response.headers.get("Link") or ""):
                        raise FetchError(f"UniProt paged its answer to {url}: a request names at most {BATCH_SIZE} identifiers and asks for 500 results")
                    body = response.read().decode("utf-8")
                    total = response.headers.get("X-Total-Results")
                    return FetchResponse(
                        request,
                        int(getattr(response, "status", 200)),
                        self._day(response.headers),
                        response.headers.get("X-UniProt-Release"),
                        body,
                        int(total) if total and total.isdigit() else None,
                    )
            except urllib.error.HTTPError as exc:
                last = exc
                if exc.code not in RETRY_STATUSES:
                    detail = exc.read().decode("utf-8", errors="replace")[:300]
                    raise FetchError(f"UniProt answered {exc.code} to {url}: {detail}") from exc
            except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as exc:
                last = exc
            if attempt < self.attempts:
                self._sleep(min(2.0 ** (attempt + 1), 60.0))
        raise FetchError(f"UniProt did not answer {url} after {self.attempts} attempts: {last}")


@dataclass(frozen=True)
class KbEntry:
    """What UniProtKB says of one accession."""

    accession: str
    status: str  # "active" | "deleted" | "merged"
    sequence: str | None = None
    reason: str | None = None
    uniparc_id: str | None = None
    merged_into: tuple[str, ...] = ()


def parse_uniprotkb(response: FetchResponse) -> dict[str, KbEntry]:
    """The entries of a UniProtKB search answer by primary accession. An inactive entry says why (``DELETED`` with UniProt's reason,
    ``MERGED`` with its target) and names its UniParc record."""
    try:
        results = json.loads(response.body)["results"]
    except (ValueError, KeyError, TypeError) as exc:
        raise FetchError(f"{response.request.url()}: the answer is not a UniProtKB result list ({exc})") from exc
    if response.total is not None and response.total != len(results):
        raise FetchError(f"{response.request.url()}: UniProt states {response.total} results and the answer holds {len(results)}")
    entries: dict[str, KbEntry] = {}
    for item in results:
        accession = item["primaryAccession"]
        if item.get("entryType") == "Inactive":
            inactive = item.get("inactiveReason") or {}
            kind = inactive.get("inactiveReasonType")
            upi = (item.get("extraAttributes") or {}).get("uniParcId")
            if kind == "MERGED":
                entries[accession] = KbEntry(accession, "merged", merged_into=tuple(inactive.get("mergeDemergeTo") or ()), uniparc_id=upi)
            else:
                entries[accession] = KbEntry(accession, "deleted", reason=inactive.get("deletedReason") or "no reason given", uniparc_id=upi)
        else:
            entries[accession] = KbEntry(accession, "active", sequence=(item.get("sequence") or {}).get("value"))
    return entries


def parse_uniparc(response: FetchResponse) -> dict[str, str]:
    """The sequences of a UniParc FASTA answer by UPI (``>UPI00045A6F43 status=active``). UniProt's ``stream`` endpoint answers an error
    with HTTP 200 and a text body, so a body that is not FASTA, or whose record count is not the ``X-Total-Results`` it states, is an error
    here and never "no such record"."""
    sequences: dict[str, str] = {}
    upi: str | None = None
    chunks: list[str] = []
    if response.body.strip() and not response.body.startswith(">"):
        raise FetchError(f"{response.request.url()}: the answer is not FASTA ({response.body.strip()[:120]!r})")
    for line in [*response.body.splitlines(), ">"]:
        if line.startswith(">"):
            if upi is not None:
                sequences[upi] = "".join(chunks)
            upi = line[1:].split()[0] if line[1:].split() else None
            chunks = []
        elif upi is not None and line.strip():
            chunks.append(line.strip())
    if response.total is not None and response.total != len(sequences):
        raise FetchError(f"{response.request.url()}: UniProt states {response.total} results and the answer holds {len(sequences)}")
    return sequences


@dataclass(frozen=True)
class ResolvedSequence:
    accession: str
    sequence: str
    source: str
    origin: str


@dataclass
class Resolution:
    """What :func:`resolve_sequences` found: a sequence for each accession it could, a reason for each it could not."""

    found: dict[str, ResolvedSequence] = field(default_factory=dict)
    failed: dict[str, str] = field(default_factory=dict)
    requests: int = 0
    cached: int = 0
    releases: set[str] = field(default_factory=set)


def _batches(ids: Sequence[str], size: int) -> Iterable[tuple[str, ...]]:
    for start in range(0, len(ids), size):
        yield tuple(ids[start : start + size])


def _answer(request: FetchRequest, cache: FetchCache, client: UniprotClient | None, result: Resolution) -> FetchResponse:
    response = cache.get(request)
    if response is not None:
        result.cached += 1
    else:
        if client is None:
            raise FetchError(
                f"the UniProt answer for {len(request.ids)} identifier(s) (first: {request.ids[0]}) is not in {cache.directory} and this build may not "
                f"use the network; run 'funsuite setup --tools {TOOL}' with network access"
            )
        response = client.fetch(request)
        cache.put(response)
        result.requests += 1
    if response.http_status != 200:
        raise FetchError(f"{request.url()}: recorded status {response.http_status}")
    if response.release:
        result.releases.add(response.release)
    return response


def resolve_sequences(
    accessions: Iterable[str],
    cache: FetchCache,
    client: UniprotClient | None,
    *,
    batch_size: int = BATCH_SIZE,
    progress: Callable[[str], None] | None = None,
) -> Resolution:
    """The protein sequence of each UniProtKB accession, from UniProt (``client`` is ``None`` for an offline rebuild: every answer must
    be in the cache). Every answer is kept as received. An active entry gives its sequence; a deleted entry the sequence of its UniParc
    record (UniParc keeps every sequence UniProt ever held, and a UPI names one sequence for good); a merged entry its target's (up to
    :data:`MAX_MERGE_DEPTH` merges). An accession UniProt has no entry for, an entry deleted with no UniParc record, a demerged entry
    (it was split into several: which one is PHI-base's protein is not known) is in :attr:`Resolution.failed` with the reason."""
    result = Resolution()
    wanted = sorted(set(accessions))
    entries: dict[str, KbEntry] = {}
    pending = list(wanted)
    for _depth in range(MAX_MERGE_DEPTH + 1):
        if not pending:
            break
        for batch in _batches(pending, batch_size):
            if progress:
                progress(f"UniProtKB: {len(batch)} accession(s) from {batch[0]}")
            entries.update(parse_uniprotkb(_answer(FetchRequest(KIND_UNIPROTKB, batch), cache, client, result)))
        following = {entries[a].merged_into[0] for a in pending if a in entries and entries[a].status == "merged" and len(entries[a].merged_into) == 1}
        pending = sorted(target for target in following if target not in entries)

    outcome: dict[str, ResolvedSequence | str] = {}
    upi_needed: dict[str, tuple[KbEntry, list[str]]] = {}  # accession -> the deleted entry its chain ends in, and the chain
    for accession in wanted:
        chain = [accession]
        entry = entries.get(accession)
        while entry is not None and entry.status == "merged" and len(entry.merged_into) == 1 and len(chain) <= MAX_MERGE_DEPTH:
            chain.append(entry.merged_into[0])
            entry = entries.get(chain[-1])
        if entry is None:
            outcome[accession] = f"UniProtKB has no entry for {chain[-1]}" if len(chain) > 1 else "UniProtKB has no entry for the accession"
        elif entry.status == "merged":
            targets = ", ".join(entry.merged_into) or "nothing"
            outcome[accession] = f"UniProtKB split the entry into {len(entry.merged_into)} entries ({targets}): which one is PHI-base's protein is not known" if len(entry.merged_into) != 1 else f"the UniProtKB merges of the entry do not end in an entry within {MAX_MERGE_DEPTH} steps"
        elif entry.status == "active":
            if not entry.sequence:
                outcome[accession] = "the UniProtKB entry holds no sequence"
            elif len(chain) == 1:
                outcome[accession] = ResolvedSequence(accession, entry.sequence, SOURCE_UNIPROTKB, f"UniProtKB {accession}")
            else:
                outcome[accession] = ResolvedSequence(accession, entry.sequence, SOURCE_UNIPROTKB_MERGED, f"UniProtKB {chain[-1]} (the entry {accession} was merged into it)")
        elif not entry.uniparc_id:
            outcome[accession] = f"UniProtKB deleted the entry ({entry.reason}) and names no UniParc record"
        else:
            upi_needed[accession] = (entry, chain)
    sequences: dict[str, str] = {}
    for batch in _batches(sorted({entry.uniparc_id for entry, _chain in upi_needed.values() if entry.uniparc_id}), batch_size):
        if progress:
            progress(f"UniParc: {len(batch)} record(s) from {batch[0]}")
        sequences.update(parse_uniparc(_answer(FetchRequest(KIND_UNIPARC, batch), cache, client, result)))
    for accession, (entry, chain) in upi_needed.items():
        upi = entry.uniparc_id
        merged = f"; {accession} was merged into {chain[-1]}" if len(chain) > 1 else ""
        if upi and sequences.get(upi):
            outcome[accession] = ResolvedSequence(accession, sequences[upi], SOURCE_UNIPARC, f"UniParc {upi} (UniProtKB deleted the entry: {entry.reason}{merged})")
        else:
            outcome[accession] = f"UniProtKB deleted the entry ({entry.reason}{merged}) and UniParc has no sequence for {upi}"
    for accession, value in outcome.items():
        if isinstance(value, ResolvedSequence):
            result.found[accession] = value
        else:
            result.failed[accession] = value
    return result


# --------------------------------------------------------------------------------------------------------------------
# Proteins, partitions and the counts the build must reproduce


@dataclass
class Protein:
    accession: str
    sequence: str
    source: str
    origin: str
    interactions: list[Interaction] = field(default_factory=list)

    def partitions(self) -> tuple[str, ...]:
        kingdoms = {item.host_kingdom for item in self.interactions}
        return tuple(p for p, kingdom in ((PARTITION_PLANT, HOST_PLANT), (PARTITION_ANIMAL, HOST_ANIMAL)) if kingdom in kingdoms)

    @property
    def host_dual(self) -> bool:
        return len(self.partitions()) == 2

    def metadata(self) -> dict[str, Any]:
        """The record ``phibase.refs.tsv`` keeps (sorted keys when dumped)."""
        return {
            "accession": self.accession,
            "gene_names": sorted({item.gene for item in self.interactions if item.gene}),
            "host_dual": self.host_dual,
            "interactions": [item.record() for item in self.interactions],
            "length": len(self.sequence),
            "partitions": [PARTITION_ALL, *self.partitions()],
            "pathogen_species": sorted({item.pathogen_species for item in self.interactions if item.pathogen_species}),
            "pathogen_taxids": sorted({item.pathogen_taxid for item in self.interactions if item.pathogen_taxid is not None}),
            "sequence_origin": self.origin,
            "sequence_source": self.source,
        }


#: What the pinned CSV, FASTA and NCBI Taxonomy (``taxdmp_2026-10-01``) give, read on 2026-11-04: the build refuses files that do not
#: reproduce them. UniProt's answers are NOT in this list (UniProt moves; the build records what it got).
PINNED_COUNTS: dict[str, int] = {
    "csv_interactions": 24122,
    "csv_interactions_bad_protein_id": 14,
    "csv_interactions_ncbi_protein_candidates": 702,
    "csv_interactions_no_protein": 3119,
    "csv_interactions_without_pathogen_taxid": 6,
    "csv_ncbi_protein_accessions": 382,
    "csv_raw_protein_cells": 10968,
    "csv_rows_below_header": 24123,
    "csv_species_names": 347,
    "csv_uniprot_accessions": 10940,
    "fasta_accessions": 9664,
    "fasta_accessions_not_in_csv": 0,
    "fasta_records": 9676,
    "interactions_host_animal": 10543,
    "interactions_host_not_assessed": 80,
    "interactions_host_other": 109,
    "interactions_host_plant": 13390,
    "interactions_pathogen_Bacteria": 12108,
    "interactions_pathogen_Oomycota": 441,
    "interactions_pathogen_Pezizomycotina": 8643,
    "interactions_pathogen_not_assessed": 6,
    "interactions_pathogen_other": 0,
    "interactions_pathogen_other_Eukaryota": 409,
    "interactions_pathogen_other_Fungi": 2515,
    "pezizomycotina_ncbi_protein_accessions": 63,
    "pezizomycotina_ncbi_protein_candidates": 86,
    "pezizomycotina_species_names": 130,
    "pezizomycotina_uniprot_accessions": 4487,
}


class CountMismatch(RuntimeError):
    """The files are not the ones whose counts the package pins (PHI-base changed a format, or the NCBI Taxonomy pin moved)."""


def protein_kind(cell: str, fasta: Mapping[str, str]) -> str:
    """How a ``ProteinID`` cell is read: ``none`` (PHI-base's ``no data found``), ``fasta`` (an identifier PHI-base's FASTA holds),
    ``uniprot`` (a UniProtKB accession PHI-base's FASTA lacks) or ``bad`` (neither: a typing error, an entry name)."""
    if cell == NO_DATA:
        return "none"
    if cell in fasta:
        return "fasta"
    return "uniprot" if UNIPROT_ACCESSION.match(cell) else "bad"


def ncbi_protein_accession(item: Interaction) -> str | None:
    """The GenBank or EMBL protein accession a record with no UniProt protein names, as PHI-base wrote it (``CAC22481``, ``EAA72509.1``), else ``None``.

    Only a record whose ``ProteinID`` is ``no data found`` (a record that names a UniProt protein keeps it), whose ``GeneLocusID`` is typed
    ``Genbank`` or ``EMBL`` (:data:`NCBI_PROTEIN_LOCUS_TYPES`: an untyped or genome-database identifier is not read) and has the shape of a GenBank, EMBL
    or DDBJ protein accession (three letters and five or seven digits, an optional version: NCBI's own table); a RefSeq or nucleotide accession and a
    locus tag are not this, and are listed as skipped like any record with no protein."""
    if item.protein_cell != NO_DATA or item.locus_type_cell.lower() not in NCBI_PROTEIN_LOCUS_TYPES:
        return None
    return item.locus_id_cell if PROTEIN_ACCESSION.match(item.locus_id_cell) else None


def measure_counts(table: CsvTable, fasta: FastaStats, fasta_sequences: Mapping[str, str]) -> dict[str, int]:
    """The counts of :data:`PINNED_COUNTS` for a CSV (its interactions already classified) and a FASTA."""
    counts: Counter[str] = Counter()
    accessions: set[str] = set()
    species: set[str] = set()
    pezizo_species: set[str] = set()
    pezizo_cells: set[str] = set()
    ncbi_cells: set[str] = set()
    pezizo_ncbi_cells: set[str] = set()
    for item in table.interactions:
        kind = protein_kind(item.protein_cell, fasta_sequences)
        if kind == "none":
            counts["csv_interactions_no_protein"] += 1
            candidate = ncbi_protein_accession(item)
            if candidate is not None:
                counts["csv_interactions_ncbi_protein_candidates"] += 1
                ncbi_cells.add(candidate)
                if item.pathogen_group == PEZIZOMYCOTINA:
                    counts["pezizomycotina_ncbi_protein_candidates"] += 1
                    pezizo_ncbi_cells.add(candidate)
        elif kind == "bad":
            counts["csv_interactions_bad_protein_id"] += 1
        else:
            accessions.add(item.protein_cell)
        if item.pathogen_species:
            species.add(item.pathogen_species)
        if item.pathogen_taxid is None:
            counts["csv_interactions_without_pathogen_taxid"] += 1
        counts[f"interactions_pathogen_{item.pathogen_group.replace(' ', '_')}"] += 1
        counts[f"interactions_host_{item.host_kingdom}"] += 1
        if item.pathogen_group == PEZIZOMYCOTINA:
            if item.pathogen_species:
                pezizo_species.add(item.pathogen_species)
            if kind in ("fasta", "uniprot"):
                pezizo_cells.add(item.protein_cell)
    counts["csv_rows_below_header"] = table.rows_below_header
    counts["csv_raw_protein_cells"] = table.raw_protein_cells
    counts["csv_interactions"] = len(table.interactions)
    counts["csv_species_names"] = len(species)
    counts["csv_uniprot_accessions"] = len(accessions)
    counts["fasta_records"] = fasta.records
    counts["fasta_accessions"] = fasta.accessions
    counts["fasta_accessions_not_in_csv"] = len(set(fasta_sequences) - accessions)
    counts["csv_ncbi_protein_accessions"] = len(ncbi_cells)
    counts["pezizomycotina_ncbi_protein_accessions"] = len(pezizo_ncbi_cells)
    counts["pezizomycotina_species_names"] = len(pezizo_species)
    counts["pezizomycotina_uniprot_accessions"] = len(pezizo_cells)
    return {key: counts.get(key, 0) for key in sorted({*PINNED_COUNTS, *counts})}


def check_counts(measured: Mapping[str, int], pinned: Mapping[str, int] | None = None) -> None:
    """Refuse a file set whose counts are not the pinned ones, naming each difference."""
    pinned = PINNED_COUNTS if pinned is None else pinned
    differences = [f"{name}: {measured.get(name, 0)}, pinned {value}" for name, value in pinned.items() if measured.get(name, 0) != value]
    if differences:
        raise CountMismatch(
            "the PHI-base files do not reproduce the counts this package pins (" + "; ".join(differences) + "). The release file changed its format or "
            "content, or the NCBI Taxonomy pin moved: nothing was built. Compare docs/phibase.md and re-pin deliberately (phibase_db.PINNED_COUNTS)."
        )


def _usable(sequence: str) -> str | None:
    try:
        sequence_key(sequence)
    except NoUsableTranslation:
        return None
    return normalize_translation(sequence)


@dataclass
class Assembly:
    """The proteins of a build, and why every other interaction record has none."""

    proteins: dict[str, Protein] = field(default_factory=dict)
    #: ``(record, reason)`` for each interaction record whose protein is not in the database.
    skipped: list[tuple[Interaction, str]] = field(default_factory=list)


def assemble(table: CsvTable, fasta: Mapping[str, str], resolution: Resolution, ncbi: ProteinResolution | None = None) -> Assembly:
    """Give every interaction record its protein, or a reason it has none. The FASTA of PHI-base is the first source for any
    identifier it names; the other UniProt accessions come from UniProt; a record with no UniProt accession and a GenBank or EMBL protein accession
    (:func:`ncbi_protein_accession`) takes the protein NCBI Protein returned for it (``ncbi``; ``None``: not read, so the record is skipped)."""
    assembly = Assembly()
    ncbi = ncbi if ncbi is not None else ProteinResolution()
    for item in table.interactions:
        cell = item.protein_cell
        kind = protein_kind(cell, fasta)
        asked = ncbi_protein_accession(item) if kind == "none" else None
        if kind == "none" and asked is None:
            assembly.skipped.append((item, REASON_NO_ACCESSION))
            continue
        if kind == "bad":
            assembly.skipped.append((item, f"{REASON_NOT_UNIPROT} ({cell!r})"))
            continue
        record = None
        key = cell
        if asked is not None:
            record = ncbi.found.get(asked)
            if record is None:
                assembly.skipped.append((item, ncbi.failed.get(asked, REASON_NCBI_NOT_READ)))
                continue
            key = record.accession
        protein = assembly.proteins.get(key)
        if protein is None:
            if record is not None:
                origin = f"NCBI Protein {record.accession}" + (f" (GeneLocusID {asked} of a PHI-base record with no UniProt protein)" if asked != record.accession else "")
                found: ResolvedSequence | None = ResolvedSequence(key, record.sequence, SOURCE_NCBI_PROTEIN, origin)
            elif kind == "fasta":
                found = ResolvedSequence(cell, fasta[cell], SOURCE_FASTA, RELEASE_FASTA.name)
            else:
                found = resolution.found.get(cell)
                if found is None:
                    assembly.skipped.append((item, resolution.failed.get(cell, "UniProt gave no sequence")))
                    continue
            sequence = _usable(found.sequence)
            if sequence is None:
                assembly.skipped.append((item, f"{REASON_UNUSABLE_SEQUENCE} ({found.origin})"))
                continue
            protein = Protein(key, sequence, found.source, found.origin)
            assembly.proteins[key] = protein
        protein.interactions.append(item)
    return assembly


def accessions_to_fetch(table: CsvTable, fasta: Mapping[str, str]) -> list[str]:
    """The UniProtKB accessions of the CSV that PHI-base's FASTA does not hold."""
    return sorted({i.protein_cell for i in table.interactions if protein_kind(i.protein_cell, fasta) == "uniprot"})


def ncbi_accessions_to_fetch(table: CsvTable) -> list[str]:
    """The GenBank and EMBL protein accessions of the records that have no UniProt protein (:func:`ncbi_protein_accession`), as PHI-base wrote them."""
    return sorted({asked for i in table.interactions if (asked := ncbi_protein_accession(i)) is not None})


# --------------------------------------------------------------------------------------------------------------------
# DIAMOND (the funsuite-mibig-blast env's, as every other database of BGC Annotate)


def diamond_problem() -> str | None:
    """Why DIAMOND cannot run (``None``: it can). It is ``funsuite-mibig-blast``'s, reached through ``FUNSUITE_MIBIG_BLAST_ENV`` from any
    funsuite environment."""
    if resolve_binary("diamond"):
        return None
    env_bin = env_bin_dir(MIBIG_BLAST_ENV_VAR)
    if env_bin is not None:
        return (
            f"{MIBIG_BLAST_ENV_VAR} names {env_bin}, which lacks 'diamond'. Point it at the prefix (or bin/) of the conda "
            f"env '{MIBIG_BLAST_ENV_NAME}' created from {MIBIG_BLAST_ENV_FILE}. Nothing is installed at run time."
        )
    return (
        f"DIAMOND ('diamond') was not found in this environment and {MIBIG_BLAST_ENV_VAR} is not set. The PHI-base search needs it: DIAMOND "
        f"lives in the conda env '{MIBIG_BLAST_ENV_NAME}' ({MIBIG_BLAST_ENV_FILE}), which 'funsuite setup' creates and stores in "
        f"{MIBIG_BLAST_ENV_VAR}.{unset_variable_note(MIBIG_BLAST_ENV_VAR)} Nothing is installed at run time."
    )


def diamond_binary() -> str:
    binary = resolve_binary("diamond")
    if not binary:
        raise RuntimeError(str(diamond_problem()))
    return binary


def diamond_version(limit: TimeLimit) -> str:
    """DIAMOND's version as ``diamond version`` prints it (``diamond version 2.2.8`` -> ``2.2.8``)."""
    result = run_process([diamond_binary(), "version"], limit=limit, capture_output=True, text=True, check=False)
    found = re.search(r"diamond version (\S+)", f"{result.stdout}\n{result.stderr}")
    if result.returncode != 0 or not found:
        raise RuntimeError(f"'diamond version' gave no version (exit {result.returncode}): {(result.stderr or '').strip()[-300:]}")
    return found.group(1)


def _makedb(faa: Path, prefix: Path, threads: int) -> None:
    limit = TimeLimit.fixed("diamond makedb", 3600, f"fixed (funsuite setup --tools {TOOL})")
    command = [diamond_binary(), "makedb", "--in", str(faa), "--db", str(prefix), "--threads", str(threads), "--quiet"]
    result = run_process(command, limit=limit, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"diamond makedb {faa.name} failed (exit {result.returncode}): {(result.stderr or '').strip()[-500:]}")


# --------------------------------------------------------------------------------------------------------------------
# The asset root and the installed database


def phibase_root() -> Path:
    """The asset root (``FUNSUITE_PHIBASE_DIR``, else ``third_party/phibase``)."""
    return tool_asset_root("phibase")


def database_files(partition: str) -> dict[str, str]:
    """The ``.faa`` and ``.dmnd`` file names of a partition (``all``, ``plant`` or ``animal``)."""
    if partition not in PARTITIONS:
        raise ValueError(f"unknown PHI-base partition {partition!r}: {', '.join(PARTITIONS)}")
    return {"faa": f"{DATABASE_NAMES[partition]}.faa", "dmnd": f"{DATABASE_NAMES[partition]}.dmnd"}


def installed_references(accessions: Iterable[str], root: Path | None = None) -> dict[str, dict[str, Any]]:
    """The metadata (:meth:`Protein.metadata`) of the installed proteins named, by accession (what a DIAMOND hit is read through)."""
    return read_references((root or phibase_root()) / REFS_FILE, accessions)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


# --------------------------------------------------------------------------------------------------------------------
# Setup


def _say(message: str, reporter: PipelineReporter | None) -> None:
    if reporter is not None:
        reporter.initialization(message)
    else:
        print(message)


def source_record(pin: PinnedFile) -> dict[str, Any]:
    return {"name": pin.name, "url": pin.url, "size": pin.size, "sha256": pin.sha256}


def ensure_downloads(root: Path, fetch: Callable[[str, Path], tuple[int, str]] = download, reporter: PipelineReporter | None = None) -> dict[str, Path]:
    """The pinned files in ``<root>/cache/downloads/``: a file already there at its pinned size and sha256 is kept (an offline rebuild), any
    other is downloaded and refused unless it is the pinned file. Returns their paths by pinned name."""
    directory = root / DOWNLOADS_SUBDIR
    directory.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    for pin in PINNED_FILES:
        target = directory / pin.name
        if target.is_file() and target.stat().st_size == pin.size and sha256_file(target) == pin.sha256:
            paths[pin.name] = target
            continue
        _say(f"{TOOL}: downloading {pin.name} ({pin.size / 1_000_000:.1f} MB) from {REPOSITORY} at {RELEASE_COMMIT[:10]}", reporter)
        part = directory / f".{pin.name}.part"
        try:
            fetch_pinned(PinnedFile(part.name, pin.url, pin.size, pin.sha256), directory, fetch)
        except PinMismatch as exc:
            raise PinMismatch(
                f"{exc}. {pin.name} of {REPOSITORY} at the commit of the tag {RELEASE_TAG} is not the file this package pins: GitHub served other "
                "bytes (a damaged transfer, or the repository was rewritten). Nothing was built."
            ) from exc
        os.replace(part, target)
        paths[pin.name] = target
    return paths


def _write_skipped(path: Path, skipped: Sequence[tuple[Interaction, str]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        handle.write("record_id\tphi_id\tprotein_id\tpathogen_species\tpathogen_group\treason\n")
        for item, reason in skipped:
            handle.write("\t".join((item.record_id, item.phi_id or "", item.protein_cell, item.pathogen_species or "", item.pathogen_group, reason)) + "\n")


def _count_by(items: Iterable[str]) -> dict[str, int]:
    return dict(sorted(Counter(items).items()))


def _partition_proteins(proteins: Sequence[Protein], partition: str) -> list[Protein]:
    if partition == PARTITION_ALL:
        return list(proteins)
    return [p for p in proteins if partition in p.partitions()]


def build_database(
    root: Path,
    reporter: PipelineReporter | None = None,
    fetch: Callable[[str, Path], tuple[int, str]] = download,
    client: UniprotClient | None = None,
    taxonomy: Taxonomy | None = None,
    threads: int | None = None,
    pinned_counts: Mapping[str, int] | None = None,
    batch_size: int = BATCH_SIZE,
    protein_client: NcbiProteinClient | None = None,
) -> dict[str, Any]:
    """Download the pinned files, read them, fetch the missing sequences, check the counts, build the three DIAMOND databases and write
    the manifest; the files land in ``root`` only once all of them are built (a failure leaves the installed files as they were).
    ``client`` and ``protein_client`` are ``None`` for an offline rebuild (every UniProt answer must be in ``root/cache/uniprot/`` and every NCBI
    Protein answer in ``root/cache/ncbi_protein/``). Returns the manifest."""
    threads = threads or available_cpus()
    version = diamond_version(TimeLimit.fixed("diamond version", 60, "fixed (probe)"))
    root.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    paths = ensure_downloads(root, fetch, reporter)
    _say(f"{TOOL}: reading {RELEASE_CSV.name} and {RELEASE_FASTA.name}", reporter)
    table = parse_csv(paths[RELEASE_CSV.name])
    fasta, fasta_stats = parse_fasta(paths[RELEASE_FASTA.name])
    owns_taxonomy = taxonomy is None
    taxonomy = taxonomy or Taxonomy.open_installed()
    try:
        annotate_taxa(table.interactions, TaxonClassifier(taxonomy))
        provenance = taxonomy.provenance()
    finally:
        if owns_taxonomy:
            taxonomy.close()
    measured = measure_counts(table, fasta_stats, fasta)
    check_counts(measured, pinned_counts)

    wanted = accessions_to_fetch(table, fasta)
    cache = FetchCache(root / UNIPROT_SUBDIR)
    _say(f"{TOOL}: {len(wanted)} UniProt accession(s) are not in PHI-base's FASTA; reading them from {'UniProt' if client else 'the cache'}", reporter)
    resolution = resolve_sequences(wanted, cache, client, batch_size=batch_size, progress=(lambda m: _say(f"{TOOL}: {m}", reporter)))
    ncbi_wanted = ncbi_accessions_to_fetch(table)
    ncbi_cache = ProteinCache(root / NCBI_PROTEIN_SUBDIR)
    _say(
        f"{TOOL}: {len(ncbi_wanted)} GenBank or EMBL protein accession(s) name the records PHI-base gives no UniProt protein; reading them from "
        f"{'NCBI Protein' if protein_client else 'the cache'}",
        reporter,
    )
    ncbi_resolution = resolve_proteins(ncbi_wanted, ncbi_cache, protein_client, progress=(lambda m: _say(f"{TOOL}: {m}", reporter)))
    assembly = assemble(table, fasta, resolution, ncbi_resolution)
    proteins = [assembly.proteins[key] for key in sorted(assembly.proteins)]

    with tempfile.TemporaryDirectory(dir=root, prefix=".build-") as tmp:
        staging = Path(tmp)
        for partition in PARTITIONS:
            members = _partition_proteins(proteins, partition)
            names = database_files(partition)
            with (staging / names["faa"]).open("w", encoding="utf-8") as handle:
                for protein in members:
                    handle.write(f">{protein.accession}\n{protein.sequence}\n")
            _say(f"{TOOL}: diamond makedb {names['faa']} ({len(members)} proteins)", reporter)
            _makedb(staging / names["faa"], staging / Path(names["dmnd"]).stem, threads)
        with (staging / REFS_FILE).open("w", encoding="utf-8") as handle:
            for protein in proteins:
                handle.write(f"{protein.accession}\t{json.dumps(protein.metadata(), sort_keys=True, ensure_ascii=False, separators=(',', ':'))}\n")
        _write_skipped(staging / SKIPPED_FILE, assembly.skipped)
        manifest = _manifest(
            version, provenance, measured, table, assembly, proteins, resolution, cache, client, paths, staging, time.monotonic() - started,
            ncbi=ncbi_resolution, ncbi_cache=ncbi_cache, protein_client=protein_client,
        )
        (staging / MANIFEST_FILE).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (root / MANIFEST_FILE).unlink(missing_ok=True)
        for path in sorted(staging.iterdir(), key=lambda p: p.name == MANIFEST_FILE):
            os.replace(path, root / path.name)
    return manifest


def _manifest(
    diamond: str,
    taxonomy: Mapping[str, str],
    measured: Mapping[str, int],
    table: CsvTable,
    assembly: Assembly,
    proteins: Sequence[Protein],
    resolution: Resolution,
    cache: FetchCache,
    client: UniprotClient | None,
    paths: Mapping[str, Path],
    staging: Path,
    seconds: float,
    *,
    ncbi: ProteinResolution,
    ncbi_cache: ProteinCache,
    protein_client: NcbiProteinClient | None,
) -> dict[str, Any]:
    interactions = table.interactions
    indexed_interactions = [i for p in proteins for i in p.interactions]
    pezizo = [i for i in interactions if i.pathogen_group == PEZIZOMYCOTINA]
    pezizo_indexed = [i for i in indexed_interactions if i.pathogen_group == PEZIZOMYCOTINA]
    partitions: dict[str, Any] = {}
    for partition in PARTITIONS:
        members = _partition_proteins(proteins, partition)
        member_interactions = [i for p in members for i in p.interactions if partition == PARTITION_ALL or i.host_kingdom == partition]
        partitions[partition] = {
            "database": DATABASE_NAMES[partition],
            "proteins": len(members),
            "interactions": len(member_interactions),
            "host_dual_proteins": sum(1 for p in members if p.host_dual),
            "pezizomycotina_proteins": sum(1 for p in members if any(i.pathogen_group == PEZIZOMYCOTINA for i in p.interactions)),
        }
    cache_files, cache_digest = cache.digest()
    ncbi_files, ncbi_digest = ncbi_cache.digest()
    ncbi_proteins = [p for p in proteins if p.source == SOURCE_NCBI_PROTEIN]
    ncbi_candidates = [i for i in interactions if i.protein_cell == NO_DATA and ncbi_protein_accession(i) is not None]
    files = {
        path.name: {"size": path.stat().st_size, "sha256": sha256_file(path)} for path in sorted(staging.iterdir()) if path.name != MANIFEST_FILE
    }
    return {
        "tool": TOOL,
        "builder_version": BUILDER_VERSION,
        "database": DB_NAME,
        "release": RELEASE,
        "release_tag": RELEASE_TAG,
        "release_commit": RELEASE_COMMIT,
        "release_date": RELEASE_DATE,
        "release_note": RELEASE_NOTE,
        "licence": LICENCE,
        "citation": CITATION,
        "files": [source_record(p) for p in PINNED_FILES],
        "diamond_version": diamond,
        "taxonomy": {key: taxonomy.get(key) for key in ("source_name", "source_sha256", "snapshot_date")},
        "grouping": {"method": GROUPING_METHOD, "rule": GROUPING_RULE},
        "counts": dict(measured),
        "interactions": {
            "total": len(interactions),
            "indexed": len(indexed_interactions),
            "skipped": _count_by(reason for _item, reason in assembly.skipped),
            "by_pathogen_group": _count_by(i.pathogen_group for i in interactions),
            "by_host_kingdom": _count_by(i.host_kingdom for i in interactions),
            "by_phenotype": _count_by(i.phenotype or "not recorded" for i in interactions),
        },
        "proteins": {
            "indexed": len(proteins),
            "by_sequence_source": _count_by(p.source for p in proteins),
            "skipped_accessions": len({i.protein_cell for i, _r in assembly.skipped if i.protein_cell != NO_DATA}),
            "host_dual": sum(1 for p in proteins if p.host_dual),
        },
        "partitions": partitions,
        "pezizomycotina": {
            "interactions": len(pezizo),
            "indexed_interactions": len(pezizo_indexed),
            "species_names": len({i.pathogen_species for i in pezizo}),
            "indexed_proteins": len({p.accession for p in proteins if any(i.pathogen_group == PEZIZOMYCOTINA for i in p.interactions)}),
            "mammalian_host_interactions": sum(1 for i in pezizo if i.host_class == "Mammalia"),
        },
        "fetch": {
            "source": UNIPROT_REST,
            "uniprot_releases": sorted(resolution.releases),
            "accessions_asked": len(resolution.found) + len(resolution.failed),
            "requests_sent": resolution.requests,
            "answers_from_cache": resolution.cached,
            "cache_files": cache_files,
            "cache_sha256": cache_digest,
            "unresolved": dict(sorted(resolution.failed.items())),
            "network_used": client is not None and resolution.requests > 0,
        },
        "fetch_ncbi_protein": {
            "source": f"{ncp.EFETCH_URL}?db=protein",
            "records_with_accession": len(ncbi_candidates),
            "records_indexed": sum(len(p.interactions) for p in ncbi_proteins),
            "pezizomycotina_records_with_accession": sum(1 for i in ncbi_candidates if i.pathogen_group == PEZIZOMYCOTINA),
            "pezizomycotina_records_indexed": sum(1 for p in ncbi_proteins for i in p.interactions if i.pathogen_group == PEZIZOMYCOTINA),
            "accessions_asked": len(ncbi.found) + len(ncbi.failed),
            "proteins_indexed": len(ncbi_proteins),
            "requests_sent": ncbi.requests,
            "answers_from_cache": ncbi.cached,
            "cache_files": ncbi_files,
            "cache_sha256": ncbi_digest,
            "unresolved": dict(sorted(ncbi.failed.items())),
            "unmatched_records": dict(sorted(ncbi.unmatched.items())),
            "network_used": protein_client is not None and ncbi.requests > 0,
        },
        "downloads_cached_in": str(DOWNLOADS_SUBDIR),
        "built_files": files,
        "build_seconds": round(seconds, 1),
    }


def bootstrap_phibase(reporter: PipelineReporter | None = None) -> Path:
    """``funsuite setup --tools phibase``: download the pinned release files, read the missing sequences from UniProt and NCBI Protein, build the three
    DIAMOND databases and write the manifest. An installation that is already complete for these pins is kept; a rebuild (a changed builder, a
    different DIAMOND, a damaged file) reads the cached downloads and answers and opens no connection."""
    from .taxdump_db import ARCHIVE

    root = phibase_root()
    health = check_phibase_health()
    damaged = phibase_deep_problems() if health.get("ready") else []
    if health.get("ready") and not damaged:
        _say(f"{TOOL}: present in {root} ({health.get('proteins')} PHI-base proteins, release {health.get('release')})", reporter)
        return root
    if damaged:
        _say(f"{TOOL}: {len(damaged)} installed file(s) are damaged; building the databases again from the cached downloads", reporter)
    diamond_binary()
    taxonomy = Taxonomy.open_installed()
    try:
        if taxonomy.provenance().get("source_sha256") != ARCHIVE.sha256:
            raise RuntimeError(
                f"the installed NCBI Taxonomy in {taxonomy.path.parent} is not the snapshot this package pins ({ARCHIVE.name}); PHI-base's pathogen and host groups "
                "are read from it. Run 'funsuite setup --tools taxdump' first."
            )
        _say(
            f"{TOOL}: building PHI-base {RELEASE} ({RELEASE_TAG}) in {root}: about {sum(p.size for p in PINNED_FILES) // 1_000_000 + 1} MB from GitHub and "
            "the sequences PHI-base's FASTA lacks from UniProt and NCBI Protein",
            reporter,
        )
        manifest = build_database(root, reporter, client=UniprotClient(), protein_client=ncp.client_from_environment(), taxonomy=taxonomy)
    finally:
        taxonomy.close()
    _say(
        f"{TOOL}: {manifest['proteins']['indexed']} proteins of {manifest['interactions']['indexed']} of {manifest['interactions']['total']} interaction records "
        f"in {root} (plant {manifest['partitions'][PARTITION_PLANT]['proteins']}, animal {manifest['partitions'][PARTITION_ANIMAL]['proteins']}; "
        f"DIAMOND {manifest['diamond_version']})",
        reporter,
    )
    return root


# --------------------------------------------------------------------------------------------------------------------
# The pre-flight


def manifest_problems(manifest: Mapping[str, Any], root: Path) -> list[str]:
    """What makes an installation not the one these pins build (empty: it is). Every installed file is sized."""
    errors: list[str] = []
    if manifest.get("builder_version") != BUILDER_VERSION:
        errors.append(f"{root} was built by builder version {manifest.get('builder_version')}, this package's is {BUILDER_VERSION}")
    if manifest.get("release") != RELEASE or manifest.get("release_commit") != RELEASE_COMMIT or manifest.get("files") != [source_record(p) for p in PINNED_FILES]:
        errors.append(f"the PHI-base database in {root} is not release {RELEASE} ({RELEASE_TAG}) as pinned")
    built = manifest.get("built_files") or {}
    for name in DATABASE_FILES.values():
        path = root / name
        if not path.is_file():
            errors.append(f"{path} is missing")
        elif (built.get(name) or {}).get("size") != path.stat().st_size:
            errors.append(f"{path} is not the file its manifest records")
    from .taxdump_db import ARCHIVE

    if (manifest.get("taxonomy") or {}).get("source_sha256") != ARCHIVE.sha256:
        errors.append(f"the pathogen and host groups of {root} were read from another NCBI Taxonomy than the package's pinned archive {ARCHIVE.name}")
    return errors


def phibase_deep_problems() -> list[str]:
    """What ``funsuite setup`` and ``--check-only`` check beyond the sizes a run does: the sha256 of every installed file against the manifest."""
    root = phibase_root()
    try:
        manifest = json.loads((root / MANIFEST_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    problems: list[str] = []
    for name, record in sorted((manifest.get("built_files") or {}).items()):
        path = root / name
        if path.is_file() and sha256_file(path) != record.get("sha256"):
            problems.append(f"{path} does not match the sha256 its manifest records (damaged since it was built). {SETUP_HINT}{asset_root_hint(TOOL)}")
    return problems


def check_phibase_health() -> dict[str, Any]:
    """The pre-flight of the PHI-base search: DIAMOND, and an installation built by this builder from these pins (its manifest: the
    builder version, the release and its three pinned files, the NCBI Taxonomy snapshot) whose files are all there at the sizes recorded,
    with the DIAMOND that is installed (T487: the manifest's ``diamond_version`` is the runtime's ``diamond version``). Nothing is
    downloaded or built; the one process is that version probe."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problem = diamond_problem()
    status["binaries"]["diamond"] = problem is None
    if problem:
        status["ready"] = False
        status["errors"].append(problem)
    root = phibase_root()
    manifest_file = root / MANIFEST_FILE
    status["assets"]["manifest"] = manifest_file.is_file()
    if not manifest_file.is_file():
        status["ready"] = False
        status["errors"].append(f"The PHI-base database is not installed ({manifest_file} missing). {SETUP_HINT}{asset_root_hint(TOOL)}")
        return status
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        status["ready"] = False
        status["errors"].append(f"{manifest_file} cannot be read ({exc}). {SETUP_HINT}")
        return status
    errors = manifest_problems(manifest, root)
    if errors:
        status["ready"] = False
        status["errors"].append("; ".join(errors) + f". {SETUP_HINT}{asset_root_hint(TOOL)}")
    if problem is None:
        try:
            runtime = diamond_version(TimeLimit.probe("'diamond version' of the PHI-base pre-flight"))
        except (RuntimeError, OSError) as exc:
            status["ready"] = False
            status["errors"].append(str(exc))
        else:
            status["diamond_version"] = runtime
            mismatch = diamond_build_problem(TOOL, root, manifest.get("diamond_version"), runtime, SETUP_HINT)
            if mismatch:
                status["ready"] = False
                status["errors"].append(mismatch + asset_root_hint(TOOL))
    status["proteins"] = (manifest.get("proteins") or {}).get("indexed")
    status["release"] = manifest.get("release")
    status["diamond_version_at_build"] = manifest.get("diamond_version")
    return status


__all__ = [
    "BUILDER_VERSION",
    "CountMismatch",
    "DATABASE_FILES",
    "DATABASE_NAMES",
    "FetchCache",
    "FetchError",
    "FetchRequest",
    "Interaction",
    "PARTITIONS",
    "PINNED_COUNTS",
    "PINNED_FILES",
    "PinMismatch",
    "Protein",
    "ProteinFetchError",
    "RELEASE",
    "RELEASE_CSV",
    "RELEASE_FASTA",
    "RELEASE_TAG",
    "TOOL",
    "TaxonClassifier",
    "UniprotClient",
    "assemble",
    "bootstrap_phibase",
    "build_database",
    "check_counts",
    "check_phibase_health",
    "database_files",
    "installed_references",
    "measure_counts",
    "ncbi_accessions_to_fetch",
    "ncbi_protein_accession",
    "parse_csv",
    "parse_fasta",
    "phibase_deep_problems",
    "phibase_root",
    "resolve_sequences",
]
