"""KnownClusterBlast data built from MIBiG 5.0rc1 with antiSMASH's own builder (T536).

antiSMASH's KnownClusterBlast compares a region with the reference clusters of ``<databases>/knownclusterblast/<version>/``
(``clusters.txt``, ``proteins.fasta`` and the DIAMOND database ``proteins.dmnd``). antiSMASH has released that data only for
MIBiG 3.1 and 4.0 (``releases/knownclusterblast/``), nothing for MIBiG 5, whose newest file is the pre-release 5.0rc1 (T491).
antiSMASH 8.0.4 and :func:`funsuite_bgc_np.mibig_blast.find_mibig_database` both read only NUMERIC directory names and take the
newest, so a ``5.0`` directory moves antiSMASH's own KnownClusterBlast, FunSuite's MIBiG search and the MIBiG label rule
(``consolidation/mibig_label.py``) to 5.0rc1 together; the ``4.0`` directory stays where antiSMASH put it and is no longer the
newest.

Nothing of upstream is re-implemented. ``funsuite setup --tools kcb_mibig5`` (:func:`bootstrap_kcb_mibig5`) runs

* ``knownclusterblast/generate_knownclusterblast.py`` of https://github.com/antismash/generate-databases at the commit
  :data:`GENERATE_DATABASES_COMMIT` (the last commit of the repository; AGPL-3.0-or-later, downloaded by size and sha256 and never
  vendored), which imports ``python-mibig`` (https://github.com/mibig-secmet/python-mibig, commit
  :data:`PYTHON_MIBIG_COMMIT`, installed by ``workflow/envs/kcb.post-deploy.sh``) to read each entry, in the helper environment
  ``funsuite-kcb`` (``workflow/envs/kcb.yaml``, ``FUNSUITE_KCB_ENV``), and
* ``diamond makedb`` of the DIAMOND of ``funsuite-antismash`` (the DIAMOND antiSMASH runs, so antiSMASH finds ``proteins.dmnd``
  newer than ``proteins.fasta`` and compatible and never rebuilds it).

**What the builder reads.** Per entry a directory ``<entry>.<version>/`` with the entry's ``annotations.json`` and
``<entry>.gbk`` (one record whose CDS features carry ``/translation``): this is how antiSMASH's released ``kcb_4.0`` names its
clusters (``BGC0000001.5``: the entry and its JSON ``version``). The builder writes ``clusters.txt``, ``proteins.fasta`` (a
header of two fields), ``legacy_proteins.fasta`` (the seven fields antiSMASH 8.0.4 parses: ``<entry>|c1|<start>-<end>|<strand>|
<locus tag>|<annotation>|<identifier>``) and ``clusters.json``. antiSMASH 8.0.4 reads the seven-field format from
``proteins.fasta`` (``clusterblast/core.py`` ``parse_subject``), and so does its released ``kcb_4.0``, so the install is the
builder's ``legacy_proteins.fasta`` as ``proteins.fasta``.

**The GenBank files** are data preparation, not part of the builder: the entries whose loci (accession.version and coordinates)
are the ones the MIBiG 4.0 JSON recorded take MIBiG 4.0's own GenBank file (Zenodo record 14835872: the antiSMASH-annotated
region of each entry, the very files antiSMASH's ``kcb_4.0`` was built from); every other active entry of 5.0rc1 (160 new, 15
whose loci changed, 1 with no 4.0 file) is the record NCBI nuccore serves for its locus (``ncbi_nuccore``: ``efetch`` with
``seq_start`` / ``seq_stop`` at most 3 requests a second; only the CDS wholly inside the locus, translated and checked against
the record's own ``/translation``; sorted by position, as antiSMASH's region files are). The first route reproduces antiSMASH's
released kcb_4.0 (``docs/bgc_mining.md``); the second is measured against the first on entries that have both.

**Pinned by content.** ``resources/kcb/mibig_5.0rc1_kcb.tsv`` (written by ``resources/kcb/build_kcb_manifest.py``) holds, per
entry, its version, its loci, the NCBI record each locus was fetched as, the route, the number of its proteins and the sha256 of
what the builder wrote for it (its ``clusters.txt`` line and its FASTA records, header and sequence); setup refuses to install a
build that differs from it in any column, so a record NCBI re-annotated stops setup loudly instead of changing the references.

**The version label.** The directory is named ``5.0`` because antiSMASH reads only numbers; ``funsuite_kcb_manifest.json`` beside
the data says what it is, ``5.0rc1 (pre-release)``, and :func:`release_label` / :func:`data_version_label` read it wherever a
version is recorded or shown (never guessed from the directory name).

Everything here is setup only: a run reads the installed files (:func:`check_kcb_mibig5_health` verifies them) and downloads
nothing.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import tarfile
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import ncbi_nuccore
from .consolidation.models import upstream_method
from .defaults import TOOL_DEFAULTS
from .mining import ANTISMASH_ENV_VAR, antismash_database_dir
from .refhits_db import (
    _MIBIG_ZENODO,
    MIBIG_JSON_4,
    MIBIG_JSON_5,
    MIBIG_RELEASE,
    MIBIG_RELEASE_LABEL,
    Locus,
    PinnedFile,
    _loci_of,
    _locus_span,
    _tar_members,
    download,
    fetch_pinned,
)
from .reporting import PipelineReporter, TimeLimit, run_process
from .tool_assets import asset_root_hint
from .tool_envs import env_bin_dir, env_python, tool_subprocess_env, unset_variable_note

logger = logging.getLogger("funsuite.kcb_mibig5")

#: The ``funsuite setup`` tool and the pre-flight's name.
TOOL = "kcb_mibig5"
KCB_ENV_VAR = "FUNSUITE_KCB_ENV"
KCB_ENV_FILE = "workflow/envs/kcb.yaml"
KCB_ENV_NAME = "funsuite-kcb"
SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (nothing is downloaded or built at run time)."

#: Version of this builder's recipe: the data preparation and the install layout (the manifest records it).
BUILDER_VERSION = "1"
#: The directory name antiSMASH reads (it accepts only numbers, so ``5.0rc1`` cannot be one) and what it holds.
DATABASE_VERSION = "5.0"
RELEASE = MIBIG_RELEASE
RELEASE_LABEL = MIBIG_RELEASE_LABEL
MANIFEST_FILE = "funsuite_kcb_manifest.json"
INSTALLED_FILES: tuple[str, ...] = ("clusters.txt", "proteins.fasta", "proteins.dmnd")

#: The builder: antiSMASH's own ``generate-databases`` at its last commit (checked 2026-10-29: the repository's newest commit, and
#: the last commit that touched ``knownclusterblast/``). AGPL-3.0-or-later (its ``LICENSE.txt``), the package's own licence.
GENERATE_DATABASES_REPO = "https://github.com/antismash/generate-databases"
GENERATE_DATABASES_COMMIT = "e1331ddc2872ec8c510b34704efefd26c3d1d64c"
BUILDER = PinnedFile(
    "generate_knownclusterblast.py",
    f"https://raw.githubusercontent.com/antismash/generate-databases/{GENERATE_DATABASES_COMMIT}/knownclusterblast/generate_knownclusterblast.py",
    9208,
    "1e2b359ed860ed42baefa1be7b317229fe2e015ab4c0f21267c39426495898e1",
)
#: ``python-mibig`` as ``workflow/envs/kcb.post-deploy.sh`` installs it (its archive of this commit, sha256-pinned there).
PYTHON_MIBIG_REPO = "https://github.com/mibig-secmet/python-mibig"
PYTHON_MIBIG_COMMIT = "df047fe41cae83965ff59b0464c195899062ddc7"
PYTHON_MIBIG_ARCHIVE_SHA256 = "eea6556461b444869e41f83beede1cc353481108bca90eee2a9414a330f2bae9"
#: MIBiG 4.0's GenBank files (the antiSMASH-annotated regions): the pins of Zenodo record 14835872 (CC BY 4.0; its md5 is
#: 4e905ea01e4d8990e24c36161aea5fbd).
MIBIG_GBK_4 = PinnedFile(
    "mibig_gbk_4.0.tar.gz",
    f"{_MIBIG_ZENODO}/mibig_gbk_4.0.tar.gz?download=1",
    83652126,
    "43543f9c85316bc44e555dd2c6c37331b1a56150218b204dc14e623ea66e834b",
)
SOURCE_FILES: tuple[PinnedFile, ...] = (BUILDER, MIBIG_JSON_5, MIBIG_JSON_4, MIBIG_GBK_4)

#: The one reason an active entry is left out: its locus is not MIBiG 4.0's, so its GenBank file would come from NCBI, and the entry
#: lists genes MIBiG added itself (``genes.to_add``: coordinates on the record and, mostly, no translation, because the record
#: carries no CDS there). Deriving their proteins is MIBiG's step, not NCBI's or the builder's, and FunSuite does not guess it
#: (the same rule as ``refhits_db.read_mibig``, T491); the entries that do have a 4.0 GenBank file already carry those genes.
LEFT_OUT_TO_ADD = "genes.to_add: MIBiG added genes the NCBI record does not annotate"
#: The other reason (T536): the NCBI record of the locus holds more proteins than ``TOOL_DEFAULTS["kcb_mibig5"]["max_entry_genes"]``,
#: so the locus is a genome, not a cluster (``funsuite-heuristic:kcb-oversized-entry``).
LEFT_OUT_OVERSIZED = "oversized: the NCBI record of the locus is a genome, not a cluster"

#: Where an entry's GenBank file came from (``KcbEntry.route``).
ROUTE_GBK_4 = "mibig_gbk_4.0"
ROUTE_NCBI = "ncbi_nuccore"
CONTENT_FILE = "mibig_5.0rc1_kcb.tsv"
CONTENT_COLUMNS: tuple[str, ...] = ("entry", "entry_version", "route", "loci", "record", "proteins", "sha256")
#: The base the MIBiG 4.0 GenBank archive holds its files under.
GBK_4_DIRECTORY = "mibig_gbk_4.0"
_BGC_ID = re.compile(r"^BGC\d{7}$")


class KcbBuildError(RuntimeError):
    """The KnownClusterBlast data could not be built (a source moved, a record is unusable, the builder failed)."""


class KcbContentMismatch(KcbBuildError):
    """What a build made is not what the committed content manifest pins."""


def content_path() -> Path:
    from importlib import resources

    return Path(str(resources.files("funsuite_bgc_np") / "resources" / "kcb" / CONTENT_FILE))


def content_sha256(path: Path | None = None) -> str | None:
    """The sha256 of the committed content manifest (or of ``path``); ``None`` when there is none yet."""
    target = Path(path) if path is not None else content_path()
    return hashlib.sha256(target.read_bytes()).hexdigest() if target.is_file() else None


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


# --------------------------------------------------------------------------------------------------------------------
# The entries and where each one's GenBank file comes from


@dataclass(frozen=True)
class KcbEntry:
    """One active entry of MIBiG 5.0rc1 as the build treats it: its 5.0rc1 ``version`` (the cluster is ``<entry>.<version>``),
    its loci as the JSON names them, the route of its GenBank file and the NCBI record each locus was fetched as."""

    accession: str
    version: str
    loci: tuple[Locus, ...]
    route: str
    record: tuple[str, ...] = ()

    @property
    def cluster_id(self) -> str:
        return f"{self.accession}.{self.version}"


@dataclass
class KcbPlan:
    """The active entries of the pinned 5.0rc1 archive, each entry's JSON as published, and the counts the build reports."""

    entries: list[KcbEntry]
    raw_json: dict[str, bytes]
    status_counts: dict[str, int] = field(default_factory=dict)
    without_gbk_4: list[str] = field(default_factory=list)
    #: Active entries the build leaves out, with the reason (:data:`LEFT_OUT_TO_ADD`).
    left_out: dict[str, str] = field(default_factory=dict)


