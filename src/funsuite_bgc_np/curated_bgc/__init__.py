"""The curated BGC reference tables: MIBiG 5.0rc1 entries, FunBGCs clusters with positions and the crosswalk between them (T596).

``funsuite setup --tools curated_bgc`` builds five tables in the asset root ``FUNSUITE_CURATED_BGC_DIR`` (default
``third_party/curated_bgc``); this package reads them. Nothing here downloads or builds anything: a missing or changed file is a
:class:`CuratedBgcNotInstalled` (or a failed pre-flight, :func:`check_curated_bgc_health`) that names the setup command. Since T598
BGC Annotate's ``reference_homology`` reads ``funbgcs_clusters.jsonl`` (the entries' genes and positions) and so requires the tables in its pre-flight;
the cards after it read more.

The reader API, all typed (:mod:`funsuite_bgc_np.curated_bgc.records`; formats in ``docs/data_dictionary.md`` section 15)::

    from funsuite_bgc_np.curated_bgc import load_mibig_entries, load_funbgcs_clusters, load_crosswalk

    entries = load_mibig_entries()          # {accession: MibigEntry}, all 3,173 entries; entry.donor is False for retired and pending
    clusters = load_funbgcs_clusters()      # {fbgc_id: FunbgcsCluster}, 872 entries, genes with positions
    rows = load_crosswalk()                 # [CrosswalkRow], by FunBGCs entry and rank
    partners = crosswalk_partners(rows)     # {fbgc_id: [CrosswalkRow, ...]} best partner first
    compounds = load_compounds()            # {compound_key: CuratedCompound}: a structure and its source, or the reason there is none
    gliotoxin = compounds[name_key("Gliotoxin")]   # structure_source "mibig", inchikey FIVPIPIDMRVLAY-RBJBARPLSA-N
    conflicts = load_compound_conflicts()   # where two sources' structures of one compound disagree

Each loader takes an optional ``root`` (a directory laid out as the installation: tests give their own). The tables hold curated
data: a record describes the REFERENCE cluster, never a query (a match says the genes look alike; board decision 68 and T600 decide
what a match may claim).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

from .build import (
    BUILDER_VERSION,
    COMPOUND_CONFLICTS_FILE,
    COMPOUNDS_FILE,
    CROSSWALK_FILE,
    FUNBGCS_CLUSTERS_FILE,
    MANIFEST_FILE,
    MIBIG_ENTRIES_FILE,
    SETUP_HINT,
    TOOL,
    bootstrap_curated_bgc,
    check_curated_bgc_health,
    curated_bgc_root,
)
from .compounds import compound_key, display_name, name_key, read_compounds, read_conflicts
from .crosswalk import read_crosswalk
from .records import (
    BASIS_PROTEIN_SEARCH,
    AGREEMENT_DIFFERENT,
    AGREEMENT_SAME_SKELETON,
    AGREEMENTS,
    COMPOUND_COLUMNS,
    CONFLICT_COLUMNS,
    CROSSWALK_COLUMNS,
    POSITION_GENBANK,
    POSITION_PROTEINS_CSV_ORDER,
    RELATION_OVERLAPPING_LOCUS,
    RELATION_PARTIAL_OVERLAP,
    RELATION_SAME_LOCUS,
    RELATIONS,
    SCHEMA_VERSION,
    SOURCE_MIBIG,
    SOURCE_MIBIG_RETIRED,
    SOURCE_NONE,
    SOURCE_PUBCHEM_CID,
    SOURCE_PUBCHEM_NAME,
    STATUS_ACTIVE,
    STATUS_PENDING,
    STATUS_RETIRED,
    STRUCTURE_SOURCES,
    Bioactivity,
    Biosynthesis,
    Compound,
    CompoundConflict,
    CrosswalkRow,
    CuratedCompound,
    Evidence,
    FunbgcsCluster,
    FunbgcsGene,
    GeneAnnotation,
    GeneFunction,
    Locus,
    MibigEntry,
    MibigTaxon,
    Substrate,
    a_domain_substrates,
)


class CuratedBgcNotInstalled(RuntimeError):
    """A table is missing: the tables are installed by setup and never built or downloaded at run time."""


def _table(name: str, root: Path | None) -> Path:
    directory = Path(root) if root is not None else curated_bgc_root()
    path = directory / name
    if not path.is_file():
        raise CuratedBgcNotInstalled(f"The curated BGC reference table {path} is missing. {SETUP_HINT}")
    return path


def iter_mibig_entries(root: Path | None = None) -> Iterator[MibigEntry]:
    """The entries of ``mibig_entries.jsonl`` one at a time, in accession order."""
    with _table(MIBIG_ENTRIES_FILE, root).open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield MibigEntry.from_dict(json.loads(line))


def load_mibig_entries(root: Path | None = None) -> dict[str, MibigEntry]:
    """Every MIBiG 5.0rc1 entry by accession (active, retired and pending; every taxon: ``entry.fungal`` marks the fungal ones)."""
    return {entry.accession: entry for entry in iter_mibig_entries(root)}


def read_mibig_entry_index(root: Path | None = None) -> dict[str, dict]:
    """The entries of ``mibig_entries.jsonl`` as the JSON objects they are, by accession (no record is built: a reader that needs a few of the 3,173 entries builds them with
    :meth:`MibigEntry.from_dict`, which T600's curated-match decision does for the entries a BGC matches)."""
    index: dict[str, dict] = {}
    with _table(MIBIG_ENTRIES_FILE, root).open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                record = json.loads(line)
                index[str(record["accession"])] = record
    return index


def iter_funbgcs_clusters(root: Path | None = None) -> Iterator[FunbgcsCluster]:
    """The FunBGCs entries of ``funbgcs_clusters.jsonl`` one at a time, in id order."""
    with _table(FUNBGCS_CLUSTERS_FILE, root).open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield FunbgcsCluster.from_dict(json.loads(line))


def load_funbgcs_clusters(root: Path | None = None) -> dict[str, FunbgcsCluster]:
    """Every FBGC entry of FunBGCs by id."""
    return {cluster.fbgc_id: cluster for cluster in iter_funbgcs_clusters(root)}


def load_crosswalk(root: Path | None = None) -> list[CrosswalkRow]:
    """The rows of ``crosswalk.tsv``: sorted by FunBGCs entry and rank."""
    return read_crosswalk(_table(CROSSWALK_FILE, root))


def crosswalk_partners(rows: list[CrosswalkRow]) -> dict[str, list[CrosswalkRow]]:
    """The rows by FunBGCs entry, the best partner (rank 1) first."""
    partners: dict[str, list[CrosswalkRow]] = {}
    for row in rows:
        partners.setdefault(row.funbgcs_entry, []).append(row)
    for group in partners.values():
        group.sort(key=lambda row: row.rank)
    return partners


def load_compounds(root: Path | None = None) -> dict[str, CuratedCompound]:
    """Every distinct curated compound by ``compound_key`` (:func:`compound_key`: :func:`name_key` of its name, per entry for a MIBiG compound whose name is no identity): the fungal compounds of MIBiG's active and retired
    entries and the metabolites of FunBGCs, each with its structure and where it comes from (``structure_source``) or the reason it has none."""
    return {compound.compound_key: compound for compound in read_compounds(_table(COMPOUNDS_FILE, root))}


def compounds_of_entry(compounds: dict[str, CuratedCompound], accession: str) -> list[CuratedCompound]:
    """The compounds a MIBiG entry (active or retired) names, found through each row's ``sources`` (``mibig:<accession>`` or
    ``mibig_retired:<accession>``), by ``compound_key``. A compound whose name is no identity (a placeholder such as ``compound 3``, a family)
    has a row of its own for the entry; a name more entries share is one row (its structure is the one the order of ``structure_source`` keeps,
    and a conflict row says when the entries disagree)."""
    wanted = {f"mibig:{accession}", f"mibig_retired:{accession}"}
    return [compound for key, compound in sorted(compounds.items()) if wanted.intersection(compound.sources)]


def load_compound_conflicts(root: Path | None = None) -> list[CompoundConflict]:
    """The disagreements between two sources' structures of one compound, by compound and source (``compound_conflicts.tsv``)."""
    return read_conflicts(_table(COMPOUND_CONFLICTS_FILE, root))


def load_manifest(root: Path | None = None) -> dict:
    """The installation's manifest (the pins, counts and checksums it was built with)."""
    return json.loads(_table(MANIFEST_FILE, root).read_text(encoding="utf-8"))


__all__ = [
    "AGREEMENTS",
    "AGREEMENT_DIFFERENT",
    "AGREEMENT_SAME_SKELETON",
    "BASIS_PROTEIN_SEARCH",
    "BUILDER_VERSION",
    "COMPOUND_COLUMNS",
    "CONFLICT_COLUMNS",
    "CROSSWALK_COLUMNS",
    "POSITION_GENBANK",
    "POSITION_PROTEINS_CSV_ORDER",
    "RELATIONS",
    "RELATION_OVERLAPPING_LOCUS",
    "RELATION_PARTIAL_OVERLAP",
    "RELATION_SAME_LOCUS",
    "SCHEMA_VERSION",
    "SOURCE_MIBIG",
    "SOURCE_MIBIG_RETIRED",
    "SOURCE_NONE",
    "SOURCE_PUBCHEM_CID",
    "SOURCE_PUBCHEM_NAME",
    "STATUS_ACTIVE",
    "STATUS_PENDING",
    "STATUS_RETIRED",
    "STRUCTURE_SOURCES",
    "TOOL",
    "Bioactivity",
    "Biosynthesis",
    "Compound",
    "CompoundConflict",
    "CrosswalkRow",
    "CuratedBgcNotInstalled",
    "CuratedCompound",
    "Evidence",
    "FunbgcsCluster",
    "FunbgcsGene",
    "GeneAnnotation",
    "GeneFunction",
    "Locus",
    "MibigEntry",
    "MibigTaxon",
    "Substrate",
    "a_domain_substrates",
    "bootstrap_curated_bgc",
    "check_curated_bgc_health",
    "compound_key",
    "compounds_of_entry",
    "crosswalk_partners",
    "curated_bgc_root",
    "display_name",
    "iter_funbgcs_clusters",
    "iter_mibig_entries",
    "load_compound_conflicts",
    "load_compounds",
    "load_crosswalk",
    "load_funbgcs_clusters",
    "load_manifest",
    "load_mibig_entries",
    "name_key",
    "read_mibig_entry_index",
]
