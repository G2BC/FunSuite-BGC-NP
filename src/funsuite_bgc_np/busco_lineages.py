"""The BUSCO odb12.2 lineage datasets ``funsuite setup --tools busco_lineages`` installs (T691, the asset half of the duplicated-core-gene
criterion of the resistance submodule; the annotator that reads them is T692; the eight datasets and the lean install are T701, decision 80).

**What it is.** BUSCO lineage datasets are sets of conserved, near-universal single-copy orthologs of OrthoDB (Tegenfeldt et al., *Nucleic
Acids Res.* 53(D1):D516, 2025, doi:10.1093/nar/gkae987), one HMMER3 profile per marker with the marker's own bit-score and length cutoffs.
The resistance criterion asks of a gene of a BGC whether the genome holds a second, diverged copy of a conserved single-copy gene; the
sharper the lineage, the more single-copy markers it has (``fungi_odb12.2`` 1,019; ``ascomycota_odb12.2`` 2,557; the class-level sets 3,424 to
4,064; FunARTS ships the phylum-level ``ascomycota_odb10``, 1,706). **Eight datasets are installed** (the user's decision 80 of 2026-11-05):
the kingdom ``fungi_odb12.2`` (the fallback), the phyla ``ascomycota_odb12.2`` and ``basidiomycota_odb12.2``, the four Pezizomycotina classes
FunSuite's declared scope is made of (**Eurotiomycetes, Sordariomycetes, Dothideomycetes, Leotiomycetes**) and the order
``agaricales_odb12.2``; 6.06 GB of archives. Each is pinned by what the BUSCO data server publishes in ``file_versions.tsv`` (a dated version
and the MD5 of the archive), and in addition by the archive's size and a sha256 computed here, and by the files kept on disk (count, bytes, a
digest of the listing and a digest of every file's sha256), all in ``resources/busco/lineages.yaml``.

**A lean install** (decision 80: "only what the test reads is kept on disk"). The server serves no part of an archive, so each archive is
still downloaded whole and checked whole (size, the server's MD5 and the sha256 above, before a member is read); but only the members
:func:`is_kept` names are extracted, **unchanged**: ``hmms/*.hmm`` (the profiles), ``scores_cutoff``, ``lengths_cutoff``, ``dataset.cfg``
(the dataset's identity, checked by the pre-flight) and ``links_to_ODB<version>.txt`` (OrthoDB's description of each marker's group). What is
left out is ``prfl/`` (the BUSCO software's own profile format), ``refseq_db.faa.gz``, ``ancestral``, ``ancestral_variants`` and ``info/``: the
BUSCO software reads them to run itself, and nothing here does. The pins also record the archive's full count and bytes (``archive_files``,
``archive_bytes``), asserted at the unpacking, so a silent upstream change of what is left out fails loudly too. A dataset an earlier
installation (T691's, whole) holds is kept as it is: the pins describe the kept members, and a whole tree has the same ones.

**A BUSCO marker is a proxy for essentiality, not essentiality.** A conserved single-copy gene is one that evolution has kept in one copy;
that is evidence that it is dosage-sensitive or essential, and nothing more. Experimentally determined fungal essential-gene sets exist
(the *A. fumigatus* conditional-promoter study, Hu et al. 2007, doi:10.1371/journal.ppat.0030024; the *C. albicans* GRACE collection,
Roemer et al. 2003, doi:10.1046/j.1365-2958.2003.03697.x; the *S. cerevisiae* deletion collection, Giaever et al. 2002,
doi:10.1038/nature00935; aggregated by DEG, Luo et al. 2021, doi:10.1093/nar/gkaa917; exposed by FungiDB, Basenko et al. 2018,
doi:10.3390/jof4010039, and VEuPathDB, Amos et al. 2022, doi:10.1093/nar/gkab929), but none is distributed as a pinned, redistributable,
licence-verified flat file, so none is a bulk asset here: experimental essentiality is a manual annotation of the curated panel (T693).
The words of any row that rests on these datasets say "conserved single-copy marker", never "essential".

**HMMER: pyhmmer, not a new environment** (the choice the board import of T691 left open). The datasets' profiles are HMMER3 files written by
HMMER 3.4 (``HMMER3/f [3.4 | Aug 2023]``). The search that reads them (T692) runs in process with **pyhmmer** (Larralde & Zeller,
*Bioinformatics* 39(5):btad214, 2023, doi:10.1093/bioinformatics/btad214), the Cython bindings of HMMER's own C code (HMMER 3.4 since
pyhmmer 0.10; ``environment.yml`` asks ``pyhmmer>=0.12``), not a reimplementation: it is already in the root environment, where
the ``bgc_annotate`` rule runs and where ``catalytic_integrity`` (``hmmalign``), ``icsbgc`` and Gene Prediction's Pfam scan run it the same way. A
``hmmsearch`` binary in a new helper environment would add an environment to build and verify on every host, a ``FUNSUITE_*_ENV`` variable, a
subprocess and its output parsing, for the same numbers. Either way the per-marker score cutoffs are BUSCO's own files (``scores_cutoff``,
``lengths_cutoff``), not cutoffs embedded in the HMMs, so the caller applies them; :func:`read_scores_cutoff` and
:func:`read_lengths_cutoff` read them. The pre-flight verifies pyhmmer (:func:`pyhmmer_problem`). ``workflow/envs/self_resistance.yaml`` is
not needed and not made.

**Licence** (read 2026-11-04): the BUSCO data server's own ``LICENSE`` file (``busco-data.ezlab.org/v6/data/LICENSE``) says "This work is
licensed under the Creative Commons Attribution-NoDerivatives 4.0 International License", the BUSCO site (busco.ezlab.org) says "The BUSCO
datasets are licensed under the Creative Commons Attribution-NoDerivatives 4.0 International License", and the AWS Open Data registry
(registry.opendata.aws/busco-data, bucket ``arn:aws:s3:::busco-data``) adds "Any use of these datasets for analyses in a publication or
product must include the citation of the corresponding paper". **CC BY-ND 4.0 forbids distributing a modified copy**, so the datasets are
never edited, recombined, repackaged or shipped by FunSuite (the package carries only the pins), and the installer writes each member it keeps
exactly as the pinned archive holds it; keeping a subset of the members on the user's own disk is not a modification of any of them and not a
distribution. The data are downloaded for the user at setup. The citation is in ``NOTICE`` and in the manifest.

**Where, and what a run does.** The asset root is ``FUNSUITE_BUSCO_LINEAGES_DIR`` (default ``third_party/busco_lineages``); a dataset is
``<root>/lineages/<name>/`` with the kept members at the paths the archive gives them (BUSCO's own offline layout, less what is left out), and
``manifest.json`` is written last. A run only verifies (:func:`check_busco_lineages_health`: the manifest, each dataset's kept files by count,
names and sizes, its ``dataset.cfg``) and reads; ``funsuite setup`` and ``--check-only`` also compare every kept file's sha256
(:func:`deep_problems`). Nothing is downloaded at run time. **The pins describe the kept members only**, so a tree that also holds the members
left out (a whole dataset of T691's installation) passes the same checks and is kept by ``funsuite setup`` as it is.

**What the builder asserts, so that a silent upstream change fails loudly:** the archive's size, MD5 (the server's) and sha256, before a member
is read; every member a regular file or directory under ``<name>/`` (a link or a path outside it refuses the whole archive); the archive holds
the pinned number of files and bytes; ``dataset.cfg`` names the dataset, the OrthoDB version, the creation date and the NCBI taxid that are
pinned and ``number_of_BUSCOs`` equals the pinned marker count; ``hmms/``, ``scores_cutoff``, ``lengths_cutoff`` and
``links_to_ODB<version>.txt`` each list exactly that many markers; every marker id ends ``at<taxid>``; every profile opens as a HMMER3 profile
whose ``NAME`` is the marker's number; and the kept files match the pinned digests.

**Choosing the dataset** (:func:`select_lineage`): the sample's NCBI lineage (the pinned taxdump, :mod:`funsuite_bgc_np.taxonomy`) is walked
from the taxon upwards and the first ancestor that has an installed dataset decides, so the most specific installed set wins (a Pezizomycotina
class set, else ``agaricales_odb12.2``, ``basidiomycota_odb12.2`` or ``ascomycota_odb12.2``) and a set added later at the order or genus level
(a new row of the pins) is used without a code change. **A sample in Fungi with none of those on its lineage** (Mucoromycota, Chytridiomycota
...), **a sample outside Fungi and a sample whose taxid does not resolve all use ``fungi_odb12.2``, the kingdom set, and say so** (:class:`LineageChoice`
``status`` and ``reason``; none is an error; ``in_fungi`` tells the second from the first). The statuses never name a phylum: ``lineage_match``
is a dataset of the sample's own lineage (any rank below the kingdom, ``rank`` says which), the three fallbacks are ``fallback_kingdom_set``,
``fallback_outside_fungi`` and ``fallback_lineage_not_resolved``.

**Refreshing the pins** (a new BUSCO data release; never on its own: every row that rests on a dataset names its version):

1. ``curl -fLO https://busco-data.ezlab.org/v6/data/file_versions.tsv`` and read the dated version and MD5 of each lineage (the server
   publishes a dated version for every dataset; ``odb12`` and ``odb12.2`` of the same lineage differ).
2. ``curl -fLO https://busco-data.ezlab.org/v6/data/lineages/<name>.<version>.tar.gz``; ``md5`` must equal the manifest's, ``shasum -a 256``
   and ``stat -f %z`` (``stat -c %s`` on Linux) give the sha256 and the size.
3. ``tree_report([Path(archive), ...], Path(scratch))`` (a function of this module, run with the package's interpreter) unpacks each archive
   into a scratch directory (the kept members only) and returns its size, md5, sha256, marker count, the archive's ``archive_files`` /
   ``archive_bytes`` and the ``files`` / ``bytes`` / ``listing_sha256`` / ``content_sha256`` of the kept files; the md5 must equal
   ``file_versions.tsv``'s. Put them in ``lineages.yaml``.
4. ``funsuite setup --tools busco_lineages`` installs them (a pre-flight against an installation of other pins names that command).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tarfile
import urllib.error
import urllib.request
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any, NamedTuple

import yaml

from .reporting import PipelineReporter
from .tool_assets import asset_root_hint, tool_asset_root

#: The ``funsuite setup`` tool, the pre-flight's name and the asset root's key (``FUNSUITE_BUSCO_LINEAGES_DIR``).
TOOL = "busco_lineages"
SETUP_HINT = f"Run 'funsuite setup --tools {TOOL}' (nothing is downloaded at run time)."
#: The version of the build rules and of the manifest layout: in the manifest, so a change reinstalls ("2": only the members this package reads are kept, T701).
BUILDER_VERSION = "2"
MANIFEST_FILE = "manifest.json"
#: ``<root>/lineages/<name>/`` holds a dataset (BUSCO's own offline layout); ``<root>/.downloads/`` holds a partial archive between runs.
LINEAGES_DIR = "lineages"
DOWNLOADS_DIR = ".downloads"
PINS_FILE = "lineages.yaml"
USER_AGENT = "FunSuite-BGC-NP"
#: NCBI taxid of Fungi, the kingdom whose dataset (``fungi_odb12.2``) is the fallback (decision 80, T701).
FUNGI_TAXID = 4751

#: The dataset files the BUSCO software itself reads (``dataset.cfg`` ... ``hmms/``) and the ones this package reads.
CONFIG_FILE = "dataset.cfg"
SCORES_FILE = "scores_cutoff"
LENGTHS_FILE = "lengths_cutoff"
HMMS_DIR = "hmms"
HMM_SUFFIX = ".hmm"
#: ``links_to_ODB<OrthoDB version>.txt`` names every marker (``<id>\t<description>\t<url>``).
LINKS_PREFIX = "links_to_ODB"
LINKS_SUFFIX = ".txt"
#: What a dataset holds that this package never reads and a lean install leaves out (the BUSCO software itself reads them to run): the top-level
#: names and directories of the archive that :func:`is_kept` does not keep. Listed for the account in the docs and the manifest, not used to decide.
LEFT_OUT = ("prfl/", "refseq_db.faa.gz", "ancestral", "ancestral_variants", "info/")


def is_kept(relative: str) -> bool:
    """Whether the member ``relative`` (a path inside a dataset, ``/``-separated) is one this package reads and a lean install keeps: ``dataset.cfg``,
    ``scores_cutoff``, ``lengths_cutoff``, ``links_to_ODB<version>.txt`` and ``hmms/<marker>.hmm`` (T701, decision 80). Every reader of this module and of
    ``bgc_annotate/self_resistance.py`` opens one of these; a test keeps the list equal to what they open."""
    parts = relative.split("/")
    if len(parts) == 1:
        name = parts[0]
        return name in (CONFIG_FILE, SCORES_FILE, LENGTHS_FILE) or (name.startswith(LINKS_PREFIX) and name.endswith(LINKS_SUFFIX))
    return len(parts) == 2 and parts[0] == HMMS_DIR and parts[1].endswith(HMM_SUFFIX)

#: pyhmmer's lowest version: HMMER 3.4's C code (the profiles are written by 3.4); ``environment.yml`` asks the same.
PYHMMER_MIN_VERSION = (0, 12, 0)
HMMER_VERSION = "3.4"

#: What the server says and the citation the AWS registry asks for (read 2026-11-04).
LICENCE = (
    "CC BY-ND 4.0 (Creative Commons Attribution-NoDerivatives 4.0 International): 'This work is licensed under the Creative Commons "
    "Attribution-NoDerivatives 4.0 International License' (busco-data.ezlab.org/v6/data/LICENSE); 'The BUSCO datasets are licensed under the "
    "Creative Commons Attribution-NoDerivatives 4.0 International License' (busco.ezlab.org); 'Any use of these datasets for analyses in a "
    "publication or product must include the citation of the corresponding paper' (registry.opendata.aws/busco-data). Read 2026-11-04. "
    "Installed unchanged (every member kept is written byte for byte as the archive holds it; the members this package does not read are not kept), never modified, "
    "recombined, repackaged or shipped."
)
CITATION = (
    "Tegenfeldt F, Kuznetsov D, Manni M, Berkeley M, Zdobnov EM, Kriventseva EV. OrthoDB and BUSCO update: annotation of orthologs with wider "
    "sampling of genomes. Nucleic Acids Res 53(D1):D516-D522 (2025), doi:10.1093/nar/gkae987."
)
ESSENTIALITY_NOTE = (
    "A BUSCO marker is a conserved single-copy gene, a proxy for essentiality and not essentiality: experimentally determined fungal "
    "essential-gene sets are not distributed as pinned, redistributable, licence-verified files, so experimental essentiality is a manual "
    "annotation of the curated panel (T693), not a bulk asset."
)

_HEX32 = re.compile(r"^[0-9a-f]{32}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MARKER = re.compile(r"^(\d+)at(\d+)$")


class BuscoLineagesError(RuntimeError):
    """The datasets cannot be installed or used; the message names what differs and, for an installation, the command that fixes it."""


class PinMismatch(BuscoLineagesError):
    """A download that is not the pinned archive (the server moved on under the pin, or the transfer was corrupted)."""


# --------------------------------------------------------------------------------------------------------------------
# The pins


@dataclass(frozen=True)
class LineagePin:
    """One dataset as ``lineages.yaml`` pins it."""

    name: str  # ``eurotiomycetes_odb12.2``
    taxon: str  # the NCBI scientific name of the lineage's taxon
    taxid: int  # its NCBI taxid; the markers' ``at<taxid>`` suffix and ``dataset.cfg`` ``ncbi_taxid``
    rank: str  # ``kingdom``, ``phylum``, ``class`` or ``order``
    version: str  # the dated version of ``file_versions.tsv`` (the archive is ``<name>.<version>.tar.gz``)
    md5: str  # the md5 ``file_versions.tsv`` gives the archive
    size: int  # the archive's bytes
    sha256: str  # computed here
    markers: int  # ``number_of_BUSCOs``
    archive_files: int  # regular files the whole archive holds (T701: what a lean install left out is this less ``files``)
    archive_bytes: int  # their total size
    files: int  # the KEPT files (:func:`is_kept`), as they are on disk
    bytes: int  # their total size
    listing_sha256: str  # sha256 of the sorted ``<path>\t<size>`` lines of the kept files
    content_sha256: str  # sha256 of the sorted ``<path>\t<size>\t<file sha256>`` lines of the kept files

    @property
    def archive(self) -> str:
        return f"{self.name}.{self.version}.tar.gz"

    def url(self, server: str) -> str:
        return f"{server}/lineages/{self.archive}"

    def record(self) -> dict[str, Any]:
        """The pin as the manifest records it."""
        return {
            "name": self.name,
            "taxon": self.taxon,
            "taxid": self.taxid,
            "rank": self.rank,
            "version": self.version,
            "md5": self.md5,
            "size": self.size,
            "sha256": self.sha256,
            "markers": self.markers,
            "archive_files": self.archive_files,
            "archive_bytes": self.archive_bytes,
            "files": self.files,
            "bytes": self.bytes,
            "listing_sha256": self.listing_sha256,
            "content_sha256": self.content_sha256,
        }


@dataclass(frozen=True)
class Pins:
    """``lineages.yaml``: the datasets, the fallback and where they were read."""

    release: str
    orthodb: str
    server: str
    file_versions_url: str
    file_versions_md5: str
    file_versions_read: str
    fallback: str
    lineages: tuple[LineagePin, ...]

    def by_name(self, name: str) -> LineagePin:
        for pin in self.lineages:
            if pin.name == name:
                return pin
        raise BuscoLineagesError(f"{name} is not one of the pinned BUSCO datasets ({', '.join(pin.name for pin in self.lineages)})")

    @property
    def fallback_pin(self) -> LineagePin:
        return self.by_name(self.fallback)

    def by_taxid(self) -> dict[int, LineagePin]:
        return {pin.taxid: pin for pin in self.lineages}

    def record(self) -> dict[str, Any]:
        return {
            "release": self.release,
            "orthodb": self.orthodb,
            "server": self.server,
            "file_versions": {"url": self.file_versions_url, "md5": self.file_versions_md5, "read": self.file_versions_read},
            "fallback": self.fallback,
            "lineages": [pin.record() for pin in self.lineages],
        }


def _require(row: Mapping[str, Any], key: str, kind: type, where: str) -> Any:
    value = row.get(key)
    if not isinstance(value, kind) or isinstance(value, bool):
        raise BuscoLineagesError(f"{PINS_FILE}: {where} needs {key} as {kind.__name__}, found {value!r}")
    return value


def parse_pins(text: str) -> Pins:
    """The pins of ``lineages.yaml`` text, every field checked (a malformed pin file is a package error, never a silent default)."""
    data = yaml.safe_load(text)
    if not isinstance(data, dict) or data.get("format") != 1:
        raise BuscoLineagesError(f"{PINS_FILE}: not a format 1 pin file")
    versions = data.get("file_versions") or {}
    if not _HEX32.match(str(versions.get("md5", ""))) or not _DATE.match(str(versions.get("read", ""))):
        raise BuscoLineagesError(f"{PINS_FILE}: file_versions needs the url, the md5 and the date read")
    lineages: list[LineagePin] = []
    for index, row in enumerate(data.get("lineages") or []):
        where = f"lineages[{index}]"
        pin = LineagePin(
            name=_require(row, "name", str, where),
            taxon=_require(row, "taxon", str, where),
            taxid=_require(row, "taxid", int, where),
            rank=_require(row, "rank", str, where),
            version=_require(row, "version", str, where),
            md5=_require(row, "md5", str, where),
            size=_require(row, "size", int, where),
            sha256=_require(row, "sha256", str, where),
            markers=_require(row, "markers", int, where),
            archive_files=_require(row, "archive_files", int, where),
            archive_bytes=_require(row, "archive_bytes", int, where),
            files=_require(row, "files", int, where),
            bytes=_require(row, "bytes", int, where),
            listing_sha256=_require(row, "listing_sha256", str, where),
            content_sha256=_require(row, "content_sha256", str, where),
        )
        if not (_HEX32.match(pin.md5) and _HEX64.match(pin.sha256) and _HEX64.match(pin.listing_sha256) and _HEX64.match(pin.content_sha256)):
            raise BuscoLineagesError(f"{PINS_FILE}: {where} ({pin.name}) has a malformed md5 or sha256")
        if not _DATE.match(pin.version):
            raise BuscoLineagesError(f"{PINS_FILE}: {where} ({pin.name}) has the version {pin.version!r}, not a date")
        lineages.append(pin)
    names = [pin.name for pin in lineages]
    if len(set(names)) != len(names) or len({pin.taxid for pin in lineages}) != len(lineages):
        raise BuscoLineagesError(f"{PINS_FILE}: two datasets share a name or a taxid")
    pins = Pins(
        release=str(data.get("release")),
        orthodb=str(data.get("orthodb")),
        server=str(data.get("server")).rstrip("/"),
        file_versions_url=str(versions.get("url")),
        file_versions_md5=str(versions["md5"]),
        file_versions_read=str(versions["read"]),
        fallback=str(data.get("fallback")),
        lineages=tuple(lineages),
    )
    pins.fallback_pin  # noqa: B018 - the fallback must be one of the pinned datasets
    return pins


def pins_path() -> Path:
    return Path(str(resources.files("funsuite_bgc_np").joinpath("resources").joinpath("busco").joinpath(PINS_FILE)))


_PINS_CACHE: dict[Path, tuple[int, Pins]] = {}


def load_pins() -> Pins:
    """The package's pins, read once per process and file version."""
    path = pins_path()
    stamp = path.stat().st_mtime_ns
    cached = _PINS_CACHE.get(path)
    if cached is None or cached[0] != stamp:
        cached = (stamp, parse_pins(path.read_text(encoding="utf-8")))
        _PINS_CACHE[path] = cached
    return cached[1]