def plan_entries(json5_tar: Path, json4_tar: Path, gbk4_names: Sequence[str]) -> KcbPlan:
    """The entries to build: status ``active`` of the 5.0rc1 archive (the entries antiSMASH's kcb_4.0 holds are the active ones of
    4.0), whatever their taxon (KnownClusterBlast is all taxa). An entry takes MIBiG 4.0's GenBank file when 4.0 has the same loci
    (accession.version, coordinates, in order) and a GenBank file for the entry (``gbk4_names``), else NCBI's record of its locus."""
    status_counts: dict[str, int] = {}
    active: dict[str, tuple[dict[str, Any], bytes]] = {}
    for _name, data in _tar_members(json5_tar, ".json"):
        entry = json.loads(data)
        status = str(entry.get("status"))
        status_counts[status] = status_counts.get(status, 0) + 1
        if status == "active":
            active[str(entry["accession"])] = (entry, data)
    loci4: dict[str, tuple[Locus, ...]] = {}
    for _name, data in _tar_members(json4_tar, ".json"):
        entry = json.loads(data)
        loci4[str(entry["accession"])] = _loci_of(entry)
    have_gbk4 = set(gbk4_names)
    entries: list[KcbEntry] = []
    without: list[str] = []
    left_out: dict[str, str] = {}
    for accession in sorted(active):
        entry, _data = active[accession]
        if not _BGC_ID.match(accession):
            raise KcbBuildError(f"{accession} is not a MIBiG entry id")
        version = entry.get("version")
        if not isinstance(version, int) or isinstance(version, bool) or version < 1:
            raise KcbBuildError(f"{accession}: the entry's version {version!r} is not a positive integer")
        loci = _loci_of(entry)
        if accession in loci4 and loci4[accession] == loci and accession in have_gbk4:
            route = ROUTE_GBK_4
        else:
            route = ROUTE_NCBI
            if (entry.get("genes") or {}).get("to_add"):
                left_out[accession] = LEFT_OUT_TO_ADD
                continue
            if accession in loci4 and loci4[accession] == loci:
                without.append(accession)
        entries.append(KcbEntry(accession, str(version), loci, route))
    return KcbPlan(entries, {accession: data for accession, (_e, data) in active.items()}, status_counts, without, left_out)


