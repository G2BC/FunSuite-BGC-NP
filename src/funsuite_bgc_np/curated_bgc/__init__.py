"""The curated BGC reference tables: MIBiG 5.0rc1 entries, FunBGCs clusters with positions and the crosswalk between them (T596).

``funsuite setup --tools curated_bgc`` builds three tables in the asset root ``FUNSUITE_CURATED_BGC_DIR`` (default
``third_party/curated_bgc``); this package reads them. Nothing here downloads or builds anything: a missing or changed file is a
:class:`CuratedBgcNotInstalled` (or a failed pre-flight, :func:`check_curated_bgc_health`) that names the setup command. No pipeline
step reads the tables yet (T598 and the cards after it do).

The reader API, all typed (:mod:`funsuite_bgc_np.curated_bgc.records`; formats in ``docs/data_dictionary.md`` section 15)::

    from funsuite_bgc_np.curated_bgc import load_mibig_entries, load_funbgcs_clusters, load_crosswalk

    entries = load_mibig_entries()          # {accession: MibigEntry}, all 3,173 entries; entry.donor is False for retired and pending
    clusters = load_funbgcs_clusters()      # {fbgc_id: FunbgcsCluster}, 872 entries, genes with positions
    rows = load_crosswalk()                 # [CrosswalkRow], by FunBGCs entry and rank
    partners = crosswalk_partners(rows)     # {fbgc_id: [CrosswalkRow, ...]} best partner first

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
from .crosswalk import read_crosswalk
from .records import (
    BASIS_PROTEIN_SEARCH,
    CROSSWALK_COLUMNS,
    POSITION_GENBANK,
    POSITION_PROTEINS_CSV_ORDER,
    RELATION_OVERLAPPING_LOCUS,
    RELATION_PARTIAL_OVERLAP,
    RELATION_SAME_LOCUS,
    RELATIONS,
    SCHEMA_VERSION,
    STATUS_ACTIVE,
    STATUS_PENDING,
    STATUS_RETIRED,
    Bioactivity,
    Biosynthesis,
    Compound,
    CrosswalkRow,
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


def load_manifest(root: Path | None = None) -> dict:
    """The installation's manifest (the pins, counts and checksums it was built with)."""
    return json.loads(_table(MANIFEST_FILE, root).read_text(encoding="utf-8"))


__all__ = [
    "BASIS_PROTEIN_SEARCH",
    "BUILDER_VERSION",
    "CROSSWALK_COLUMNS",
    "POSITION_GENBANK",
    "POSITION_PROTEINS_CSV_ORDER",
    "RELATIONS",
    "RELATION_OVERLAPPING_LOCUS",
    "RELATION_PARTIAL_OVERLAP",
    "RELATION_SAME_LOCUS",
    "SCHEMA_VERSION",
    "STATUS_ACTIVE",
    "STATUS_PENDING",
    "STATUS_RETIRED",
    "TOOL",
    "Bioactivity",
    "Biosynthesis",
    "Compound",
    "CrosswalkRow",
    "CuratedBgcNotInstalled",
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
    "crosswalk_partners",
    "curated_bgc_root",
    "iter_funbgcs_clusters",
    "iter_mibig_entries",
    "load_crosswalk",
    "load_funbgcs_clusters",
    "load_manifest",
    "load_mibig_entries",
]
