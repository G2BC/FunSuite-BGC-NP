"""Gene Prediction's retrieval of host-genome data from NCBI at run time: cached, recorded, loud on failure (T564, board decision 65, U14, T561 N1).

**This is the one decided exception to the project rule "no download or configuration at run time"** (the user, 2026-10-29: host-genome models
come from NCBI at run time, "most reliable"; the rule stands for everything else, and every program is installed by ``funsuite setup``). The
exception is bounded:

* every answer is **cached** under ``~/.cache/funsuite/ncbi/`` (``FUNSUITE_NCBI_CACHE_DIR`` names another directory, used alone; else
  ``$XDG_CACHE_HOME/funsuite/ncbi``), one file per request, keyed by the accession.version (or, for a search by name, by the name), with a
  ``.meta.json`` beside it holding the URL, the date, the bytes and the sha256. A cached file is read again only after its sha256 matches; it never
  expires (a run is reproducible from it; delete the file to ask NCBI again) and the report records the date of the original retrieval;
* every fetch is **recorded** (:class:`~funsuite_bgc_np.consolidation.models.HostFetch`: URL, accession.version, kind, date, bytes, sha256,
  whether it came from the cache), whatever the run does with it;
* a failure is **loud**: an unreachable network, an HTTP error, an answer that is not what was asked for and a cache that lacks an entry in
  ``--offline`` mode are all :class:`NcbiUnavailable` with the reason; the caller records ``host_models: unavailable (<reason>)`` and the step is
  ``degraded``. Nothing is guessed and no empty result is returned;
* ``--offline`` (``gene_prediction.offline``) makes no request at all: the cache is read, and an entry it lacks is the failure above.

The services (verified 2026-10-29): the **NCBI Datasets v2 API** (``https://api.ncbi.nlm.nih.gov/datasets/v2``: the assembly report, the sequence
report that maps a sequence's GenBank accession, RefSeq accession, name and length, the assembly reports of a taxon, and the genome data package of
the genome FASTA, the GFF3 and the proteins; its responses say ``x-ratelimit-limit: 5`` without an API key) and **E-utilities** ``efetch`` (a
nuccore record or a window of it, as FASTA or GenBank; at most 3 requests a second without an API key). Both are reached through the one
:class:`~funsuite_bgc_np.ncbi_nuccore.NuccoreClient` that fetched the fungal MIBiG 5.0rc1 records (T491): at most one request every 0.4 s (2.5 a
second, below both limits), a few attempts with a back-off on a busy server, ``tool=FunSuite-BGC-NP`` always, and ``email`` / ``api_key`` only when
the person running the command set ``FUNSUITE_NCBI_EMAIL`` / ``FUNSUITE_NCBI_API_KEY`` (``NCBI_API_KEY``, the name NCBI's own tools read, is
read when the first is unset). The Datasets API takes the key as an ``api-key`` header, E-utilities as the ``api_key`` parameter.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.parse
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..consolidation.models import HostFetch
from ..ncbi_nuccore import API_KEY_VARIABLE, EMAIL_VARIABLE, NuccoreClient, NuccoreError
from ..tool_assets import cache_home_dir

#: The directory of the cache; used alone when set (a wrong path is the person's to correct, never replaced by the default).
NCBI_CACHE_DIR_VAR = "FUNSUITE_NCBI_CACHE_DIR"
DATASETS_URL = "https://api.ncbi.nlm.nih.gov/datasets/v2"
#: The page size of a Datasets report listing (the API's maximum).
PAGE_SIZE = 1000
#: What the genome package of an assembly holds for Gene Prediction: the genome FASTA, the GFF3 and the proteins.
PACKAGE_ANNOTATION_TYPES: tuple[str, ...] = ("GENOME_FASTA", "GENOME_GFF", "PROT_FASTA")
#: A page of a listing is followed at most this many times (a taxon of 10 pages is 10,000 assemblies: far past a host search).
MAX_PAGES = 10
_CHUNK = 1 << 20


class NcbiUnavailable(RuntimeError):
    """NCBI could not be reached, answered something that is not what was asked for, or (``--offline``) the cache lacks the entry. ``str(error)``
    is the reason the report records."""


class NcbiNotFound(NcbiUnavailable):
    """NCBI answered, and has no such record (an HTTP 404, or an empty list for an accession). Distinct from an outage: the host does not exist."""


def ncbi_cache_dir() -> Path:
    """The cache directory: ``FUNSUITE_NCBI_CACHE_DIR`` when set (used alone), else ``$XDG_CACHE_HOME/funsuite/ncbi``, else ``~/.cache/funsuite/ncbi``."""
    raw = os.environ.get(NCBI_CACHE_DIR_VAR)
    if raw:
        return Path(raw).expanduser().resolve()
    return cache_home_dir() / "funsuite" / "ncbi"


def default_client() -> NuccoreClient:
    """The client of a run: the optional email and API key come from the environment (the module docstring); nothing about the person is sent otherwise."""
    key = os.environ.get(API_KEY_VARIABLE) or os.environ.get("NCBI_API_KEY")
    return NuccoreClient(email=os.environ.get(EMAIL_VARIABLE), api_key=key)


def _slug(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:40] or "query"
    return f"{cleaned}-{hashlib.sha256(text.encode()).hexdigest()[:10]}"


@dataclass(frozen=True)
class Retrieved:
    """A file of the cache and the :class:`HostFetch` that records how it got there."""

    path: Path
    fetch: HostFetch


class NcbiFetcher:
    """Cached, recorded, loud retrieval of NCBI data (the module docstring). ``fetches`` lists every request or cache hit of this fetcher, in order;
    ``client`` is the polite :class:`NuccoreClient` (a unit test passes one with a recorded ``opener``)."""

    def __init__(
        self,
        *,
        cache_dir: Path | None = None,
        offline: bool = False,
        client: NuccoreClient | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self.cache_dir = (cache_dir or ncbi_cache_dir()).expanduser()
        self.offline = offline
        self.client = client or default_client()
        self._now = now or (lambda: datetime.now(timezone.utc))
        self.fetches: list[HostFetch] = []

    # ------------------------------------------------------------------ the cache

    def _meta_path(self, path: Path) -> Path:
        return path.with_name(path.name + ".meta.json")

    def _read_cached(self, path: Path) -> dict[str, Any] | None:
        """The metadata of a cache entry whose file still has the recorded size and sha256, else ``None`` (absent or corrupt)."""
        meta_path = self._meta_path(path)
        if not (path.is_file() and meta_path.is_file()):
            return None
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(meta, dict) or meta.get("size_bytes") != path.stat().st_size:
            return None
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(_CHUNK), b""):
                digest.update(chunk)
        return meta if digest.hexdigest() == meta.get("sha256") else None

    def _entry(
        self,
        relative: str,
        url: str,
        accession: str,
        kind: str,
        *,
        check: Callable[[Path], str | None] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Retrieved:
        """The cache entry ``relative``: from the cache when its sha256 matches, else fetched from ``url`` (a streamed GET; not in ``--offline`` mode).
        ``check(path)`` returns a problem for an answer that is not what was asked for (the file is then removed)."""
        path = self.cache_dir / relative
        meta = self._read_cached(path)
        if meta is not None:
            fetch = HostFetch(
                url=str(meta.get("url", url)),
                retrieved_at=meta.get("retrieved_at"),
                size_bytes=meta.get("size_bytes"),
                sha256=meta.get("sha256"),
                cached=True,
                accession=accession,
                kind=kind,
            )
            self.fetches.append(fetch)
            return Retrieved(path, fetch)
        if self.offline:
            raise NcbiUnavailable(
                f"offline: the {kind} of {accession} is not in the cache ({path}); run once without --offline to fetch it from NCBI "
                f"({url.split('&api_key=')[0]})"
            )
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(path.name + f".part{os.getpid()}")
        digest = hashlib.sha256()
        size = 0

        def stream(response: Any) -> None:
            nonlocal size
            with open(partial, "wb") as handle:
                for chunk in iter(lambda: response.read(_CHUNK), b""):
                    handle.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)

        shown = url.split("&api_key=")[0]
        try:
            self.client.request(url, headers=headers, reader=stream)
        except NuccoreError as exc:
            partial.unlink(missing_ok=True)
            if exc.status == 404:
                raise NcbiNotFound(f"NCBI has no {kind} for {accession} ({exc})") from exc
            raise NcbiUnavailable(f"the {kind} of {accession} could not be fetched from NCBI: {exc}") from exc
        except OSError as exc:
            partial.unlink(missing_ok=True)
            raise NcbiUnavailable(f"the {kind} of {accession} could not be stored in the cache {path.parent}: {exc}") from exc
        if size == 0:
            partial.unlink(missing_ok=True)
            raise NcbiUnavailable(f"NCBI's answer to {shown} is empty")
        if check is not None:
            problem = check(partial)
            if problem:
                partial.unlink(missing_ok=True)
                raise NcbiUnavailable(f"NCBI's answer to {shown} is not the {kind} of {accession}: {problem}")
        retrieved_at = self._now().replace(microsecond=0).isoformat()
        os.replace(partial, path)
        self._meta_path(path).write_text(
            json.dumps(
                {"url": shown, "accession": accession, "kind": kind, "retrieved_at": retrieved_at, "size_bytes": size, "sha256": digest.hexdigest()},
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        fetch = HostFetch(url=shown, retrieved_at=retrieved_at, size_bytes=size, sha256=digest.hexdigest(), cached=False, accession=accession, kind=kind)
        self.fetches.append(fetch)
        return Retrieved(path, fetch)

    # ------------------------------------------------------------------ the Datasets API

    def _datasets_headers(self) -> dict[str, str]:
        return {"api-key": self.client.api_key, "Accept": "application/json"} if self.client.api_key else {"Accept": "application/json"}

    @staticmethod
    def _json_problem(path: Path) -> str | None:
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return f"not JSON ({exc})"
        return None if isinstance(value, dict) else "not a JSON object"

    def _listing(self, relative_stem: str, url: str, accession: str, kind: str) -> list[dict[str, Any]]:
        """Every report of a paged Datasets listing, in order; each page is a cache entry of its own."""
        reports: list[dict[str, Any]] = []
        token: str | None = None
        for page in range(1, MAX_PAGES + 1):
            page_url = url if token is None else f"{url}&page_token={urllib.parse.quote(token)}"
            entry = self._entry(
                f"{relative_stem}.p{page}.json", page_url, accession, kind, check=self._json_problem, headers=self._datasets_headers()
            )
            body = json.loads(entry.path.read_text(encoding="utf-8"))
            reports.extend(body.get("reports") or [])
            token = body.get("next_page_token") or None
            if not token:
                return reports
        raise NcbiUnavailable(f"the {kind} of {accession} has more than {MAX_PAGES} pages of {PAGE_SIZE}: not a host search")

    def dataset_report(self, accession: str) -> dict[str, Any]:
        """The Datasets assembly report of ``accession`` (a ``GCA_`` / ``GCF_`` accession, with or without its version). :class:`NcbiNotFound` when NCBI
        has none."""
        entry = self._entry(
            f"datasets/dataset_report/{accession}.json",
            f"{DATASETS_URL}/genome/accession/{accession}/dataset_report",
            accession,
            "dataset_report",
            check=self._json_problem,
            headers=self._datasets_headers(),
        )
        reports = json.loads(entry.path.read_text(encoding="utf-8")).get("reports") or []
        if not reports:
            raise NcbiNotFound(f"NCBI has no assembly report for {accession}")
        return reports[0]

    def sequence_reports(self, accession: str) -> list[dict[str, Any]]:
        """The sequence reports of an assembly: one per sequence, with its GenBank accession, RefSeq accession, name, length and role."""
        return self._listing(
            f"datasets/sequence_report/{accession}",
            f"{DATASETS_URL}/genome/accession/{accession}/sequence_reports?page_size={PAGE_SIZE}",
            accession,
            "sequence_report",
        )

    def taxon_reports(self, name: str) -> list[dict[str, Any]]:
        """The current, annotated assembly reports of a taxon named by ``name`` (any rank; Datasets resolves it), RefSeq and GenBank both."""
        quoted = urllib.parse.quote(name, safe="")
        return self._listing(
            f"datasets/taxon_reports/{_slug(name)}",
            f"{DATASETS_URL}/genome/taxon/{quoted}/dataset_report?filters.assembly_version=current&filters.has_annotation=true&page_size={PAGE_SIZE}",
            name,
            "taxon_reports",
        )

    def genome_package(self, accession: str) -> Retrieved:
        """The genome data package of an assembly (a ZIP of the genome FASTA, the GFF3 and the protein FASTA)."""
        types = "&".join(f"include_annotation_type={name}" for name in PACKAGE_ANNOTATION_TYPES)
        return self._entry(
            f"datasets/package/{accession}.zip",
            f"{DATASETS_URL}/genome/accession/{accession}/download?{types}&hydrated=FULLY_HYDRATED&filename={accession}.zip",
            accession,
            "genome_package",
            check=lambda path: None if zipfile.is_zipfile(path) else "not a ZIP archive",
            headers={"api-key": self.client.api_key} if self.client.api_key else None,
        )

    def protein_package(self, accession: str) -> Retrieved:
        """The protein data package of an assembly (a ZIP holding its ``protein.faa`` and no genome: T566's related-species projection, which needs the proteins of an annotated
        assembly and nothing else). Cached under ``datasets/protein_package/``, its own entry beside the genome package's."""
        return self._entry(
            f"datasets/protein_package/{accession}.zip",
            f"{DATASETS_URL}/genome/accession/{accession}/download?include_annotation_type=PROT_FASTA&hydrated=FULLY_HYDRATED&filename={accession}.proteins.zip",
            accession,
            "protein_package",
            check=lambda path: None if zipfile.is_zipfile(path) else "not a ZIP archive",
            headers={"api-key": self.client.api_key} if self.client.api_key else None,
        )

    # ------------------------------------------------------------------ E-utilities

    def efetch(self, accession: str, rettype: str, start: int | None = None, stop: int | None = None) -> Retrieved:
        """A nuccore record (``rettype`` ``fasta`` or ``gbwithparts``) or the window ``start``-``stop`` (1-based inclusive) of it."""
        if rettype not in ("fasta", "gbwithparts"):
            raise ValueError("rettype is fasta or gbwithparts")
        window = "whole" if start is None else f"{start}-{stop}"
        kind = ("region_" if start is not None else "contig_") + ("fasta" if rettype == "fasta" else "genbank")
        marker = ">" if rettype == "fasta" else "LOCUS"

        def check(path: Path) -> str | None:
            with open(path, "rb") as handle:
                head = handle.read(200).decode("utf-8", errors="replace")
            return None if head.startswith(marker) else f"it starts {head[:80]!r}"

        return self._entry(
            f"efetch/{accession}/{rettype}.{window}.{'fa' if rettype == 'fasta' else 'gb'}",
            self.client.url(accession, start, stop, rettype=rettype),
            accession,
            kind,
            check=check,
        )


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def package_members(archive: Path) -> dict[str, str]:
    """The names of the files of a genome data package by role: ``genome`` (the genomic FASTA), ``gff3``, ``proteins``. A role the package lacks is
    absent from the answer."""
    found: dict[str, str] = {}
    with zipfile.ZipFile(archive) as bundle:
        for name in bundle.namelist():
            base = name.rsplit("/", 1)[-1]
            if "/data/" not in name:
                continue
            if base.endswith(("_genomic.fna", "_genomic.fna.gz")) or (base.endswith(".fna") and "genomic" in base):
                found.setdefault("genome", name)
            elif base == "genomic.gff":
                found.setdefault("gff3", name)
            elif base == "protein.faa":
                found.setdefault("proteins", name)
    return found


def extract_member(archive: Path, member: str, destination: Path) -> Path:
    """Extract one member of a package to ``destination`` (once: an existing file of the right size is kept). Streamed; the package may hold a
    genome of tens of megabases."""
    with zipfile.ZipFile(archive) as bundle:
        info = bundle.getinfo(member)
        if destination.is_file() and destination.stat().st_size == info.file_size:
            return destination
        destination.parent.mkdir(parents=True, exist_ok=True)
        partial = destination.with_name(destination.name + f".part{os.getpid()}")
        with bundle.open(info) as source, open(partial, "wb") as target:
            for chunk in iter(lambda: source.read(_CHUNK), b""):
                target.write(chunk)
        os.replace(partial, destination)
    return destination