def gbk4_member_names(gbk4_tar: Path) -> list[str]:
    """The entries MIBiG 4.0's GenBank archive holds a file for."""
    names: list[str] = []
    with tarfile.open(gbk4_tar, "r:*") as archive:
        for member in archive:
            base = os.path.basename(member.name)
            if member.isfile() and base.endswith(".gbk") and _BGC_ID.match(base[:-4]):
                names.append(base[:-4])
    return names


def write_data_directory(
    plan: KcbPlan,
    gbk4_tar: Path,
    data_dir: Path,
    fetch: Callable[[str, int | None, int | None], str] | None,
    pinned_records: Mapping[str, Sequence[str]] | None = None,
) -> tuple[dict[str, tuple[str, ...]], dict[str, int], int]:
    """The builder's input: ``<data_dir>/<entry>.<version>/annotations.json`` (the entry's JSON as 5.0rc1 publishes it) and
    ``<entry>.gbk``. An NCBI-route entry that holds more than ``TOOL_DEFAULTS["kcb_mibig5"]["max_entry_genes"]`` proteins is left out (``plan.left_out``,
    :data:`LEFT_OUT_OVERSIZED`) and removed from ``plan.entries``. Returns the NCBI record each fetched entry came from, what the NCBI route left out (by reason) and the number
    of requests. ``pinned_records`` (entry -> accession.version per locus, as the committed content manifest records them)
    makes setup fetch the exact version of a locus whose accession the JSON names without one."""
    directory: dict[str, Path] = {}
    for entry in plan.entries:
        target = data_dir / entry.cluster_id
        target.mkdir(parents=True, exist_ok=True)
        (target / "annotations.json").write_bytes(plan.raw_json[entry.accession])
        directory[entry.accession] = target
    wanted = {entry.accession for entry in plan.entries if entry.route == ROUTE_GBK_4}
    written: set[str] = set()
    with tarfile.open(gbk4_tar, "r:*") as archive:
        for member in archive:
            base = os.path.basename(member.name)
            if not (member.isfile() and base.endswith(".gbk") and base[:-4] in wanted):
                continue
            handle = archive.extractfile(member)
            assert handle is not None
            (directory[base[:-4]] / base).write_bytes(handle.read())
            written.add(base[:-4])
    if written != wanted:
        raise KcbBuildError(f"MIBiG 4.0's GenBank archive lacks {', '.join(sorted(wanted - written)[:10])}")
    records: dict[str, tuple[str, ...]] = {}
    left_out: dict[str, int] = {}
    requests = 0
    for entry in plan.entries:
        if entry.route != ROUTE_NCBI:
            continue
        if len(entry.loci) != 1:
            raise KcbBuildError(
                f"{entry.accession}: {len(entry.loci)} loci; the NCBI route builds one GenBank record per entry and 5.0rc1 has "
                "no such entry today (card T536: extend the route, or wait for a 5.0 GenBank archive)"
            )
        if fetch is None:
            raise KcbBuildError(f"{entry.accession}: its locus is not MIBiG 4.0's, so its record comes from NCBI nuccore, and no fetcher was given")
        locus_accession, start_, stop_ = entry.loci[0]
        start, stop = _locus_span(start_, stop_)
        asked = locus_accession
        pins = (pinned_records or {}).get(entry.accession) or ()
        if "." not in asked and pins and pins[0].partition(".")[0] == asked:
            asked = pins[0]
        requests += 1
        text, found = ncbi_nuccore.locus_genbank(
            fetch(asked, start, stop), asked, None if start is None or stop is None else stop - start + 1, entry.accession
        )
        if not found.proteins:
            raise KcbBuildError(f"{entry.accession}: NCBI's record {found.record_id} holds no usable CDS in {locus_accession}:{start_}-{stop_}")
        if len(found.proteins) > TOOL_DEFAULTS["kcb_mibig5"]["max_entry_genes"]:
            plan.left_out[entry.accession] = LEFT_OUT_OVERSIZED
            shutil.rmtree(directory[entry.accession])
            continue
        for reason, count in found.left_out.items():
            left_out[reason] = left_out.get(reason, 0) + count
        (directory[entry.accession] / f"{entry.accession}.gbk").write_text(text, encoding="utf-8")
        records[entry.accession] = (found.record_id,)
    plan.entries = [entry for entry in plan.entries if entry.accession not in plan.left_out]
    return records, left_out, requests