# --------------------------------------------------------------------------------------------------------------------
# Where, and reading a dataset


def busco_lineages_root() -> Path:
    """The asset root (``FUNSUITE_BUSCO_LINEAGES_DIR``, else ``third_party/busco_lineages``)."""
    return tool_asset_root(TOOL)


def lineage_dir(name: str, root: Path | None = None) -> Path:
    """The directory of one dataset (it may not exist: the pre-flight says so)."""
    return (root if root is not None else busco_lineages_root()) / LINEAGES_DIR / name


def read_dataset_cfg(directory: Path) -> dict[str, str]:
    """``dataset.cfg`` of a dataset as a dict of its ``key=value`` lines (the BUSCO software's own file)."""
    values: dict[str, str] = {}
    for line in (directory / CONFIG_FILE).read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip()
    return values


def marker_ids(directory: Path) -> list[str]:
    """The marker ids of a dataset (``100014at147548``), sorted: the stems of ``hmms/*.hmm``."""
    return sorted(path.name[: -len(HMM_SUFFIX)] for path in (directory / HMMS_DIR).iterdir() if path.name.endswith(HMM_SUFFIX))


def hmm_path(directory: Path, marker: str) -> Path:
    """The profile of one marker: ``hmms/<marker>.hmm``."""
    return directory / HMMS_DIR / f"{marker}{HMM_SUFFIX}"


