"""``funsuite setup --tools curated_bgc``: build, install and verify the curated BGC reference tables (T596, T597).

Five tables are written to the asset root ``FUNSUITE_CURATED_BGC_DIR`` (default ``third_party/curated_bgc``) with ``manifest.json``
last: ``mibig_entries.jsonl`` (:mod:`~funsuite_bgc_np.curated_bgc.mibig_entries`), ``funbgcs_clusters.jsonl``
(:mod:`~funsuite_bgc_np.curated_bgc.funbgcs`), ``crosswalk.tsv`` (:mod:`~funsuite_bgc_np.curated_bgc.crosswalk`) and, since T597,
``compounds.tsv`` and ``compound_conflicts.tsv`` (:mod:`~funsuite_bgc_np.curated_bgc.compounds`); the formats are in
:mod:`~funsuite_bgc_np.curated_bgc.records` and ``docs/data_dictionary.md`` section 15.

**Where the inputs come from.** Nothing here is downloaded at run time; setup downloads four pinned things and keeps them in
``<root>/cache/`` so that a second setup (offline, or after a change of this builder) rebuilds the tables from them and writes the
same bytes:

* the MIBiG 5.0rc1 JSON archive and ``proteins.csv`` of FunBGCs, the very pins ``refhits`` uses
  (:data:`funsuite_bgc_np.refhits_db.MIBIG_JSON_5`, :data:`~funsuite_bgc_np.refhits_db.FUNBGCS`). ``refhits`` deletes its downloads
  once its databases are built (they are not kept anywhere), so this step fetches the two files again (6.1 MB) instead of changing
  ``refhits``, whose builder version would then move and invalidate every cached annotation;
* from ``ydmatsd/funbgcex-data`` at the pinned commit (MIT): ``LICENSE``, ``fungal_BGCs/fungal_BGCs.xlsx`` and the 800 GenBank files,
  each pinned by size and sha256 in ``resources/curated_bgc/funbgcex_data_8f01b431.tsv`` (the commit's source archive is the
  transport, 18 MB, and is not itself pinned: the files of a commit never change, the bytes of a generated archive are not promised);
* **PubChem's answers** (T597, :mod:`~funsuite_bgc_np.curated_bgc.pubchem`): the structure behind each compound NAME and each CID MIBiG
  records, asked of PUG-REST at setup (at most five requests a second; about 1,700 requests, about six minutes) and kept, every raw
  response in its own file, in ``<root>/cache/pubchem/``. PubChem has no release number: those files are the record of what the
  tables rest on, so a rebuild (offline, or after a change of this builder) reads them, asks nothing and writes the same bytes. The
  PubChem requests are the one network use of this step that has no pinned checksum; a change in PubChem's answers cannot change a
  table until the cache is deleted.

It also READS what ``funsuite setup --tools refhits`` installed (the two protein sets of the crosswalk and the protein ids of each
MIBiG entry) and the NCBI Taxonomy of ``taxdump`` (an entry's taxon id is resolved and the fungal ones are marked); both are
``requires`` of this setup step, and the manifest records the checksums of the ``refhits`` databases it was built from, so a
``refhits`` rebuilt with other proteins makes the pre-flight ask for this step again.

**The asset root.** A directory of its own (``curated_bgc``), not the ``refhits`` one: the tables have their own pins, manifest and
builder version, and a change to them must not rebuild the DIAMOND databases or move ``refhits``' builder version (the annotators'
cache key). Since T598 BGC Annotate's ``reference_homology`` reads the FunBGCs table (its pre-flight verifies the tables); the cards after it read more.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import tarfile
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .. import kcb_mibig5, ncbi_nuccore, refhits_db
from ..annotation_contract import NoUsableTranslation, sequence_key
from ..defaults import TOOL_DEFAULTS, available_cpus
from ..refhits_db import PinMismatch, PinnedFile
from ..reporting import PipelineReporter, TimeLimit
from ..taxonomy import Taxonomy, TaxonomyError
from ..tool_assets import asset_root_hint, tool_asset_root
from . import compounds as compounds_mod
from . import crosswalk as crosswalk_mod
from . import funbgcs as funbgcs_mod
from . import mibig_entries as mibig_mod
from . import mibig_positions as positions_mod
from . import pubchem as pubchem_mod
from . import retired as retired_mod
from .records import (
    COMPOUND_COLUMNS,
    CONFLICT_COLUMNS,
    SCHEMA_VERSION,
    STATUS_RETIRED,
    CompoundConflict,
    CrosswalkRow,
    CuratedCompound,
    FunbgcsCluster,
    MibigEntry,
    dump_json_line,
    table_text,
)

#: The ``funsuite setup`` tool, the pre-flight's name and the asset root's key (``FUNSUITE_CURATED_BGC_DIR``).
TOOL = "curated_bgc"
SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (nothing is downloaded or built at run time)."
#: The version of the build rules: in the manifest, so a change rebuilds the tables (the pre-flight asks for it). It moves with
#: any change to what a table contains; :data:`~funsuite_bgc_np.curated_bgc.records.SCHEMA_VERSION` with the file formats.
BUILDER_VERSION = "4"  # 4: T625, the positions of the MIBiG entries' proteins (a column built from the KnownClusterBlast 5.0 build)

MIBIG_ENTRIES_FILE = "mibig_entries.jsonl"
FUNBGCS_CLUSTERS_FILE = "funbgcs_clusters.jsonl"
CROSSWALK_FILE = "crosswalk.tsv"
COMPOUNDS_FILE = "compounds.tsv"
COMPOUND_CONFLICTS_FILE = "compound_conflicts.tsv"
MANIFEST_FILE = "manifest.json"
CACHE_DIR = "cache"
PUBCHEM_CACHE_DIR = Path(CACHE_DIR) / "pubchem"
#: The retired fungal MIBiG entries' proteins (T609): the FASTA is a table (size and sha256 are checked), the DIAMOND index is a file that must be there
#: (its bytes are DIAMOND's, not checked).
RETIRED_FASTA_FILE = retired_mod.FASTA_FILE
RETIRED_DMND_FILE = retired_mod.DMND_FILE
TABLES: tuple[str, ...] = (MIBIG_ENTRIES_FILE, FUNBGCS_CLUSTERS_FILE, CROSSWALK_FILE, COMPOUNDS_FILE, COMPOUND_CONFLICTS_FILE, RETIRED_FASTA_FILE)

# --------------------------------------------------------------------------------------------------------------------
# The pins

#: The files ``refhits`` pins, used here unchanged (one place for each pin).
MIBIG_JSON: PinnedFile = refhits_db.MIBIG_JSON_5
PROTEINS_CSV: PinnedFile = next(pin for pin in refhits_db.FUNBGCS.files if pin.name == "proteins.csv")

#: ``ydmatsd/funbgcex-data`` (the FunBGCs data repository: MIT, Copyright (c) 2023 Yudai Matsuda) at its last commit (2025-04-25).
DATA_REPO = "ydmatsd/funbgcex-data"
DATA_REPO_COMMIT = "8f01b4319cb9096a7abbc18bab5a03fe62dc0846"
DATA_REPO_ARCHIVE_URL = f"https://codeload.github.com/{DATA_REPO}/tar.gz/{DATA_REPO_COMMIT}"
DATA_PINS_FILE = f"funbgcex_data_{DATA_REPO_COMMIT[:8]}.tsv"
DATA_REPO_LICENCE = "MIT (LICENSE of ydmatsd/funbgcex-data, Copyright (c) 2023 Yudai Matsuda)"
CITATION = "Tang and Matsuda 2024, Nat. Commun. 15:4312, doi:10.1038/s41467-024-48771-7 (FunBGCs and FunBGCeX)"

#: FunBGCeX 1.0.1's own ``funbgcex/data/proteins.csv`` (the release the ``funsuite-funbgcex`` environment installs from PyPI), measured on
#: 2026-10-30: recorded, not downloaded or read at setup. One of the three FunBGCs releases that coexist (the other two are read here).
FUNBGCEX_BUNDLED_RELEASE: Mapping[str, Any] = {
    "package": "funbgcex",
    "version": "1.0.1",
    "file": "funbgcex/data/proteins.csv",
    "rows": 6106,
    "entries": 871,
    "fbgc_entries": 826,
    "fprot_entries": 45,
    "last_fbgc_entry": "FBGC00826",
    "sha256": "418d3197087736a4ed60a88d96cdc6ebc18979edb5402d0bf65e260c28c71dfe",
    "measured": "2026-10-30, the file installed in funsuite-funbgcex",
}

MIBIG_LICENCE = refhits_db.MIBIG.licence
MIBIG_CITATION = refhits_db.MIBIG.citation


def data_pins_path() -> Path:
    from importlib import resources

    return Path(str(resources.files("funsuite_bgc_np") / "resources" / "curated_bgc" / DATA_PINS_FILE))


def read_data_pins(path: Path | None = None) -> list[PinnedFile]:
    """The per-file pins of the data repository (``path``, size, sha256; the URL is the commit's raw file), sorted by path."""
    pins: list[PinnedFile] = []
    with Path(path or data_pins_path()).open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != ("path", "size", "sha256", "git_blob_sha1"):
            raise ValueError(f"{DATA_PINS_FILE} does not have the columns path, size, sha256, git_blob_sha1")
        for row in reader:
            pins.append(
                PinnedFile(
                    row["path"],
                    f"https://raw.githubusercontent.com/{DATA_REPO}/{DATA_REPO_COMMIT}/{row['path']}",
                    int(row["size"]),
                    row["sha256"],
                )
            )
    return pins


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def pin_record(pin: PinnedFile) -> dict[str, Any]:
    return {"name": pin.name, "url": pin.url, "size": pin.size, "sha256": pin.sha256}


def expected_sources() -> dict[str, Any]:
    """The pins of this package, as the manifest records them under ``sources``: what the pre-flight compares."""
    return {
        "mibig": {"release": refhits_db.MIBIG_RELEASE_LABEL, "file": pin_record(MIBIG_JSON), "licence": MIBIG_LICENCE, "citation": MIBIG_CITATION},
        "funbgcs": {
            "refhits": {
                "release": refhits_db.FUNBGCS.release,
                "commit": refhits_db.FUNBGCS_COMMIT,
                "file": pin_record(PROTEINS_CSV),
            },
            "data_repo": {
                "repository": DATA_REPO,
                "commit": DATA_REPO_COMMIT,
                "file_pins": DATA_PINS_FILE,
                "file_pins_sha256": sha256_file(data_pins_path()),
                "licence": DATA_REPO_LICENCE,
            },
            "funbgcex_bundled": dict(FUNBGCEX_BUNDLED_RELEASE),
            "citation": CITATION,
        },
        "pubchem": expected_pubchem_source(),
        "mibig_retired": {
            "release": refhits_db.MIBIG_RELEASE_LABEL,
            "source": "NCBI nuccore (E-utilities efetch, gbwithparts), at setup only; the records are kept in cache/ncbi_nuccore",
            "content_manifest": retired_mod.PINS_FILE,
            "content_manifest_sha256": retired_mod.pins_sha256(),
        },
    }


#: PubChem's data policy: NCBI places no restrictions on the use or distribution of the data in its databases, and the submitters of a
#: record may claim rights in it (https://www.ncbi.nlm.nih.gov/home/about/policies/ and https://pubchem.ncbi.nlm.nih.gov/docs/citation-guidelines).
PUBCHEM_LICENCE = (
    "PubChem data as retrieved (NCBI Website and Data Usage Policies: NCBI places no restrictions on the use or distribution of the data; "
    "the submitters of a record may claim rights in it); PubChem has no release number, the date of every response is in the cache"
)
PUBCHEM_CITATION = "Kim et al. 2025, PubChem 2025 update, Nucleic Acids Res., doi:10.1093/nar/gkae1059"


def expected_pubchem_source() -> dict[str, Any]:
    """What the pre-flight compares of the compound structure table's inputs besides the pinned files: the service and properties asked
    of PubChem, the versions and checksums of the two lists of this package (the name rules and the PI's synonym table) and the
    structure toolkit's role. A change of either list makes the tables stale: they were built with the other one."""
    rules = compounds_mod.NameRules.load()
    synonyms = compounds_mod.SynonymTable.load()
    return {
        "service": pubchem_mod.PUG_REST,
        "properties": list(pubchem_mod.PROPERTIES),
        "licence": PUBCHEM_LICENCE,
        "citation": PUBCHEM_CITATION,
        "name_rules": {"file": compounds_mod.RULES_FILE, "version": rules.version, "curation_status": rules.curation_status, "sha256": rules.sha256},
        "synonyms": {"file": compounds_mod.SYNONYMS_FILE, "rows": len(synonyms.rows), "sha256": synonyms.sha256},
    }


def expected_parameters() -> dict[str, Any]:
    return dict(TOOL_DEFAULTS["curated_bgc"])


# --------------------------------------------------------------------------------------------------------------------
# The asset root, the installed refhits and taxonomy


def curated_bgc_root() -> Path:
    """The asset root (``FUNSUITE_CURATED_BGC_DIR``, else ``third_party/curated_bgc``)."""
    return tool_asset_root("curated_bgc")


def _say(message: str, reporter: PipelineReporter | None) -> None:
    if reporter is not None:
        reporter.initialization(message)
    else:
        print(message)


@dataclass(frozen=True)
class RefhitsInputs:
    """What the build reads of the installed ``refhits``: its databases' FASTA and metadata files and the checksums its manifest
    records for them."""

    root: Path
    mibig_faa: Path
    mibig_dmnd: Path
    mibig_refs: Path
    funbgcs_faa: Path
    funbgcs_refs: Path
    record: Mapping[str, Any]


def refhits_record(manifest: Mapping[str, Any]) -> dict[str, Any]:
    """The part of the ``refhits`` manifest the tables depend on: the builder and DIAMOND versions and, for the ``mibig`` and
    ``funbgcs`` databases, the release and the sha256 of the FASTA and the metadata file."""
    databases = manifest.get("databases") or {}
    record: dict[str, Any] = {"builder_version": manifest.get("builder_version"), "diamond_version": manifest.get("diamond_version")}
    for key in ("mibig", "funbgcs"):
        database = databases.get(key) or {}
        record[key] = {name: database.get(name) for name in ("release", "entries", "fasta_sha256", "refs_sha256")}
    return record


def kcb_record(directory: Path) -> dict[str, Any]:
    """The part of the KnownClusterBlast 5.0 manifest the positions depend on (T625): the release, the builder version and the sha256 of ``proteins.fasta``."""
    manifest = kcb_mibig5._read_manifest(directory) or {}
    return {
        "release": manifest.get("release_label"),
        "database_version": manifest.get("database_version"),
        "builder_version": manifest.get("builder_version"),
        "proteins_sha256": ((manifest.get("files") or {}).get("proteins.fasta") or {}).get("sha256"),
    }


def kcb_inputs(directory: Path | None = None) -> tuple[Path, dict[str, Any]]:
    """The installed KnownClusterBlast 5.0rc1 build the positions are read from, verified by ``kcb_mibig5``'s own pre-flight (a missing or foreign build raises, naming the setup command)."""
    directory = directory if directory is not None else kcb_mibig5.database_dir()
    problems = kcb_mibig5.installed_problems(directory)
    if problems:
        raise RuntimeError("; ".join(problems) + f". {kcb_mibig5.SETUP_HINT}{asset_root_hint('antismash')} The positions of the MIBiG genes are read from it.")
    return directory / "proteins.fasta", kcb_record(directory)


def refhits_inputs(root: Path | None = None) -> RefhitsInputs:
    """The installed ``refhits`` databases the tables are made from. Raises when ``refhits`` is not installed."""
    root = Path(root) if root is not None else refhits_db.refhits_root()
    manifest_file = root / refhits_db.MANIFEST_FILE
    if not manifest_file.is_file():
        raise RuntimeError(f"The characterized-reference databases are not installed ({manifest_file} missing): this step reads them. Run 'funsuite setup --tools refhits' first.{asset_root_hint('refhits')}")
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    mibig, funbgcs = refhits_db.database_files("mibig"), refhits_db.database_files("funbgcs")
    inputs = RefhitsInputs(
        root,
        root / mibig["faa"],
        root / mibig["dmnd"],
        root / mibig["refs"],
        root / funbgcs["faa"],
        root / funbgcs["refs"],
        refhits_record(manifest),
    )
    for path in (inputs.mibig_faa, inputs.mibig_dmnd, inputs.mibig_refs, inputs.funbgcs_faa, inputs.funbgcs_refs):
        if not path.is_file():
            raise RuntimeError(f"{path} is missing from the installed refhits databases. Run 'funsuite setup --tools refhits'.{asset_root_hint('refhits')}")
    return inputs


def mibig_proteins(refs: Path) -> tuple[dict[str, list[str]], dict[str, str], dict[str, str]]:
    """From the installed ``mibig.refs.tsv``: the reference ids of each entry, the source of each entry's proteins and the entry of
    each reference id."""
    ids: dict[str, list[str]] = {}
    source: dict[str, str] = {}
    entry_of: dict[str, str] = {}
    for ref_id, meta in refhits_db.read_references(refs).items():
        entry = meta["mibig_accession"]
        ids.setdefault(entry, []).append(ref_id)
        entry_of[ref_id] = entry
        route = (meta.get("source_details") or {}).get("protein_source")
        if route:
            source[entry] = route
    return {entry: sorted(values) for entry, values in ids.items()}, source, entry_of


# --------------------------------------------------------------------------------------------------------------------
# The cached downloads


def cached_pinned_file(pin: PinnedFile, directory: Path, fetch: Callable[[str, Path], tuple[int, str]]) -> Path:
    """The pinned file in ``directory``: kept when it is the pinned size and sha256 (so a rebuild needs no network), downloaded and
    refused when it is not the pinned file otherwise."""
    target = directory / pin.name
    if target.is_file() and target.stat().st_size == pin.size and sha256_file(target) == pin.sha256:
        return target
    directory.mkdir(parents=True, exist_ok=True)
    part = directory / f".{pin.name}.part"
    size, digest = fetch(pin.url, part)
    if size != pin.size or digest != pin.sha256:
        part.unlink(missing_ok=True)
        raise PinMismatch(f"{pin.url}: size {size} sha256 {digest}, pinned {pin.size} {pin.sha256}")
    os.replace(part, target)
    return target


def _verified(path: Path, pin: PinnedFile) -> bool:
    return path.is_file() and path.stat().st_size == pin.size and sha256_file(path) == pin.sha256


def cached_data_repo(
    pins: Sequence[PinnedFile],
    directory: Path,
    fetch: Callable[[str, Path], tuple[int, str]],
    reporter: PipelineReporter | None = None,
) -> Path:
    """The pinned files of the data repository under ``directory`` (at their paths in the repository). Files already there at their
    pinned size and sha256 are kept; when any is missing or changed, the commit's source archive is downloaded once and every
    missing file is taken from it and checked against its own pin. A file the archive does not hold, or holds with other bytes, is
    a :class:`PinMismatch` that names it."""
    missing = [pin for pin in pins if not _verified(directory / pin.name, pin)]
    if not missing:
        return directory
    _say(f"{TOOL}: {DATA_REPO} at {DATA_REPO_COMMIT[:8]}: {len(missing)} of {len(pins)} pinned file(s) to fetch (the commit's source archive, about 18 MB)", reporter)
    wanted = {pin.name: pin for pin in missing}
    with tempfile.TemporaryDirectory() as work:
        archive_path = Path(work) / "archive.tar.gz"
        fetch(DATA_REPO_ARCHIVE_URL, archive_path)
        found: set[str] = set()
        with tarfile.open(archive_path, mode="r:*") as archive:
            for member in archive:
                if not member.isfile() or "/" not in member.name:
                    continue
                name = member.name.split("/", 1)[1]
                pin = wanted.get(name)
                if pin is None:
                    continue
                handle = archive.extractfile(member)
                data = handle.read() if handle is not None else b""
                if len(data) != pin.size or hashlib.sha256(data).hexdigest() != pin.sha256:
                    raise PinMismatch(f"{DATA_REPO}@{DATA_REPO_COMMIT[:8]}:{name} is not the pinned file (size {len(data)}, pinned {pin.size})")
                target = directory / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                found.add(name)
    absent = sorted(set(wanted) - found)
    if absent:
        raise PinMismatch(f"the source archive of {DATA_REPO}@{DATA_REPO_COMMIT[:8]} lacks {len(absent)} pinned file(s), first {absent[0]}")
    return directory


# --------------------------------------------------------------------------------------------------------------------
# The build


def _pinned_taxonomy(factory: Callable[[], Taxonomy]) -> Taxonomy:
    try:
        taxonomy = factory()
    except TaxonomyError as exc:
        raise RuntimeError(f"{TOOL} resolves the taxa of the entries with the NCBI Taxonomy, which is not usable: {exc} Run 'funsuite setup --tools taxdump' first.") from exc
    found = taxonomy.provenance().get("source_sha256")
    pinned = refhits_db.pinned_taxonomy_sha256()
    if found != pinned:
        taxonomy.close()
        raise RuntimeError(f"the installed NCBI Taxonomy was built from an archive with sha256 {found}, not the pinned {pinned}; run 'funsuite setup --tools taxdump'.")
    return taxonomy


def _funbgcs_queries(clusters: Sequence[FunbgcsCluster], faa: Path, workdir: Path) -> tuple[Path, dict[str, str], int]:
    """The FASTA of the FunBGCs proteins to search (the genes of the FBGC entries, as ``refhits`` holds them), the entry of each, and
    their number. The sequences in the installed ``funbgcs`` database must be the ones the clusters were built from."""
    entry_of = {gene.prot_id: cluster.fbgc_id for cluster in clusters for gene in cluster.genes}
    keys = {gene.prot_id: gene.sequence_key for cluster in clusters for gene in cluster.genes}
    out = workdir / "funbgcs_queries.faa"
    written = 0
    with out.open("w", encoding="utf-8") as sink:
        for ref_id, sequence in crosswalk_mod.iter_fasta(faa):
            if ref_id not in entry_of:
                continue  # a protein of an FPROT entry: not a cluster
            try:
                same = sequence_key(sequence) == keys[ref_id]
            except NoUsableTranslation:
                same = False
            if not same:
                raise RuntimeError(
                    f"the sequence of {ref_id} in the installed refhits funbgcs database is not the proteins.csv sequence this table was "
                    "built from. Run 'funsuite setup --tools refhits'."
                )
            sink.write(f">{ref_id}\n{sequence}\n")
            written += 1
    return out, entry_of, written


@dataclass
class Tables:
    """What a build produced, before it is written."""

    entries: list[MibigEntry]
    clusters: list[FunbgcsCluster]
    crosswalk: list[CrosswalkRow]
    summary: dict[str, Any]
    compounds: list[CuratedCompound] = field(default_factory=list)
    conflicts: list[CompoundConflict] = field(default_factory=list)
    #: The PubChem requests the compound table rests on and the answers recorded for them (for the manifest).
    pubchem_requests: list[pubchem_mod.PubchemRequest] = field(default_factory=list)
    #: The proteins of the retired fungal MIBiG entries (T609) and the file name of their DIAMOND index in the staging directory (``None``: no protein).
    retired: list[retired_mod.RetiredProteins] = field(default_factory=list)
    retired_index: str | None = None


SearchFunction = Callable[..., list[dict[str, Any]]]
#: Makes sure every PubChem request has a recorded answer and returns the lookup of them (the one place the build may open the network).
PubchemProvider = Callable[[Sequence[pubchem_mod.PubchemRequest]], compounds_mod.Lookup]
#: ``makedb(faa, prefix, threads)``: DIAMOND's index of a FASTA (the process; tests stand in for it).
MakeDatabase = Callable[[Path, Path, int], None]


def build_tables(
    *,
    mibig_tar: Path,
    proteins_csv: Path,
    data_dir: Path,
    refhits: RefhitsInputs,
    taxonomy: Taxonomy,
    parameters: Mapping[str, Any],
    workdir: Path,
    threads: int,
    pubchem: PubchemProvider,
    nuccore: retired_mod.Fetch,
    search: SearchFunction = crosswalk_mod.run_search,
    makedb: MakeDatabase = refhits_db._makedb,
    retired_pins: Sequence[Mapping[str, str]] | None = None,
    reporter: PipelineReporter | None = None,
    rules: compounds_mod.NameRules | None = None,
    synonyms: compounds_mod.SynonymTable | None = None,
    kcb_proteins: Path | None = None,
) -> Tables:
    """The five tables from the pinned files, the installed ``refhits`` and the recorded PubChem answers (pure but for the DIAMOND search,
    which ``search`` stands in for in tests, and ``pubchem``, which records the answers the compound table needs)."""
    proteins_by_entry, source_by_entry, mibig_entry_of = mibig_proteins(refhits.mibig_refs)
    pins = list(retired_pins) if retired_pins is not None else retired_mod.read_pins()
    raws = retired_mod.select_retired_fungal(mibig_tar, taxonomy)
    retired = retired_mod.translate_all(raws, nuccore, retired_mod.pinned_records(pins))
    retired_mod.check_pins(retired, pins)  # a source that moved stops setup: never a silent change of the references
    retired_status_of = {entry.accession: STATUS_RETIRED for entry in retired}
    for entry in retired:
        if entry.accession in proteins_by_entry:
            raise RuntimeError(f"the installed refhits mibig database holds proteins of {entry.accession}, a retired entry: refhits must never index a retired entry; run 'funsuite setup --tools refhits'.")
        if entry.proteins:
            proteins_by_entry[entry.accession] = list(entry.protein_ids)
            source_by_entry[entry.accession] = entry.protein_source
            mibig_entry_of.update({protein_id: entry.accession for protein_id in entry.protein_ids})
    positions: dict[str, list[dict[str, Any]]] = {}
    positions_summary: dict[str, Any] | None = None
    if kcb_proteins is not None:  # T625: where the genes lie, from the KnownClusterBlast 5.0 build; None (tests of the older shape): no positions
        positions, positions_summary = positions_mod.build_positions(
            positions_mod.read_reference_proteins(refhits.mibig_faa), positions_mod.read_kcb_proteins(kcb_proteins), list(proteins_by_entry)
        )
    entries = mibig_mod.build_entries(mibig_tar, taxonomy, proteins_by_entry, source_by_entry, positions, positions_mod.POSITION_BASIS if positions else None)
    missing = sorted(set(proteins_by_entry) - {entry.accession for entry in entries})
    if missing:
        raise RuntimeError(f"the installed refhits mibig database holds proteins of entries the MIBiG archive lacks (first {missing[0]}); run 'funsuite setup --tools refhits'.")
    _say(
        f"{TOOL}: {len(entries)} MIBiG entries ({sum(1 for e in entries if e.fungal)} fungal), {len(retired)} retired fungal ones translated from NCBI "
        f"({sum(1 for e in retired if e.proteins)} with proteins, {sum(len(e.proteins) for e in retired)} proteins)",
        reporter,
    )

    rows = funbgcs_mod.read_proteins_csv(proteins_csv)
    curated = funbgcs_mod.read_curated_table(data_dir / funbgcs_mod.XLSX_PATH)
    clusters = funbgcs_mod.build_clusters(rows, curated, data_dir / funbgcs_mod.GENBANK_DIR, taxonomy)
    _say(f"{TOOL}: {len(clusters)} FunBGCs entries, {sum(len(c.genes) for c in clusters)} genes", reporter)

    query, funbgcs_entry_of, n_queries = _funbgcs_queries(clusters, refhits.funbgcs_faa, workdir)
    limit = TimeLimit.fixed("diamond blastp (curated_bgc crosswalk)", 3600, f"fixed (funsuite setup --tools {TOOL})")
    hits = search(refhits.root / refhits_db.database_files("mibig")["dmnd"].removesuffix(".dmnd"), query, parameters, threads, limit)
    retired_index = None
    if any(e.proteins for e in retired):
        (workdir / RETIRED_FASTA_FILE).write_text(retired_mod.fasta_text(retired), encoding="utf-8")
        retired_prefix = workdir / RETIRED_FASTA_FILE.removesuffix(".faa")
        makedb(workdir / RETIRED_FASTA_FILE, retired_prefix, threads)
        retired_index = RETIRED_DMND_FILE
        hits = hits + search(retired_prefix, query, parameters, threads, limit)
    else:
        (workdir / RETIRED_FASTA_FILE).write_text("", encoding="utf-8")
    funbgcs_genes = {cluster.fbgc_id: len(cluster.genes) for cluster in clusters}
    mibig_genes = {entry.accession: len(entry.proteins) for entry in entries if entry.proteins}
    crosswalk_rows = crosswalk_mod.build_rows(hits, funbgcs_entry_of, mibig_entry_of, funbgcs_genes, mibig_genes, parameters, retired_status_of)
    _say(f"{TOOL}: crosswalk of {n_queries} FunBGCs proteins: {len(crosswalk_rows)} pairs of entries", reporter)
    rules = rules or compounds_mod.NameRules.load()
    synonyms = synonyms or compounds_mod.SynonymTable.load()
    book = compounds_mod.collect_names(entries, clusters, rules, synonyms)
    _, requests = compounds_mod.plan_requests(book, rules, synonyms)
    _say(f"{TOOL}: {len(book)} compound names, {len(requests)} PubChem answers needed", reporter)
    lookup = pubchem(requests)
    compound_tables = compounds_mod.build_compounds(entries, clusters, crosswalk_rows, lookup, rules, synonyms)
    _say(
        f"{TOOL}: {len(compound_tables.compounds)} compounds, {sum(1 for c in compound_tables.compounds if c.has_structure)} with a structure, "
        f"{len(compound_tables.conflicts)} discrepancies between sources",
        reporter,
    )
    summary = {
        "mibig": {**mibig_mod.fungal_summary(entries), **({"positions": positions_summary} if positions_summary is not None else {})},
        "funbgcs": funbgcs_mod.cluster_summary(clusters),
        "crosswalk": {
            **crosswalk_mod.crosswalk_summary(crosswalk_rows, len(clusters), sum(1 for e in entries if e.proteins)),
            "query_proteins": n_queries,
            "hits": len(hits),
        },
        "compounds": compound_tables.summary,
        "mibig_retired": retired_mod.summary(retired),
    }
    return Tables(entries, clusters, crosswalk_rows, summary, compound_tables.compounds, compound_tables.conflicts, list(requests), retired, retired_index)


def write_tables(tables: Tables, directory: Path) -> dict[str, dict[str, Any]]:
    """The five tables in ``directory``; for each its size, sha256 and number of records."""
    directory.mkdir(parents=True, exist_ok=True)
    (directory / MIBIG_ENTRIES_FILE).write_text("".join(dump_json_line(e.to_dict()) + "\n" for e in tables.entries), encoding="utf-8")
    (directory / FUNBGCS_CLUSTERS_FILE).write_text("".join(dump_json_line(c.to_dict()) + "\n" for c in tables.clusters), encoding="utf-8")
    (directory / CROSSWALK_FILE).write_text(crosswalk_mod.crosswalk_text(tables.crosswalk), encoding="utf-8")
    (directory / COMPOUNDS_FILE).write_text(table_text(COMPOUND_COLUMNS, (c.to_row() for c in tables.compounds)), encoding="utf-8")
    (directory / COMPOUND_CONFLICTS_FILE).write_text(table_text(CONFLICT_COLUMNS, (c.to_row() for c in tables.conflicts)), encoding="utf-8")
    (directory / RETIRED_FASTA_FILE).write_text(retired_mod.fasta_text(tables.retired), encoding="utf-8")
    counts = {
        RETIRED_FASTA_FILE: sum(len(e.proteins) for e in tables.retired),
        MIBIG_ENTRIES_FILE: len(tables.entries),
        FUNBGCS_CLUSTERS_FILE: len(tables.clusters),
        CROSSWALK_FILE: len(tables.crosswalk),
        COMPOUNDS_FILE: len(tables.compounds),
        COMPOUND_CONFLICTS_FILE: len(tables.conflicts),
    }
    return {
        name: {"records": counts[name], "size": (directory / name).stat().st_size, "sha256": sha256_file(directory / name)}
        for name in TABLES
    }


def pubchem_record(requests: Sequence[pubchem_mod.PubchemRequest], cache: pubchem_mod.PubchemCache) -> dict[str, Any]:
    """What the manifest says of the PubChem answers the compound table rests on (the requests of THIS build, not every file in the cache):
    how many, of which kind and status, the days they were retrieved and one sha256 over all of them (:func:`~.pubchem.cache_digest`)."""
    responses = []
    for request in requests:
        response = cache.get(request)
        if response is None:
            raise pubchem_mod.PubchemError(f"the answer to {request.kind} {request.query!r} is not recorded in {cache.directory}")
        responses.append(response)
    days = sorted({response.retrieved for response in responses})
    return {
        "requests": len(responses),
        "by_kind": {kind: sum(1 for r in responses if r.request.kind == kind) for kind in (pubchem_mod.KIND_NAME, pubchem_mod.KIND_CID)},
        "by_http_status": {str(status): sum(1 for r in responses if r.http_status == status) for status in sorted({r.http_status for r in responses})},
        "retrieved_first": days[0] if days else None,
        "retrieved_last": days[-1] if days else None,
        "responses_sha256": pubchem_mod.cache_digest(responses),
        "cache": PUBCHEM_CACHE_DIR.as_posix(),
        "release": "none: PubChem has no release number; the date of each answer is in its cache file",
    }


def manifest_for(
    tables: Tables,
    outputs: Mapping[str, Mapping[str, Any]],
    refhits: RefhitsInputs,
    taxonomy: Taxonomy,
    parameters: Mapping[str, Any],
    diamond_version: str,
    data_pins: Sequence[PinnedFile],
    pubchem_record: Mapping[str, Any],
    toolkit: Mapping[str, str],
    kcb: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The manifest. It holds no time, no path and no host name: the same inputs give the same bytes."""
    provenance = taxonomy.provenance()
    return {
        "tool": TOOL,
        "builder_version": BUILDER_VERSION,
        "schema_version": SCHEMA_VERSION,
        "sources": expected_sources(),
        "inputs": {
            "data_repo_files": {
                "genbank": sum(1 for pin in data_pins if pin.name.startswith(f"{funbgcs_mod.GENBANK_DIR}/")),
                "total": len(data_pins),
            },
            "retired_proteins": {"index": tables.retired_index, "records_sha256": retired_mod.pins_sha256()},
        },
        "refhits": dict(refhits.record),
        "kcb": dict(kcb) if kcb is not None else None,
        "taxonomy": {key: provenance.get(key) for key in ("database", "snapshot_date", "source_name", "source_sha256")},
        "parameters": dict(parameters),
        "diamond_version": diamond_version,
        "diamond_options": list(crosswalk_mod.search_options(parameters)),
        "pubchem": dict(pubchem_record),
        "structure_toolkit": dict(toolkit),
        "outputs": {name: dict(record) for name, record in outputs.items()},
        "counts": tables.summary,
    }


def build_installation(
    root: Path,
    reporter: PipelineReporter | None = None,
    fetch: Callable[[str, Path], tuple[int, str]] = refhits_db.download,
    threads: int | None = None,
    refhits: RefhitsInputs | None = None,
    taxonomy_factory: Callable[[], Taxonomy] = Taxonomy.open_installed,
    search: SearchFunction = crosswalk_mod.run_search,
    diamond_version: Callable[[], str] | None = None,
    pubchem_client: pubchem_mod.PubchemClient | None = None,
    offline: bool = False,
    nuccore_client: Callable[[], ncbi_nuccore.NuccoreClient] | None = None,
    makedb: MakeDatabase = refhits_db._makedb,
    retired_pins: Sequence[Mapping[str, str]] | None = None,
    kcb_dir: Path | None = None,
) -> dict[str, Any]:
    """Fetch (or take from ``<root>/cache``) the pinned files and PubChem's answers, build the five tables and write them with the
    manifest. The tables land in ``root`` only when all are built and the manifest is written last (no manifest means not installed,
    so an installation of another build is never left half replaced and described as complete). ``offline`` (a rebuild that must not
    open the network) refuses a PubChem answer the cache lacks; otherwise ``pubchem_client`` (default: a real one) is asked for it.
    Returns the manifest."""
    threads = threads or available_cpus()
    refhits = refhits or refhits_inputs()
    kcb_proteins, kcb = kcb_inputs(kcb_dir)
    parameters = expected_parameters()
    root.mkdir(parents=True, exist_ok=True)
    cache = root / CACHE_DIR
    pins = read_data_pins()
    started = time.monotonic()
    _say(f"{TOOL}: MIBiG {refhits_db.MIBIG_RELEASE_LABEL} and FunBGCs: taking the pinned files from {cache} or downloading them", reporter)
    mibig_tar = cached_pinned_file(MIBIG_JSON, cache / "mibig", fetch)
    proteins_csv = cached_pinned_file(PROTEINS_CSV, cache / "funbgcs", fetch)
    data_dir = cached_data_repo(pins, cache / f"funbgcex-data-{DATA_REPO_COMMIT[:8]}", fetch, reporter)
    version = (diamond_version or (lambda: refhits_db.diamond_version(TimeLimit.fixed("diamond version", 60, "fixed (probe)"))))()
    taxonomy = _pinned_taxonomy(taxonomy_factory)
    pubchem_cache = pubchem_mod.PubchemCache(root / PUBCHEM_CACHE_DIR)
    client = None if offline else (pubchem_client or pubchem_mod.PubchemClient())

    def pubchem_answers(requests: Sequence[pubchem_mod.PubchemRequest]) -> compounds_mod.Lookup:
        def progress(done: int, total: int, sent: int) -> None:
            _say(f"{TOOL}: PubChem: {done} of {total} answers recorded", reporter)

        pubchem_mod.retrieve(requests, pubchem_cache, client, progress)

        def lookup(request: pubchem_mod.PubchemRequest) -> pubchem_mod.PubchemResponse:
            response = pubchem_cache.get(request)
            if response is None:
                raise pubchem_mod.PubchemError(f"the answer to {request.kind} {request.query!r} is not recorded in {pubchem_cache.directory}")
            return response

        return lookup

    with taxonomy, tempfile.TemporaryDirectory(dir=root, prefix=".build-") as tmp:
        staging = Path(tmp)
        tables = build_tables(
            mibig_tar=mibig_tar,
            proteins_csv=proteins_csv,
            data_dir=data_dir,
            refhits=refhits,
            taxonomy=taxonomy,
            parameters=parameters,
            workdir=staging,
            threads=threads,
            pubchem=pubchem_answers,
            nuccore=retired_mod.cached_fetch(root / retired_mod.NUCCORE_CACHE_DIR, None if offline else (nuccore_client or ncbi_nuccore.client_from_environment)),
            search=search,
            makedb=makedb,
            retired_pins=retired_pins,
            reporter=reporter,
            kcb_proteins=kcb_proteins,
        )
        outputs = write_tables(tables, staging)
        manifest = manifest_for(
            tables,
            outputs,
            refhits,
            taxonomy,
            parameters,
            version,
            pins,
            pubchem_record(tables.pubchem_requests, pubchem_cache),
            compounds_mod.rdkit_versions(),
            kcb,
        )
        part = staging / f"{MANIFEST_FILE}.part"
        part.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (root / MANIFEST_FILE).unlink(missing_ok=True)
        (root / RETIRED_DMND_FILE).unlink(missing_ok=True)
        for name in TABLES:
            os.replace(staging / name, root / name)
        if tables.retired_index:
            os.replace(staging / tables.retired_index, root / tables.retired_index)
        os.replace(part, root / MANIFEST_FILE)
    _say(f"{TOOL}: built in {time.monotonic() - started:.0f} s", reporter)
    return manifest


# --------------------------------------------------------------------------------------------------------------------
# The pre-flight and setup


def manifest_problems(manifest: Mapping[str, Any], root: Path) -> list[str]:
    """What makes the installation in ``root`` not the one this package's pins and rules build (empty: it is): the builder and
    schema versions, the pins, the parameters, the five tables at the recorded size and sha256, the NCBI Taxonomy the taxa were
    resolved with, the two lists of the compound table (the name rules and the PI's synonyms) it was made with, and the ``refhits``
    databases the tables were made from."""
    errors: list[str] = []
    if manifest.get("builder_version") != BUILDER_VERSION or manifest.get("schema_version") != SCHEMA_VERSION:
        errors.append(
            f"{root} was built by builder {manifest.get('builder_version')} / schema {manifest.get('schema_version')}, "
            f"this package's are {BUILDER_VERSION} / {SCHEMA_VERSION}"
        )
    recorded_sources = manifest.get("sources") or {}
    expected = expected_sources()
    if recorded_sources.get("mibig") != expected["mibig"]:
        errors.append(f"the MIBiG release the tables of {root} were built from is not the pinned {refhits_db.MIBIG_RELEASE_LABEL}")
    if recorded_sources.get("funbgcs") != expected["funbgcs"]:
        errors.append(
            f"the FunBGCs releases the tables of {root} were built from are not the pinned ones "
            f"(the data repository commit {DATA_REPO_COMMIT[:8]}, its file pins, the refhits proteins.csv)"
        )
    if recorded_sources.get("mibig_retired") != expected["mibig_retired"]:
        errors.append(f"the tables of {root} were built with another content manifest of the retired MIBiG entries' proteins than this package's ({retired_mod.PINS_FILE})")
    if recorded_sources.get("pubchem") != expected["pubchem"]:
        errors.append(
            f"the compound table of {root} was built with other name rules or another synonym table than this package's "
            f"(resources/curated_bgc/{compounds_mod.RULES_FILE}, {compounds_mod.SYNONYMS_FILE}) or with other PubChem properties"
        )
    if manifest.get("parameters") != expected_parameters():
        errors.append(f"the tables of {root} were built with other parameters than the package's TOOL_DEFAULTS['curated_bgc']")
    outputs = manifest.get("outputs") or {}
    for name in TABLES:
        path = root / name
        record = outputs.get(name) or {}
        if not path.is_file():
            errors.append(f"{path} is missing")
        elif path.stat().st_size != record.get("size"):
            errors.append(f"{path} is not the file its manifest records (size)")
        elif sha256_file(path) != record.get("sha256"):
            errors.append(f"{path} is not the file its manifest records (sha256)")
    if ((manifest.get("inputs") or {}).get("retired_proteins") or {}).get("index"):
        index = root / RETIRED_DMND_FILE
        if not index.is_file() or index.stat().st_size == 0:
            errors.append(f"{index} (the DIAMOND index of the retired MIBiG entries' proteins) is missing or empty")
    if (manifest.get("taxonomy") or {}).get("source_sha256") != refhits_db.pinned_taxonomy_sha256():
        errors.append(f"the taxa of the tables of {root} were resolved with another NCBI Taxonomy than the package's pinned archive")
    errors.extend(_refhits_problems(manifest))
    errors.extend(_kcb_problems(manifest))
    return errors


def _refhits_problems(manifest: Mapping[str, Any]) -> list[str]:
    root = refhits_db.refhits_root()
    path = root / refhits_db.MANIFEST_FILE
    if not path.is_file():
        return [f"the characterized-reference databases the tables were made from are not installed ({path} missing). Run 'funsuite setup --tools refhits' and then 'funsuite setup --tools {TOOL}'.{asset_root_hint('refhits')}"]
    try:
        installed = refhits_record(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        return [f"{path} cannot be read ({exc})"]
    if installed != manifest.get("refhits"):
        return [f"the refhits databases in {root} are not the ones the tables were built from (their manifest records other releases or checksums); run 'funsuite setup --tools {TOOL}' again"]
    return []


def _kcb_problems(manifest: Mapping[str, Any]) -> list[str]:
    """The positions of the MIBiG genes were read from one KnownClusterBlast 5.0 build: the installed one must be it (a manifest that records none was built without positions)."""
    recorded = manifest.get("kcb")
    if recorded is None:
        return []
    directory = kcb_mibig5.database_dir()
    if not (directory / kcb_mibig5.MANIFEST_FILE).is_file():
        return [f"the KnownClusterBlast {kcb_mibig5.RELEASE_LABEL} build the gene positions were read from is not installed ({directory}). Run 'funsuite setup --tools kcb_mibig5' and then 'funsuite setup --tools {TOOL}'.{asset_root_hint('antismash')}"]
    if kcb_record(directory) != recorded:
        return [f"the KnownClusterBlast build in {directory} is not the one the gene positions of the tables were read from; run 'funsuite setup --tools {TOOL}' again"]
    return []


def check_curated_bgc_health() -> dict[str, Any]:
    """The pre-flight of the curated BGC reference tables: a manifest written by this builder for these pins, the five tables there
    at their recorded size and sha256, the pinned NCBI Taxonomy and the ``refhits`` databases the tables were made from. About a
    second (it hashes the tables). Nothing runs and nothing is downloaded."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    root = curated_bgc_root()
    manifest_file = root / MANIFEST_FILE
    status["assets"]["manifest"] = manifest_file.is_file()
    status["assets"][RETIRED_DMND_FILE] = (curated_bgc_root() / RETIRED_DMND_FILE).is_file()
    if not manifest_file.is_file():
        status["ready"] = False
        status["errors"].append(f"The curated BGC reference tables are not installed ({manifest_file} missing). {SETUP_HINT}{asset_root_hint(TOOL)}")
        return status
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        status["ready"] = False
        status["errors"].append(f"{manifest_file} cannot be read ({exc}). {SETUP_HINT}")
        return status
    for name in TABLES:
        status["assets"][name] = (root / name).is_file()
    problems = manifest_problems(manifest, root)
    if problems:
        status["ready"] = False
        status["errors"].append("; ".join(problems) + f". {SETUP_HINT}{asset_root_hint(TOOL)}")
    counts = manifest.get("counts") or {}
    status["mibig_entries"] = (counts.get("mibig") or {}).get("entries")
    status["funbgcs_entries"] = (counts.get("funbgcs") or {}).get("fbgc_entries")
    status["crosswalk_pairs"] = (counts.get("crosswalk") or {}).get("pairs")
    status["compounds"] = (counts.get("compounds") or {}).get("compounds")
    return status


def bootstrap_curated_bgc(reporter: PipelineReporter | None = None) -> Path:
    """``funsuite setup --tools curated_bgc``: take the pinned files and PubChem's recorded answers from the cache or fetch them, build the
    five tables from them and the installed ``refhits`` and ``taxdump`` and write the manifest. An installation that is complete for
    these pins is kept."""
    root = curated_bgc_root()
    health = check_curated_bgc_health()
    if health.get("ready"):
        _say(
            f"{TOOL}: present in {root} ({health.get('mibig_entries')} MIBiG entries, {health.get('funbgcs_entries')} FunBGCs entries, "
            f"{health.get('crosswalk_pairs')} crosswalk pairs, {health.get('compounds')} compounds)",
            reporter,
        )
        return root
    refhits_health = refhits_db.check_refhits_health()
    if not refhits_health.get("ready"):
        raise RuntimeError(
            "the curated BGC tables are made from the installed characterized-reference databases, which are not ready: "
            + "; ".join(str(e) for e in refhits_health.get("errors", []))
            + " Run 'funsuite setup --tools refhits' first."
        )
    refhits_db.diamond_binary()
    try:
        import rdkit  # noqa: F401
    except ImportError as exc:
        raise RuntimeError(
            "the compound structure table is described with RDKit (formula, mass, InChIKey), which comes with environment.yml "
            "(conda-forge rdkit); run 'funsuite setup' from the funsuite-bgc-np environment. Nothing is pip-installed."
        ) from exc
    _say(
        f"{TOOL}: building the curated BGC reference tables in {root} (about 6 MB of MIBiG and proteins.csv and 18 MB of the FunBGCs data repository "
        f"to download once, and about 1,700 PubChem answers at no more than {1 / pubchem_mod.MIN_INTERVAL_S:.0f} requests a second, all kept in {root / CACHE_DIR})",
        reporter,
    )
    manifest = build_installation(root, reporter)
    counts = manifest["counts"]
    _say(
        f"{TOOL}: {counts['mibig']['entries']} MIBiG entries, {counts['funbgcs']['fbgc_entries']} FunBGCs entries "
        f"({counts['funbgcs']['position_basis_genbank']} with GenBank positions), {counts['crosswalk']['pairs']} crosswalk pairs and "
        f"{counts['compounds']['compounds']} compounds in {root}",
        reporter,
    )
    return root