# --------------------------------------------------------------------------------------------------------------------
# The builder


def builder_python() -> Path:
    """The interpreter of ``funsuite-kcb``; :class:`KcbBuildError` saying why when it cannot be used."""
    python = env_python(KCB_ENV_VAR)
    hint = (
        f"'funsuite setup --tools {TOOL}' creates {KCB_ENV_FILE} (conda env '{KCB_ENV_NAME}') and stores {KCB_ENV_VAR}; "
        f"otherwise point {KCB_ENV_VAR} at that environment's prefix or bin/ directory"
    )
    if python is None:
        raise KcbBuildError(f"The KnownClusterBlast builder environment is not configured: {hint}.{unset_variable_note(KCB_ENV_VAR)}")
    if not (python.is_file() and os.access(python, os.X_OK)):
        raise KcbBuildError(f"{KCB_ENV_VAR} names {python.parent}, which has no python: {hint}.")
    return python


def antismash_diamond() -> Path:
    """The ``diamond`` of ``funsuite-antismash``: the DIAMOND antiSMASH runs, which builds ``proteins.dmnd``."""
    bin_dir = env_bin_dir(ANTISMASH_ENV_VAR)
    if bin_dir is None:
        raise KcbBuildError(
            f"{ANTISMASH_ENV_VAR} is not set, so the DIAMOND of antiSMASH's environment cannot build proteins.dmnd: "
            f"'funsuite setup --tools {TOOL}' installs the antismash tool first.{unset_variable_note(ANTISMASH_ENV_VAR)}"
        )
    binary = bin_dir / "diamond"
    if not (binary.is_file() and os.access(binary, os.X_OK)):
        raise KcbBuildError(f"{ANTISMASH_ENV_VAR} names {bin_dir}, which lacks 'diamond': run 'funsuite setup --tools antismash'.")
    return binary


def _diamond_version(binary: Path) -> str:
    result = run_process([str(binary), "version"], limit=TimeLimit.probe("'diamond version' of antiSMASH's environment"), capture_output=True, text=True, check=False)
    found = re.search(r"diamond version (\S+)", f"{result.stdout}\n{result.stderr}")
    if result.returncode != 0 or not found:
        raise KcbBuildError(f"'diamond version' gave no version (exit {result.returncode}): {(result.stderr or '').strip()[-300:]}")
    return found.group(1)