def _tab_rows(path: Path, columns: int, what: str) -> Iterable[list[str]]:
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        fields = line.split("\t")
        if len(fields) < columns:
            raise BuscoLineagesError(f"{path} line {number}: {what} needs {columns} tab-separated fields, found {len(fields)}")
        yield fields


def read_scores_cutoff(directory: Path) -> dict[str, float]:
    """``scores_cutoff``: each marker's bit-score cutoff (a hit of that marker counts at or above it; BUSCO's own rule, applied by the caller)."""
    return {fields[0]: float(fields[1]) for fields in _tab_rows(directory / SCORES_FILE, 2, "a score cutoff")}


def read_lengths_cutoff(directory: Path) -> dict[str, tuple[float, float]]:
    """``lengths_cutoff``: each marker's ``(mean protein length, sigma)`` as BUSCO computes them from its orthologs."""
    return {fields[0]: (float(fields[1]), float(fields[2])) for fields in _tab_rows(directory / LENGTHS_FILE, 3, "a length cutoff")}


def links_path(directory: Path) -> Path | None:
    """``links_to_ODB<version>.txt`` of the dataset (the one file with that prefix), else ``None``."""
    found = sorted(path for path in directory.iterdir() if path.name.startswith(LINKS_PREFIX) and path.name.endswith(LINKS_SUFFIX))
    return found[0] if len(found) == 1 else None