def run_builder(python: Path, builder: Path, data_dir: Path, out_dir: Path) -> None:
    """``python generate_knownclusterblast.py --data-dir <data_dir>`` with ``out_dir`` as the working directory (the builder writes
    ``clusters.txt``, ``proteins.fasta``, ``legacy_proteins.fasta`` and ``clusters.json`` there), in ``funsuite-kcb``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    result = run_process(
        [str(python), str(builder), "--data-dir", str(data_dir)],
        limit=TimeLimit.fixed("generate_knownclusterblast.py", 3600, f"fixed (funsuite setup --tools {TOOL})"),
        capture_output=True,
        text=True,
        check=False,
        cwd=str(out_dir),
        env=tool_subprocess_env(python.parent),
    )
    if result.returncode != 0:
        raise KcbBuildError(f"antiSMASH's generate_knownclusterblast.py failed (exit {result.returncode}): {(result.stderr or result.stdout or '').strip()[-800:]}")
    for name in ("clusters.txt", "legacy_proteins.fasta"):
        if not (out_dir / name).is_file():
            raise KcbBuildError(f"antiSMASH's generate_knownclusterblast.py wrote no {name}")


def _makedb(diamond: Path, fasta: Path, database: Path, threads: int) -> None:
    result = run_process(
        [str(diamond), "makedb", "--in", str(fasta), "--db", str(database), "--threads", str(threads), "--quiet"],
        limit=TimeLimit.fixed("diamond makedb", 3600, f"fixed (funsuite setup --tools {TOOL})"),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise KcbBuildError(f"diamond makedb failed (exit {result.returncode}): {(result.stderr or '').strip()[-500:]}")


# --------------------------------------------------------------------------------------------------------------------
# What the builder wrote, entry by entry (the content manifest)


def _legacy_records(path: Path) -> dict[str, list[tuple[str, str]]]:
    """The records of ``legacy_proteins.fasta`` by cluster id (the first field of the header), in file order."""
    records: dict[str, list[tuple[str, str]]] = {}
    header: str | None = None
    parts: list[str] = []

    def flush() -> None:
        if header is not None:
            records.setdefault(header.split("|", 1)[0], []).append((header, "".join(parts)))

    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            line = line.rstrip("\n")
            if line.startswith(">"):
                flush()
                header, parts = line[1:], []
            else:
                parts.append(line.strip())
    flush()
    return records


def check_unique_locus_tags(legacy_fasta: Path) -> None:
    """antiSMASH 8.0.4 stops (``assert unique_id not in proteins``, ``clusterblast/core.py``) on a ``proteins.fasta`` that holds one
    locus tag twice in a cluster; the data it released have none. Refuse such a build before it is installed."""
    seen: set[tuple[str, str]] = set()
    repeated: list[str] = []
    with Path(legacy_fasta).open(encoding="utf-8") as handle:
        for line in handle:
            if line.startswith(">"):
                fields = line[1:].rstrip("\n").split("|", 5)
                key = (fields[0], fields[4])
                if key in seen:
                    repeated.append(f"{fields[0]}_{fields[4]}")
                seen.add(key)
    if repeated:
        raise KcbBuildError(
            f"the builder wrote {len(repeated)} protein(s) whose locus tag repeats in its cluster ({', '.join(repeated[:5])}), which antiSMASH's own "
            "loader refuses (one locus tag per protein of a cluster)"
        )


def entry_rows(plan_entries_: Sequence[KcbEntry], records: Mapping[str, tuple[str, ...]], out_dir: Path) -> list[dict[str, str]]:
    """One content-manifest row per entry, from what the builder wrote in ``out_dir``."""
    clusters: dict[str, str] = {}
    for line in (out_dir / "clusters.txt").read_text(encoding="utf-8").splitlines():
        if "\t" in line:
            clusters[line.split("\t", 1)[0]] = line
    fasta = _legacy_records(out_dir / "legacy_proteins.fasta")
    unexpected = sorted((set(clusters) | set(fasta)) - {entry.cluster_id for entry in plan_entries_})
    if unexpected:
        raise KcbBuildError(f"the builder wrote clusters that are no active entry of the archive: {', '.join(unexpected[:10])}")
    rows: list[dict[str, str]] = []
    for entry in plan_entries_:
        line = clusters.get(entry.cluster_id)
        if line is None:
            raise KcbBuildError(f"the builder wrote no cluster for {entry.cluster_id}")
        proteins = fasta.get(entry.cluster_id, [])
        digest = hashlib.sha256()
        digest.update(line.encode("utf-8"))
        for header, sequence in proteins:
            digest.update(f"\n{header}\n{sequence}".encode())
        rows.append(
            {
                "entry": entry.accession,
                "entry_version": entry.version,
                "route": entry.route,
                "loci": ";".join(f"{accession}:{start}-{end}" for accession, start, end in entry.loci),
                "record": ";".join(records.get(entry.accession, ())) or "-",
                "proteins": str(len(proteins)),
                "sha256": digest.hexdigest(),
            }
        )
    return rows


def content_manifest_text(rows: Sequence[Mapping[str, str]]) -> str:
    header = dict(zip(CONTENT_COLUMNS, CONTENT_COLUMNS, strict=True))
    return "".join("\t".join(row[column] for column in CONTENT_COLUMNS) + "\n" for row in [header, *sorted(rows, key=lambda r: r["entry"])])


def read_content_manifest(path: Path) -> list[dict[str, str]]:
    import csv

    with Path(path).open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != CONTENT_COLUMNS:
            raise ValueError(f"{Path(path).name} does not have the columns {', '.join(CONTENT_COLUMNS)}")
        return list(reader)


def content_differences(rows: Sequence[Mapping[str, str]], committed: Sequence[Mapping[str, str]]) -> list[str]:
    """How the entries a build made differ from the committed content manifest (empty: they are what it pins)."""
    built = {row["entry"]: row for row in rows}
    pinned = {row["entry"]: row for row in committed}
    problems = [f"{entry}: built, not in the content manifest" for entry in sorted(set(built) - set(pinned))]
    problems += [f"{entry}: in the content manifest, not built" for entry in sorted(set(pinned) - set(built))]
    for entry in sorted(set(built) & set(pinned)):
        changed = [column for column in CONTENT_COLUMNS if built[entry][column] != pinned[entry].get(column)]
        if changed:
            problems.append(f"{entry}: {', '.join(changed)} differ{'s' if len(changed) == 1 else ''}")
    return problems


# --------------------------------------------------------------------------------------------------------------------
# The build and the installation


@dataclass(frozen=True)
class BuildInputs:
    """What the build needs besides its pinned files: the fetcher of NCBI nuccore records (``None``: the E-utilities client of
    :mod:`ncbi_nuccore`, made when an entry needs it), the content manifest it must equal (``None``: the package's; the maintainer
    script passes ``False`` through ``check_content`` instead) and the interpreter and DIAMOND to run (``None``: the helper
    environments'). A test gives its own."""

    fetch: Callable[[str, int | None, int | None], str] | None = None
    content: Path | None = None
    check_content: bool = True
    python: Path | None = None
    diamond: Path | None = None
    threads: int = 4


def _say(message: str, reporter: PipelineReporter | None) -> None:
    if reporter is not None:
        reporter.initialization(message)
    else:
        print(message)


def build_database(downloads: Mapping[str, Path], work: Path, inputs: BuildInputs, reporter: PipelineReporter | None = None) -> tuple[Path, dict[str, Any], list[dict[str, str]]]:
    """Build the KnownClusterBlast data of MIBiG 5.0rc1 from the pinned files in ``downloads`` (by file name) under ``work``.
    Returns the directory holding the installable files, the manifest to write beside them and the content rows the build made.
    A difference from the committed content manifest raises :class:`KcbContentMismatch` and nothing is returned."""
    python = inputs.python or builder_python()
    diamond = inputs.diamond or antismash_diamond()
    gbk4 = downloads[MIBIG_GBK_4.name]
    content = Path(inputs.content) if inputs.content is not None else content_path()
    committed = read_content_manifest(content) if content.is_file() else []
    plan = plan_entries(downloads[MIBIG_JSON_5.name], downloads[MIBIG_JSON_4.name], gbk4_member_names(gbk4))
    pinned_records = {row["entry"]: row["record"].split(";") for row in committed if row["record"] not in ("", "-")}
    fetch = inputs.fetch
    if fetch is None and any(entry.route == ROUTE_NCBI for entry in plan.entries):
        client = ncbi_nuccore.client_from_environment()
        _say(f"{TOOL}: fetching the NCBI nuccore records of the {sum(e.route == ROUTE_NCBI for e in plan.entries)} MIBiG entries MIBiG 4.0 has no GenBank file for (at most 3 requests a second)", reporter)

        def fetch(accession: str, start: int | None, stop: int | None) -> str:
            return client.fetch(accession, start, stop)

    data_dir, out_dir = work / "data", work / "build"
    records, left_out, requests = write_data_directory(plan, gbk4, data_dir, fetch, pinned_records)
    _say(f"{TOOL}: running antiSMASH's generate_knownclusterblast.py on {len(plan.entries)} entries", reporter)
    run_builder(python, downloads[BUILDER.name], data_dir, out_dir)
    check_unique_locus_tags(out_dir / "legacy_proteins.fasta")
    rows = entry_rows(plan.entries, records, out_dir)
    if inputs.check_content:
        differences = content_differences(rows, committed)
        if differences:
            shown = "; ".join(differences[:10]) + (f"; and {len(differences) - 10} more" if len(differences) > 10 else "")
            raise KcbContentMismatch(
                f"the KnownClusterBlast data built here for MIBiG {RELEASE_LABEL} is not the one {CONTENT_FILE} pins ({len(differences)} difference(s): "
                f"{shown}). A source moved (an NCBI record was re-annotated); nothing was installed. A maintainer reviews the change "
                "with 'build_kcb_manifest.py --check' and re-pins it."
            )
    final = work / "final"
    final.mkdir()
    shutil.copyfile(out_dir / "clusters.txt", final / "clusters.txt")
    shutil.copyfile(out_dir / "legacy_proteins.fasta", final / "proteins.fasta")
    _say(f"{TOOL}: building proteins.dmnd with the DIAMOND of antiSMASH's environment", reporter)
    _makedb(diamond, final / "proteins.fasta", final / "proteins.dmnd", inputs.threads)
    n_clusters = sum(1 for line in (final / "clusters.txt").read_text(encoding="utf-8").splitlines() if "\t" in line)
    n_proteins = sum(int(row["proteins"]) for row in rows)
    manifest = {
        "tool": TOOL,
        "builder_version": BUILDER_VERSION,
        "release": RELEASE,
        "release_label": RELEASE_LABEL,
        "pre_release": True,
        "database_version": DATABASE_VERSION,
        "method": upstream_method("antismash-generate-databases", GENERATE_DATABASES_COMMIT[:7]),
        "generate_databases": {"repository": GENERATE_DATABASES_REPO, "commit": GENERATE_DATABASES_COMMIT, "file": BUILDER.name, "size": BUILDER.size, "sha256": BUILDER.sha256},
        "python_mibig": {"repository": PYTHON_MIBIG_REPO, "commit": PYTHON_MIBIG_COMMIT, "archive_sha256": PYTHON_MIBIG_ARCHIVE_SHA256},
        "sources": [{"name": p.name, "url": p.url, "size": p.size, "sha256": p.sha256} for p in SOURCE_FILES],
        "diamond_version": _diamond_version(diamond),
        "entries": len(plan.entries),
        "entries_by_route": {route: sum(1 for e in plan.entries if e.route == route) for route in (ROUTE_GBK_4, ROUTE_NCBI)},
        "entries_by_status_in_archive": dict(sorted(plan.status_counts.items())),
        "clusters": n_clusters,
        "proteins": n_proteins,
        "ncbi_requests": requests,
        "ncbi_route_left_out": dict(sorted(left_out.items())),
        "entries_without_4_0_genbank": plan.without_gbk_4,
        "entries_left_out": dict(sorted(plan.left_out.items())),
        "content_manifest": {"file": f"src/funsuite_bgc_np/resources/kcb/{CONTENT_FILE}", "sha256": content_sha256(content), "entries": len(rows)},
        "files": {name: {"size": (final / name).stat().st_size, "sha256": _sha256_file(final / name)} for name in INSTALLED_FILES},
        "builder_files": {name: {"size": (out_dir / name).stat().st_size, "sha256": _sha256_file(out_dir / name)} for name in ("proteins.fasta", "clusters.json") if (out_dir / name).is_file()},
    }
    (final / MANIFEST_FILE).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return final, manifest, rows


def database_dir(root: Path | None = None) -> Path:
    """Where the 5.0rc1 build lives: ``<antiSMASH databases>/knownclusterblast/5.0`` (``FUNSUITE_ANTISMASH_DIR`` moves the root)."""
    return (root if root is not None else antismash_database_dir()) / "knownclusterblast" / DATABASE_VERSION


def bootstrap_kcb_mibig5(
    reporter: PipelineReporter | None = None,
    fetch_file: Callable[[str, Path], tuple[int, str]] = download,
    inputs: BuildInputs | None = None,
) -> Path:
    """``funsuite setup --tools kcb_mibig5``: download the pinned sources, build the data with antiSMASH's builder and install it
    as ``<antiSMASH databases>/knownclusterblast/5.0``. An installation that is complete for these pins is kept. The build is made in
    a scratch directory of the database root and moved into place at the end, so antiSMASH never sees a half-built ``5.0``."""
    root = antismash_database_dir()
    destination = database_dir(root)
    health = check_kcb_mibig5_health()
    if health["ready"]:
        _say(f"{TOOL}: present in {destination} ({health.get('clusters')} reference clusters, MIBiG {RELEASE_LABEL})", reporter)
        return destination
    if destination.exists() and not (destination / MANIFEST_FILE).is_file() and any(destination.iterdir()):
        raise KcbBuildError(
            f"{destination} exists and is not a FunSuite build (no {MANIFEST_FILE}): it is not replaced. Remove it or point FUNSUITE_ANTISMASH_DIR elsewhere."
        )
    inputs = inputs or BuildInputs()
    if inputs.python is None:
        builder_python()
    if inputs.diamond is None:
        antismash_diamond()
    parent = destination.parent
    parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".funsuite-kcb-build-", dir=root))
    try:
        downloads_dir = work / "downloads"
        downloads_dir.mkdir()
        _say(f"{TOOL}: building the KnownClusterBlast data of MIBiG {RELEASE_LABEL} with antiSMASH's generate-databases {GENERATE_DATABASES_COMMIT[:7]} (about {sum(p.size for p in SOURCE_FILES) // 1_000_000} MB to download)", reporter)
        downloads = {pinned.name: fetch_pinned(pinned, downloads_dir, fetch_file) for pinned in SOURCE_FILES}
        final, manifest, _rows = build_database(downloads, work, inputs, reporter)
        if destination.exists():
            shutil.rmtree(destination)
        os.replace(final, destination)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    _say(f"{TOOL}: {manifest['clusters']} reference clusters and {manifest['proteins']} proteins installed in {destination} (MIBiG {RELEASE_LABEL}; DIAMOND {manifest['diamond_version']})", reporter)
    return destination


# --------------------------------------------------------------------------------------------------------------------
# The pre-flight and the version label


def _read_manifest(directory: Path) -> dict[str, Any] | None:
    try:
        data = json.loads((Path(directory) / MANIFEST_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def release_label(version_directory: Path | str) -> str | None:
    """The release a FunSuite-built KnownClusterBlast directory says it is (``5.0rc1 (pre-release)``), read from its manifest;
    ``None`` for a directory with none (antiSMASH's own ``4.0``)."""
    manifest = _read_manifest(Path(version_directory))
    label = manifest.get("release_label") if manifest else None
    return str(label) if isinstance(label, str) and label.strip() else None


def data_version_label(data_version: str | None, database_root: Path | None = None) -> str | None:
    """What to record for antiSMASH's ``data_version`` (the name of the KnownClusterBlast directory it read, ``5.0``): the release
    that directory's manifest states (``5.0rc1 (pre-release)``) where the installed database has one, else ``data_version``
    unchanged (antiSMASH's own ``4.0``). Never guessed from the number."""
    if not data_version:
        return data_version
    root = database_root if database_root is not None else antismash_database_dir()
    return release_label(Path(root) / "knownclusterblast" / str(data_version)) or data_version


def installed_problems(directory: Path) -> list[str]:
    """What makes the data in ``directory`` not the build these pins make (empty: it is). Reads the manifest and checksums the
    three files (about 55 MB); nothing else."""
    manifest = _read_manifest(directory)
    if manifest is None:
        return [f"{directory / MANIFEST_FILE} is missing or unreadable"]
    problems: list[str] = []
    if manifest.get("builder_version") != BUILDER_VERSION:
        problems.append(f"{directory} was built by builder version {manifest.get('builder_version')}, this package's is {BUILDER_VERSION}")
    if manifest.get("release_label") != RELEASE_LABEL or manifest.get("database_version") != DATABASE_VERSION:
        problems.append(f"{directory} is not MIBiG {RELEASE_LABEL} as the package pins it")
    if (manifest.get("generate_databases") or {}).get("commit") != GENERATE_DATABASES_COMMIT or (manifest.get("generate_databases") or {}).get("sha256") != BUILDER.sha256:
        problems.append(f"{directory} was built by another generate_knownclusterblast.py than the pinned commit {GENERATE_DATABASES_COMMIT[:7]}")
    if (manifest.get("python_mibig") or {}).get("commit") != PYTHON_MIBIG_COMMIT:
        problems.append(f"{directory} was built with another python-mibig than the pinned commit {PYTHON_MIBIG_COMMIT[:7]}")
    if manifest.get("sources") != [{"name": p.name, "url": p.url, "size": p.size, "sha256": p.sha256} for p in SOURCE_FILES]:
        problems.append(f"{directory} was built from other source files than the package's pins")
    if (manifest.get("content_manifest") or {}).get("sha256") != content_sha256():
        problems.append(f"{directory} was built against another content manifest than the package's {CONTENT_FILE}")
    files = manifest.get("files") or {}
    for name in INSTALLED_FILES:
        path = directory / name
        recorded = files.get(name) or {}
        if not path.is_file():
            problems.append(f"{path} is missing")
        elif path.stat().st_size != recorded.get("size") or _sha256_file(path) != recorded.get("sha256"):
            problems.append(f"{path} is not the file its manifest records")
    return problems


def newest_database_problem(root: Path | None = None) -> str | None:
    """Why the KnownClusterBlast data in the antiSMASH database root is not MIBiG 5.0rc1's (``None``: it is): the newest numeric
    directory antiSMASH would read must be the verified ``5.0`` build. Run before a search; nothing is built or downloaded."""
    from .mibig_blast import latest_database_version

    base = root if root is not None else antismash_database_dir()
    kcb_root = Path(base) / "knownclusterblast"
    newest = latest_database_version(kcb_root)
    wanted = database_dir(Path(base))
    if newest != DATABASE_VERSION:
        return (
            f"KnownClusterBlast in {kcb_root} would read version {newest or 'none'}, not MIBiG {RELEASE_LABEL}'s ({DATABASE_VERSION}). "
            f"{SETUP_HINT}{asset_root_hint('antismash')}"
        )
    problems = installed_problems(wanted)
    if problems:
        return "; ".join(problems) + f". {SETUP_HINT}{asset_root_hint('antismash')}"
    return None


def resolved_database_problem(clusters_file: Path | str) -> str | None:
    """Why the KnownClusterBlast directory a search resolved (the one holding ``clusters_file``) is not the verified MIBiG 5.0rc1 build
    (``None``: it is). The MIBiG search applies it when no directory was named; an explicit ``--mibig-dir`` is the user's own data."""
    directory = Path(clusters_file).parent
    if directory.name != DATABASE_VERSION:
        return (
            f"KnownClusterBlast data in {directory} is MIBiG {release_label(directory) or directory.name}, not {RELEASE_LABEL}. "
            f"{SETUP_HINT}{asset_root_hint('antismash')}"
        )
    problems = installed_problems(directory)
    return "; ".join(problems) + f". {SETUP_HINT}{asset_root_hint('antismash')}" if problems else None


def check_kcb_mibig5_health() -> dict[str, Any]:
    """Health record of the ``kcb_mibig5`` tool id (the ``check_tool_health`` shape): the installed 5.0rc1 build is the newest
    KnownClusterBlast data of the antiSMASH database root, is the build the package's pins make and its files are intact."""
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    root = antismash_database_dir()
    directory = database_dir(root)
    status["assets"]["manifest"] = (directory / MANIFEST_FILE).is_file()
    problem = newest_database_problem(root)
    if problem:
        status["ready"] = False
        status["errors"].append(problem)
        return status
    manifest = _read_manifest(directory) or {}
    status["clusters"] = manifest.get("clusters")
    status["proteins"] = manifest.get("proteins")
    status["release"] = manifest.get("release_label")
    return status


__all__ = [
    "BUILDER",
    "DATABASE_VERSION",
    "RELEASE_LABEL",
    "TOOL",
    "bootstrap_kcb_mibig5",
    "check_kcb_mibig5_health",
    "data_version_label",
    "release_label",
]