def read_marker_descriptions(directory: Path) -> dict[str, str]:
    """Each marker's OrthoDB group description (``links_to_ODB<version>.txt``); empty when the dataset has no such file."""
    path = links_path(directory)
    return {fields[0]: fields[1] for fields in _tab_rows(path, 2, "a marker description")} if path is not None else {}


# --------------------------------------------------------------------------------------------------------------------
# Digests of a file and of a tree


def _say(message: str, reporter: PipelineReporter | None) -> None:
    if reporter is not None:
        reporter.initialization(message)
    else:
        print(f"  ➜ {message}")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 22), b""):
            digest.update(block)
    return digest.hexdigest()


def file_digests(path: Path) -> tuple[str, str]:
    """``(md5, sha256)`` of a file, in one pass."""
    md5, sha = hashlib.md5(), hashlib.sha256()  # noqa: S324 - the server publishes an md5; it is the published pin, not a security boundary
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 22), b""):
            md5.update(block)
            sha.update(block)
    return md5.hexdigest(), sha.hexdigest()


@dataclass(frozen=True)
class TreeDigests:
    """What an unpacked dataset is, as numbers: its file count, bytes and the digests of its listing and of its content."""

    files: int
    bytes: int
    listing_sha256: str
    content_sha256: str | None  # ``None`` when only the listing was read (the run-time check)


def tree_digests(root: Path, *, content: bool, keep: Callable[[str], bool] | None = None) -> TreeDigests:
    """The digests of the files under ``root``: the listing (sorted ``<path>\\t<size>`` lines), and with ``content`` also every file's sha256
    (sorted ``<path>\\t<size>\\t<sha256>`` lines). ``keep`` names the paths (relative to ``root``) that count: a dataset is judged on :func:`is_kept`
    alone, so a lean tree and a whole one have the same digests. A link is not a file of a dataset: it is listed as ``<path>\\tlink`` and so is a difference."""
    listing, whole = hashlib.sha256(), hashlib.sha256()
    total = count = 0
    rows: list[tuple[str, Path]] = []
    for path in root.rglob("*"):
        if path.is_file() or path.is_symlink():
            relative = path.relative_to(root).as_posix()
            if keep is None or keep(relative):
                rows.append((relative, path))
    rows.sort(key=lambda row: row[0])
    for relative, path in rows:
        count += 1
        if path.is_symlink():
            listing.update(f"{relative}\tlink\n".encode())
            whole.update(f"{relative}\tlink\n".encode())
            continue
        size = path.stat().st_size
        total += size
        listing.update(f"{relative}\t{size}\n".encode())
        if content:
            whole.update(f"{relative}\t{size}\t{sha256_file(path)}\n".encode())
    return TreeDigests(count, total, listing.hexdigest(), whole.hexdigest() if content else None)


# --------------------------------------------------------------------------------------------------------------------
# Inspecting an unpacked dataset (the assertions of the build)


def pyhmmer_problem() -> str | None:
    """``None`` when pyhmmer imports at the version HMMER 3.4 needs, else what is wrong and where it comes from."""
    try:
        import pyhmmer
    except ImportError:
        return "pyhmmer is not importable: it comes from environment.yml (conda env 'funsuite-bgc-np')."
    parts = tuple(int(part) for part in re.findall(r"\d+", pyhmmer.__version__)[:3])
    if parts < PYHMMER_MIN_VERSION:
        return (
            f"pyhmmer {pyhmmer.__version__} is older than {'.'.join(map(str, PYHMMER_MIN_VERSION))} (HMMER {HMMER_VERSION}'s C code): "
            "environment.yml asks pyhmmer>=0.12 (conda env 'funsuite-bgc-np')."
        )
    return None


def _marker_lines(path: Path) -> list[str]:
    return [line.split("\t", 1)[0] for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def dataset_problems(directory: Path, pin: LineagePin, *, read_profiles: bool = False) -> list[str]:
    """What makes the unpacked tree in ``directory`` not the dataset ``pin`` describes (empty: it is), from the files themselves: the
    ``dataset.cfg`` and the marker lists. With ``read_profiles`` every profile is also opened as a HMMER3 profile (pyhmmer) and its
    ``NAME`` checked against the marker's number."""
    problems: list[str] = []
    if not (directory / CONFIG_FILE).is_file():
        return [f"{directory} has no {CONFIG_FILE}"]
    config = read_dataset_cfg(directory)
    version_number = pin.name.rsplit("_odb", 1)[-1]
    expected = {"name": pin.name, "ncbi_taxid": str(pin.taxid), "creation_date": pin.version, "OrthoDB_version": version_number, "number_of_BUSCOs": str(pin.markers)}
    for key, want in expected.items():
        if config.get(key) != want:
            problems.append(f"{directory / CONFIG_FILE} says {key}={config.get(key)!r}, the pin says {want!r}")
    if problems:
        return problems
    hmms = sorted(path.name for path in (directory / HMMS_DIR).glob(f"*{HMM_SUFFIX}")) if (directory / HMMS_DIR).is_dir() else []
    stems = [name[: -len(HMM_SUFFIX)] for name in hmms]
    counts: dict[str, int] = {f"{HMMS_DIR}/": len(stems)}
    for name in (SCORES_FILE, LENGTHS_FILE):
        counts[name] = len(_marker_lines(directory / name)) if (directory / name).is_file() else -1
    links = links_path(directory)
    counts[f"{LINKS_PREFIX}*{LINKS_SUFFIX}"] = len(_marker_lines(links)) if links is not None else -1
    for what, count in counts.items():
        if count != pin.markers:
            problems.append(f"{directory / what} lists {count} markers, the pin has {pin.markers}")
    suffix = f"at{pin.taxid}"
    for stem in stems:
        match = _MARKER.match(stem)
        if match is None or match.group(2) != str(pin.taxid):
            problems.append(f"{directory / HMMS_DIR / (stem + HMM_SUFFIX)}: the marker id is not <number>{suffix}")
            break
    for name in (SCORES_FILE, LENGTHS_FILE):
        if (directory / name).is_file() and sorted(_marker_lines(directory / name)) != stems:
            problems.append(f"{directory / name} does not list the markers of {HMMS_DIR}/")
    if problems or not read_profiles:
        return problems
    from pyhmmer.plan7 import HMMFile

    for stem in stems:
        try:
            with HMMFile(hmm_path(directory, stem)) as handle:
                profiles = list(handle)
        except Exception as exc:  # noqa: BLE001 - pyhmmer raises its own and ValueError / OSError: any is "not a HMMER3 profile"
            problems.append(f"{hmm_path(directory, stem)} does not open as a HMMER3 profile ({exc})")
            break
        number = _MARKER.match(stem).group(1)  # type: ignore[union-attr]
        name = profiles[0].name if profiles else None
        name = name.decode() if isinstance(name, bytes) else name  # pyhmmer 0.12 gives str, earlier versions bytes
        if len(profiles) != 1 or name != number:
            problems.append(f"{hmm_path(directory, stem)} holds {len(profiles)} profile(s) named {name!r}, not the one named {number!r}")
            break
    return problems


def dataset_tree_problems(directory: Path, pin: LineagePin, *, deep: bool) -> list[str]:
    """The problems of ONE dataset directory against its pin: the count, bytes and listing of names and sizes of its kept files (:func:`is_kept`; a stat
    walk; members left out, or present on a whole dataset, are not looked at), its ``dataset.cfg`` and marker lists, and, with ``deep``, the sha256 of
    every kept file against the pinned content digest."""
    found = tree_digests(directory, content=deep, keep=is_kept)
    if (found.files, found.bytes) != (pin.files, pin.bytes):
        return [f"{directory} holds {found.files} of the files this package reads / {found.bytes} bytes, the pinned {pin.name} ({pin.version}) has {pin.files} / {pin.bytes}"]
    if found.listing_sha256 != pin.listing_sha256:
        return [f"{directory} is not the pinned {pin.name} ({pin.version}): the names or sizes of its files differ"]
    if deep and found.content_sha256 != pin.content_sha256:
        return [f"{directory} is not the pinned {pin.name} ({pin.version}): a file's content differs (sha256)"]
    return dataset_problems(directory, pin)


def installation_problems(root: Path, pins: Pins | None = None, *, deep: bool = False) -> list[str]:
    """What makes ``root`` not hold the pinned datasets (empty: it does): each dataset's tree (:func:`dataset_tree_problems`, about 1 s
    for the five) and, with ``deep``, every file's sha256."""
    pins = pins or load_pins()
    problems: list[str] = []
    for pin in pins.lineages:
        directory = lineage_dir(pin.name, root)
        problems.extend(dataset_tree_problems(directory, pin, deep=deep) if directory.is_dir() else [f"{directory} is missing"])
    return problems


# --------------------------------------------------------------------------------------------------------------------
# The download and the unpacking

#: ``urlopen``-shaped callable: ``(request, timeout) -> response``; the setup passes the real one, a test its own.
Opener = Callable[..., Any]


def archive_problem(path: Path, pin: LineagePin) -> str | None:
    """``None`` when ``path`` is the pinned archive (size, the server's md5 and the sha256), else what differs."""
    size = path.stat().st_size
    if size != pin.size:
        return f"{size} bytes, not the pinned {pin.size}"
    md5, sha = file_digests(path)
    if md5 != pin.md5:
        return f"md5 {md5}, not the md5 {pin.md5} that file_versions.tsv gives it"
    if sha != pin.sha256:
        return f"sha256 {sha}, not the pinned {pin.sha256}"
    return None


def download_archive(pin: LineagePin, server: str, target: Path, reporter: PipelineReporter | None = None, opener: Opener | None = None) -> None:
    """Fetch the pinned archive through ``<target>.part``, resuming a partial file with an HTTP ``Range`` request, and refuse any size, md5 or
    sha256 but the pinned ones (the file is then deleted and nothing is installed)."""
    url = pin.url(server)
    manual = f"Download {url} (md5 {pin.md5}) by hand to {target} and rerun 'funsuite setup --tools {TOOL}'."
    part = target.with_name(target.name + ".part")
    opener = opener or urllib.request.urlopen
    have = part.stat().st_size if part.is_file() else 0
    if have > pin.size:
        part.unlink()
        have = 0
    resumed = f", resuming at {have / 1e6:.0f} MB" if have else ""
    _say(f"{TOOL}: downloading {url} ({pin.size / 1e6:.0f} MB{resumed})", reporter)
    try:
        if have < pin.size:
            headers = {"User-Agent": USER_AGENT}
            if have:
                headers["Range"] = f"bytes={have}-"
            with opener(urllib.request.Request(url, headers=headers), timeout=120) as response:
                if have and getattr(response, "status", 200) != 206:  # the server ignored the Range header: start again from the beginning
                    have = 0
                with part.open("ab" if have else "wb") as out:
                    shutil.copyfileobj(response, out, length=8 * 1024 * 1024)
    except (OSError, urllib.error.URLError) as exc:  # the partial file stays: the next setup resumes it
        raise BuscoLineagesError(f"Failed to download {url}: {exc}. {manual}") from exc
    problem = archive_problem(part, pin) if part.is_file() else "no file"
    if problem:
        part.unlink(missing_ok=True)
        raise PinMismatch(
            f"The download of {url} has {problem}; it was deleted and nothing was installed. The data server keeps the dated archive "
            f"{pin.archive} unchanged, so this is a corrupted transfer or a changed URL; refresh the pin only as funsuite_bgc_np/busco_lineages.py describes. {manual}"
        )
    os.replace(part, target)


class Unpacked(NamedTuple):
    """The result of :func:`unpack_dataset`: where the kept members are, and what the whole archive held (regular files and their bytes)."""

    path: Path
    archive_files: int
    archive_bytes: int


def unpack_dataset(archive: Path, destination: Path, pin: LineagePin) -> Unpacked:
    """Unpack the pinned archive into ``destination``, keeping only the members :func:`is_kept` names, each written as it is in the archive. Every member
    of the archive is checked, kept or not: only regular files and directories under the top-level ``<name>/`` are accepted, and any other member (a link,
    a device), an absolute path or a ``..`` refuses the whole archive and keeps nothing. The result names the kept tree (``destination / <name>``) and
    what the archive held in all, which the caller compares with the pin. The licence forbids altering a dataset; a subset of its files is not altered."""
    destination.mkdir(parents=True, exist_ok=True)
    top = pin.name
    files = total = 0
    try:
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar:
                parts = Path(member.name).parts
                if member.name.startswith("/") or ".." in parts or not parts or parts[0] != top:
                    raise BuscoLineagesError(f"{archive} holds {member.name!r}, which is not under {top}/: it is not the pinned dataset")
                if member.isdir():
                    continue
                if not member.isfile():
                    raise BuscoLineagesError(f"{archive} holds {member.name!r}, which is not a regular file: it is not the pinned dataset")
                files += 1
                total += member.size
                if not is_kept("/".join(parts[1:])):
                    continue
                target = destination / Path(*parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                source = tar.extractfile(member)
                assert source is not None
                with source, target.open("wb") as out:
                    shutil.copyfileobj(source, out, length=8 * 1024 * 1024)
    except (tarfile.TarError, EOFError, OSError) as exc:
        shutil.rmtree(destination, ignore_errors=True)
        raise BuscoLineagesError(f"{archive} cannot be unpacked ({exc}): it is not the pinned archive {pin.archive}") from exc
    except BuscoLineagesError:
        shutil.rmtree(destination, ignore_errors=True)
        raise
    (destination / top).mkdir(parents=True, exist_ok=True)
    return Unpacked(destination / top, files, total)


def unpacked_problems(directory: Path, pin: LineagePin, unpacked: Unpacked | None = None) -> list[str]:
    """Everything the build asserts of a freshly unpacked dataset: what the whole archive held (``unpacked``, when given), the markers, the profiles
    and the pinned digests of the kept files."""
    problems: list[str] = []
    if unpacked is not None and (unpacked.archive_files, unpacked.archive_bytes) != (pin.archive_files, pin.archive_bytes):
        problems.append(f"{pin.archive} holds {unpacked.archive_files} files / {unpacked.archive_bytes} bytes, the pinned {pin.name} has {pin.archive_files} / {pin.archive_bytes}")
    problems.extend(dataset_problems(directory, pin, read_profiles=True))
    if problems:
        return problems
    return dataset_tree_problems(directory, pin, deep=True)


def free_space_problem(root: Path, pin: LineagePin) -> str | None:
    """A loud refusal when ``root``'s disk cannot hold the archive and its unpacked tree at once (checked before anything is fetched)."""
    root.mkdir(parents=True, exist_ok=True)
    need = pin.size + pin.bytes
    free = shutil.disk_usage(root).free
    if free < need:
        return (
            f"{root} has {free / 1e9:.1f} GB free; installing {pin.name} needs {need / 1e9:.1f} GB at once (the {pin.size / 1e9:.1f} GB archive "
            f"and the {pin.bytes / 1e9:.1f} GB of it that is kept). Free the space or point FUNSUITE_BUSCO_LINEAGES_DIR at a larger disk."
        )
    return None


# --------------------------------------------------------------------------------------------------------------------
# The installation, its manifest and the pre-flight


def manifest_record(pins: Pins) -> dict[str, Any]:
    """The manifest this builder writes for ``pins``."""
    record = pins.record()
    # per dataset: the lineage name, the dated version, the md5, the marker count and the date file_versions.tsv was read
    record["lineages"] = [{**row, "read": pins.file_versions_read} for row in record["lineages"]]
    return {
        "tool": TOOL,
        "builder_version": BUILDER_VERSION,
        **record,
        "hmmer": {"bindings": "pyhmmer", "min_version": ".".join(map(str, PYHMMER_MIN_VERSION)), "hmmer": HMMER_VERSION},
        "kept": {
            "members": ["dataset.cfg", SCORES_FILE, LENGTHS_FILE, f"{LINKS_PREFIX}<version>{LINKS_SUFFIX}", f"{HMMS_DIR}/*{HMM_SUFFIX}"],
            "left_out": list(LEFT_OUT),
            "note": "each kept member is written as the pinned archive holds it; the archive is downloaded and checked whole",
        },
        "licence": LICENCE,
        "citation": CITATION,
        "note": ESSENTIALITY_NOTE,
    }


def manifest_problems(manifest: Mapping[str, Any], root: Path, pins: Pins | None = None) -> list[str]:
    """What makes an installation not the one these pins describe: the builder, the release and every pin the manifest records."""
    pins = pins or load_pins()
    expected = manifest_record(pins)
    errors: list[str] = []
    if manifest.get("builder_version") != BUILDER_VERSION:
        errors.append(f"{root} was installed by builder version {manifest.get('builder_version')}, this package's is {BUILDER_VERSION}")
    for key in ("release", "fallback"):
        if manifest.get(key) != expected[key]:
            errors.append(f"the {key} in {root} is {manifest.get(key)}, the pinned one is {expected[key]}")
    have = {row.get("name"): row for row in manifest.get("lineages") or [] if isinstance(row, dict)}
    for row in expected["lineages"]:
        if have.get(row["name"]) != row:
            errors.append(f"the manifest in {root} does not record the pinned {row['name']} ({row['version']})")
    return errors


def build_installation(
    root: Path,
    pins: Pins | None = None,
    reporter: PipelineReporter | None = None,
    opener: Opener | None = None,
) -> dict[str, Any]:
    """Install every pinned dataset into ``root/lineages/<name>/`` and write the manifest last. A dataset whose kept files already match its pin
    (a lean one, or a whole one of T691's installation) is kept and nothing is fetched for it; a partial archive in ``root/.downloads/`` is
    resumed. A dataset lands in place only when the archive, its kept files and the marker assertions are all as pinned (a failure leaves the
    others as they were, and no manifest). Returns the manifest."""
    pins = pins or load_pins()
    problem = pyhmmer_problem()
    if problem:
        raise BuscoLineagesError(problem)
    root.mkdir(parents=True, exist_ok=True)
    (root / MANIFEST_FILE).unlink(missing_ok=True)
    downloads = root / DOWNLOADS_DIR
    for pin in pins.lineages:
        final = lineage_dir(pin.name, root)
        if final.is_dir() and not dataset_tree_problems(final, pin, deep=True):
            _say(f"{pin.name}: present, {pin.markers} markers (version {pin.version}), every file this package reads at its pinned sha256", reporter)
            continue
        refusal = free_space_problem(root, pin)
        if refusal:
            raise BuscoLineagesError(refusal)
        downloads.mkdir(parents=True, exist_ok=True)
        archive = downloads / pin.archive
        if not (archive.is_file() and archive_problem(archive, pin) is None):
            archive.unlink(missing_ok=True)
            download_archive(pin, pins.server, archive, reporter, opener)
        _say(f"{pin.name}: {pin.size} bytes, md5 {pin.md5[:12]}... and sha256 {pin.sha256[:12]}... as pinned; unpacking", reporter)
        stage = root / f".{pin.name}.unpack"
        shutil.rmtree(stage, ignore_errors=True)
        unpacked = unpack_dataset(archive, stage, pin)
        problems = unpacked_problems(unpacked.path, pin, unpacked)
        if problems:
            shutil.rmtree(stage, ignore_errors=True)
            raise BuscoLineagesError(
                f"{pin.name} ({pin.version}) unpacked to something other than the pinned dataset: " + "; ".join(problems[:5]) + ". The archive was kept in "
                f"{downloads}; review {PINS_FILE} in src/funsuite_bgc_np/resources/busco/ before reinstalling."
            )
        final.parent.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(final, ignore_errors=True)
        os.replace(unpacked.path, final)
        shutil.rmtree(stage, ignore_errors=True)
        archive.unlink(missing_ok=True)
        _say(
            f"{pin.name}: {pin.markers} markers, {pin.files} files kept ({pin.bytes / 1e6:.0f} MB of the archive's {pin.archive_files} files / {pin.archive_bytes / 1e6:.0f} MB) in {final}",
            reporter,
        )
    manifest = manifest_record(pins)
    part = root / f".{MANIFEST_FILE}.part"
    part.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(part, root / MANIFEST_FILE)
    shutil.rmtree(downloads, ignore_errors=True)
    return manifest


def check_busco_lineages_health(pins: Pins | None = None) -> dict[str, Any]:
    """The pre-flight of the datasets: pyhmmer at HMMER 3.4's version, a manifest written by this builder for these pins and each dataset's
    tree (file count, bytes, names and sizes, ``dataset.cfg``). About 1 s; nothing runs and nothing is downloaded. ``funsuite setup`` and
    ``--check-only`` add the sha256 of every file (:func:`deep_problems`)."""
    pins = pins or load_pins()
    status: dict[str, Any] = {"name": TOOL, "ready": True, "binaries": {}, "packages": {}, "assets": {}, "errors": []}
    problem = pyhmmer_problem()
    status["packages"]["pyhmmer"] = problem is None
    if problem:
        status["ready"] = False
        status["errors"].append(problem)
    root = busco_lineages_root()
    manifest_file = root / MANIFEST_FILE
    status["assets"]["manifest"] = manifest_file.is_file()
    if not manifest_file.is_file():
        status["ready"] = False
        status["errors"].append(f"The BUSCO lineage datasets are not installed ({manifest_file} missing). {SETUP_HINT}{asset_root_hint(TOOL)}")
        return status
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        status["ready"] = False
        status["errors"].append(f"{manifest_file} cannot be read ({exc}). {SETUP_HINT}")
        return status
    problems = manifest_problems(manifest, root, pins) + installation_problems(root, pins)
    for pin in pins.lineages:
        status["assets"][pin.name] = lineage_dir(pin.name, root).is_dir()
    if problems:
        status["ready"] = False
        status["errors"].append("; ".join(problems) + f". {SETUP_HINT}{asset_root_hint(TOOL)}")
    status["release"] = manifest.get("release")
    status["lineages"] = [pin.name for pin in pins.lineages]
    return status


def deep_problems(pins: Pins | None = None) -> list[str]:
    """The sha256 of every file of every dataset against the pinned content digest: what ``funsuite setup`` and ``--check-only`` add to the
    sizes a run checks (``setup_tools.DEEP_SHA256_CHECKS``). Nothing is compared while no manifest says an installation exists."""
    root = busco_lineages_root()
    if not (root / MANIFEST_FILE).is_file():
        return []
    return [f"{problem}. {SETUP_HINT}{asset_root_hint(TOOL)}" for problem in installation_problems(root, pins, deep=True)]


def bootstrap_busco_lineages(reporter: PipelineReporter | None = None, opener: Opener | None = None) -> Path:
    """``funsuite setup --tools busco_lineages``: download the pinned archives, check each whole, keep the members this package reads and write the manifest.
    A complete installation for these pins is kept; a dataset that is there and whose kept files match its pin (T691's whole datasets included) is not
    fetched again, so a host that installed the first five downloads only the others."""
    root = busco_lineages_root()
    pins = load_pins()
    health = check_busco_lineages_health(pins)
    if health.get("ready") and not deep_problems():
        _say(f"{TOOL}: present in {root} (BUSCO {pins.release}: {', '.join(health['lineages'])})", reporter)
        return root
    todo = [pin for pin in pins.lineages if not (lineage_dir(pin.name, root).is_dir() and not dataset_tree_problems(lineage_dir(pin.name, root), pin, deep=True))]
    total = sum(pin.size for pin in todo) / 1e9
    _say(
        f"{TOOL}: installing the BUSCO {pins.release} datasets in {root} ({total:.1f} GB to download, {len(todo)} of {len(pins.lineages)} datasets"
        f"{': ' + ', '.join(pin.name for pin in todo) if len(todo) < len(pins.lineages) else ''}; {LICENCE.split(':')[0]}, {pins.file_versions_read}; "
        f"{sum(pin.bytes for pin in pins.lineages) / 1e9:.1f} GB kept on disk for all {len(pins.lineages)})",
        reporter,
    )
    build_installation(root, pins, reporter, opener)
    _say(f"{TOOL}: {len(pins.lineages)} datasets ({', '.join(pin.name + ' ' + str(pin.markers) for pin in pins.lineages)}) in {root}", reporter)
    return root


# --------------------------------------------------------------------------------------------------------------------
# Choosing the dataset of a sample

#: ``LineageChoice.status`` values (T701, decision 80). ``lineage_match``: an installed dataset below the kingdom is on the sample's own lineage (a class, an order
#: or a phylum: ``rank`` says which). The three fallbacks all use the kingdom set, and none names a phylum: the sample is in Fungi with no finer installed set on its
#: lineage, it is not in Fungi at all, or its taxid did not resolve.
LINEAGE_MATCH = "lineage_match"
FALLBACK_KINGDOM_SET = "fallback_kingdom_set"
FALLBACK_OUTSIDE_FUNGI = "fallback_outside_fungi"
FALLBACK_NO_LINEAGE = "fallback_lineage_not_resolved"
FALLBACK_STATUSES = (FALLBACK_KINGDOM_SET, FALLBACK_OUTSIDE_FUNGI, FALLBACK_NO_LINEAGE)


@dataclass(frozen=True)
class LineageChoice:
    """The dataset a sample uses and why. ``in_fungi`` is whether the sample is under Fungi (NCBI taxid 4751), the taxon of the fallback dataset; a fallback is
    never an error, and ``reason`` is the sentence a report records."""

    dataset: str
    taxid: int
    taxon: str
    rank: str
    version: str
    status: str
    reason: str
    in_fungi: bool
    sample_taxid: int | None = None
    sample_taxon: str | None = None
    matched_taxon: str | None = None
    ancestors: tuple[tuple[str, str], ...] = field(default_factory=tuple)

    @property
    def fallback(self) -> bool:
        return self.status != LINEAGE_MATCH

    def record(self) -> dict[str, Any]:
        """The choice as a report records it."""
        return {
            "dataset": self.dataset,
            "version": self.version,
            "taxid": self.taxid,
            "taxon": self.taxon,
            "rank": self.rank,
            "status": self.status,
            "fallback": self.fallback,
            "in_fungi": self.in_fungi,
            "reason": self.reason,
            "sample_taxid": self.sample_taxid,
            "sample_taxon": self.sample_taxon,
        }


def select_lineage(lineage: Any | None, available: Collection[str] | None = None, pins: Pins | None = None) -> LineageChoice:
    """The dataset of a sample from its NCBI lineage (a :class:`funsuite_bgc_np.taxonomy.Lineage`, root first; ``None`` or one that did not
    resolve gives the fallback). The lineage is walked from the taxon upwards and the first ancestor with an installed dataset decides, so the
    most specific installed set wins. ``available`` names the installed datasets (default: every pinned one, so the function is pure);
    the fallback (the kingdom set) is used when nothing finer fits, with the reason recorded and never as an error."""
    pins = pins or load_pins()
    usable = {pin.taxid: pin for pin in pins.lineages if available is None or pin.name in set(available)}
    fallback = pins.fallback_pin
    nodes = tuple(getattr(lineage, "nodes", ()) or ())
    sample = nodes[-1] if nodes else None
    sample_taxid = int(lineage.requested) if lineage is not None and getattr(lineage, "requested", None) is not None else None

    def build(pin: LineagePin, status: str, reason: str, in_fungi: bool, matched: Any | None = None) -> LineageChoice:
        return LineageChoice(
            dataset=pin.name,
            taxid=pin.taxid,
            taxon=pin.taxon,
            rank=pin.rank,
            version=pin.version,
            status=status,
            reason=reason,
            in_fungi=in_fungi,
            sample_taxid=sample_taxid,
            sample_taxon=sample.name if sample is not None else None,
            matched_taxon=matched.name if matched is not None else None,
            ancestors=tuple((node.rank, node.name) for node in nodes if node.rank != "no rank"),
        )

    kingdom = f"{fallback.name} (the {fallback.rank} {fallback.taxon})"
    if sample is None:
        why = getattr(getattr(lineage, "resolution", None), "status", None) if lineage is not None else None
        detail = f"its NCBI taxid ({sample_taxid}) is {why}" if why else "no NCBI taxid was given"
        return build(fallback, FALLBACK_NO_LINEAGE, f"The sample's lineage is unknown ({detail}): {kingdom} is used as the fallback.", in_fungi=False)
    in_fungi = any(node.taxid == fallback.taxid for node in nodes)
    for node in reversed(nodes):
        pin = usable.get(node.taxid)
        if pin is None or pin.name == fallback.name:
            continue
        return build(
            pin,
            LINEAGE_MATCH,
            f"{pin.name} is the most specific installed dataset of the sample's lineage: {node.name} ({node.rank}, taxid {node.taxid}) is "
            f"{'the sample' if node.taxid == sample.taxid else 'an ancestor of ' + sample.name}.",
            in_fungi,
            node,
        )
    if not in_fungi:
        return build(
            fallback,
            FALLBACK_OUTSIDE_FUNGI,
            f"{sample.name} (taxid {sample.taxid}) is not a fungus (it is not under {fallback.taxon}, NCBI taxid {fallback.taxid}) and these datasets are made for fungi: no "
            f"BUSCO dataset of its lineage is installed and {kingdom} is used as the fallback, so a conserved-single-copy call is outside their declared scope.",
            in_fungi=False,
        )
    phyla = [node for node in nodes if node.rank == "phylum"]
    where = f"its phylum {phyla[-1].name}" if phyla else "its lineage"
    return build(
        fallback,
        FALLBACK_KINGDOM_SET,
        f"No installed BUSCO dataset below the kingdom is on the lineage of {sample.name} (taxid {sample.taxid}): {where} has none, so {kingdom} is used as the fallback.",
        in_fungi=True,
    )


def select_lineage_for_taxid(taxid: int | None, taxonomy: Any | None = None, available: Collection[str] | None = None, pins: Pins | None = None) -> LineageChoice:
    """:func:`select_lineage` of an NCBI taxid through the installed taxonomy (``funsuite setup --tools taxdump``; opened here when none is given;
    ``None`` is a sample with no taxid, which uses the fallback and says so)."""
    if taxid is None:
        return select_lineage(None, available, pins)
    if taxonomy is not None:
        return select_lineage(taxonomy.lineage(taxid), available, pins)
    from .taxonomy import Taxonomy

    with Taxonomy.open_installed() as opened:
        return select_lineage(opened.lineage(taxid), available, pins)


def tree_report(archives: Sequence[Path], scratch: Path) -> list[dict[str, Any]]:
    """Maintainer helper for refreshing the pins: unpack each archive into ``scratch`` (the kept members only) and report its size, md5, sha256,
    marker count, what the whole archive held and the digests of the kept files, ready for ``lineages.yaml``. Nothing is installed."""
    rows: list[dict[str, Any]] = []
    for archive in archives:
        name = archive.name.split(".tar.gz")[0]
        stem, _, version = name.rpartition(".")
        # <lineage>_odb12.2.2026-05-13 -> name <lineage>_odb12.2, version 2026-05-13
        match = re.match(r"^(?P<name>.+_odb\d+(?:\.\d+)?)\.(?P<version>\d{4}-\d{2}-\d{2})$", name)
        if match is None:
            raise BuscoLineagesError(f"{archive.name} is not <lineage>_odb<N>.<N>.<date>.tar.gz")
        lineage, version = match.group("name"), match.group("version")
        md5, sha = file_digests(archive)
        probe = LineagePin(lineage, "", 0, "", version, md5, archive.stat().st_size, sha, 0, 0, 0, 0, 0, "0" * 64, "0" * 64)
        unpacked = unpack_dataset(archive, scratch / lineage, probe)
        digests = tree_digests(unpacked.path, content=True, keep=is_kept)
        config = read_dataset_cfg(unpacked.path)
        rows.append(
            {
                "name": lineage,
                "version": version,
                "md5": md5,
                "size": archive.stat().st_size,
                "sha256": sha,
                "markers": int(config.get("number_of_BUSCOs", "0")),
                "taxid": int(config.get("ncbi_taxid", "0")),
                "archive_files": unpacked.archive_files,
                "archive_bytes": unpacked.archive_bytes,
                "files": digests.files,
                "bytes": digests.bytes,
                "listing_sha256": digests.listing_sha256,
                "content_sha256": digests.content_sha256,
            }
        )
    return rows


__all__ = [
    "BUILDER_VERSION",
    "BuscoLineagesError",
    "CITATION",
    "ESSENTIALITY_NOTE",
    "FALLBACK_KINGDOM_SET",
    "FALLBACK_NO_LINEAGE",
    "FALLBACK_OUTSIDE_FUNGI",
    "FALLBACK_STATUSES",
    "FUNGI_TAXID",
    "HMMER_VERSION",
    "LEFT_OUT",
    "LICENCE",
    "LINEAGE_MATCH",
    "LineageChoice",
    "LineagePin",
    "PinMismatch",
    "Pins",
    "TOOL",
    "Unpacked",
    "bootstrap_busco_lineages",
    "build_installation",
    "busco_lineages_root",
    "check_busco_lineages_health",
    "deep_problems",
    "hmm_path",
    "installation_problems",
    "is_kept",
    "lineage_dir",
    "load_pins",
    "manifest_problems",
    "marker_ids",
    "parse_pins",
    "pyhmmer_problem",
    "read_dataset_cfg",
    "read_lengths_cutoff",
    "read_marker_descriptions",
    "read_scores_cutoff",
    "select_lineage",
    "select_lineage_for_taxid",
]
