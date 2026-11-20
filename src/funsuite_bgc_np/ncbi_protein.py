"""NCBI Protein: the sequences of the GenBank, EMBL and DDBJ protein accessions a PHI-base record names (T700; ``funsuite setup --tools phibase``).

PHI-base's release CSV names a UniProtKB accession for 87 % of its records (``ProteinID``). Of the 3,119 records that say ``no data found`` there,
702 hold a GenBank or EMBL **protein** accession in ``GeneLocusID`` (``CAC22481``, ``EAA72509.1``: three letters and five or seven digits, an
optional version; 382 distinct), which NCBI Protein serves. :mod:`funsuite_bgc_np.phibase_db` reads those sequences through this module, so the
records enter the database like the others (``sequence_source`` ``ncbi_protein``).

* ``efetch.fcgi?db=protein&id=<accession>,<accession>,...&rettype=fasta&retmode=text`` (the EFetch chapter of the E-utilities manual,
  https://www.ncbi.nlm.nih.gov/books/NBK25499/): at most :data:`BATCH_SIZE` identifiers a request (the URL is short; NCBI asks for POST above
  about 200), at most 2.5 requests a second through the client of :mod:`funsuite_bgc_np.ncbi_nuccore` (``tool=FunSuite-BGC-NP``, and the
  ``email`` and ``api_key`` parameters only when the person running setup set ``FUNSUITE_NCBI_EMAIL`` and ``FUNSUITE_NCBI_API_KEY``; nothing about
  anybody is sent otherwise, and what a cached answer records of its request has neither).
* **What the answers look like** (read 2026-11-20): an identifier that names a record is answered by its FASTA record, whose first word is the
  ``accession.version`` (an identifier written without a version gets the latest); an identifier NCBI does not hold is left out of an answer that
  has other records (HTTP 200), and a request whose identifiers are all unknown is answered HTTP 400 with ``Failed to retrieve sequence`` (the
  letters of the message are spaced out and the body is form-encoded: it is compared with its spaces removed). Both are results, not failures: the
  record is listed as skipped with the reason. Anything else (another status, a body that is not FASTA) stops the build.
* **Every raw answer is kept** in ``<asset root>/cache/ncbi_protein/``, one file for each request (the identifiers, the HTTP status, the day, the body as
  received): NCBI Protein has no release to pin, so these files are the record of the sequences used and a rebuild reads them instead of asking again.
* An answer is accepted for an identifier only when the record NCBI returned IS that accession (the same accession and, when the identifier carries a
  version, the same version). A record of another accession (a replaced or merged one) is never taken for it; it is listed with the answer.

No run reads the network: this module is imported by ``funsuite setup`` and the maintainer tools only.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.parse
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

from .ncbi_nuccore import API_KEY_VARIABLE, EFETCH_URL, EMAIL_VARIABLE, TOOL_NAME, NuccoreClient, NuccoreError

#: A GenBank, EMBL or DDBJ protein accession (https://www.ncbi.nlm.nih.gov/genbank/acc_prefix/: three letters and five digits, or since 2013 seven),
#: with an optional version. A RefSeq accession (``WP_``, ``NP_``), a nucleotide one and a locus tag are not this.
PROTEIN_ACCESSION = re.compile(r"^[A-Z]{3}(?:[0-9]{5}|[0-9]{7})(?:\.[0-9]+)?$")
#: Identifiers a request names (the URL stays short: 100 of 11 characters).
BATCH_SIZE = 100
STATUS_OK = 200
#: HTTP 400 is NCBI's answer to a request in which no identifier names a record.
STATUS_NOT_FOUND = 400
#: The reason NCBI writes, compared with white space removed (it spaces the letters out).
NOT_FOUND_MESSAGE = "failedtoretrievesequence"


class ProteinFetchError(RuntimeError):
    """NCBI Protein could not be asked, or answered something this package does not understand."""


@dataclass(frozen=True)
class ProteinRequest:
    """One question to NCBI Protein: a batch of accessions (sorted, distinct, at most :data:`BATCH_SIZE`)."""

    ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.ids or len(self.ids) > BATCH_SIZE or list(self.ids) != sorted(set(self.ids)):
            raise ValueError(f"an NCBI Protein request names 1 to {BATCH_SIZE} distinct accessions, sorted")
        bad = [i for i in self.ids if not PROTEIN_ACCESSION.match(i)]
        if bad:
            raise ValueError(f"not a GenBank, EMBL or DDBJ protein accession: {', '.join(bad[:5])}")

    def url(self, email: str | None = None, api_key: str | None = None) -> str:
        """The request's URL. ``email`` and ``api_key`` are NCBI's optional parameters; the URL a record keeps has neither."""
        params = {"db": "protein", "id": ",".join(self.ids), "rettype": "fasta", "retmode": "text", "tool": TOOL_NAME}
        if email:
            params["email"] = email
        if api_key:
            params["api_key"] = api_key
        return f"{EFETCH_URL}?{urllib.parse.urlencode(params)}"

    def filename(self) -> str:
        return f"ncbi_protein-{hashlib.sha256(chr(10).join(self.ids).encode('utf-8')).hexdigest()}.json"


@dataclass(frozen=True)
class ProteinResponse:
    """A recorded answer: what was asked, the HTTP status, the day and the body as received."""

    request: ProteinRequest
    http_status: int
    retrieved: str
    body: str

    def record(self) -> dict[str, Any]:
        return {"ids": list(self.request.ids), "url": self.request.url(), "http_status": self.http_status, "retrieved": self.retrieved, "body": self.body}

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> ProteinResponse:
        return cls(ProteinRequest(tuple(record["ids"])), int(record["http_status"]), record["retrieved"], record["body"])


class ProteinCache:
    """The raw answers in a directory (``<asset root>/cache/ncbi_protein/``), one file for each request."""

    def __init__(self, directory: Path) -> None:
        self.directory = Path(directory)

    def path(self, request: ProteinRequest) -> Path:
        return self.directory / request.filename()

    def get(self, request: ProteinRequest) -> ProteinResponse | None:
        path = self.path(request)
        if not path.is_file():
            return None
        try:
            response = ProteinResponse.from_record(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError) as exc:
            raise ProteinFetchError(f"{path} is not a recorded NCBI Protein response ({exc}); delete it and run setup again") from exc
        if response.request != request:
            raise ProteinFetchError(f"{path} records another request than the one it is named for")
        return response

    def put(self, response: ProteinResponse) -> Path:
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.path(response.request)
        part = path.with_name(f".{path.name}.part")
        part.write_text(json.dumps(response.record(), sort_keys=True, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.replace(part, path)
        return path

    def digest(self) -> tuple[int, str]:
        """``(files, sha256 over each file's name, status, day and the sha256 of its body)``: the exact answers a build used."""
        digest = hashlib.sha256()
        count = 0
        if self.directory.is_dir():
            for path in sorted(self.directory.glob("ncbi_protein-*.json")):
                try:
                    record = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, ValueError) as exc:
                    raise ProteinFetchError(f"{path} is not a recorded NCBI Protein response ({exc})") from exc
                line = "\t".join((path.name, str(record["http_status"]), record["retrieved"], hashlib.sha256(record["body"].encode("utf-8")).hexdigest()))
                digest.update(line.encode("utf-8") + b"\n")
                count += 1
        return count, digest.hexdigest()


def not_found(body: str | None) -> bool:
    """``True`` when an HTTP 400 body is NCBI's "Failed to retrieve sequence" (form-encoded, its letters spaced out)."""
    return NOT_FOUND_MESSAGE in re.sub(r"\s+", "", urllib.parse.unquote_plus(body or "")).lower()


class NcbiProteinClient(NuccoreClient):
    """EFetch of protein FASTA, with the politeness, retries and credentials rules of :class:`~funsuite_bgc_np.ncbi_nuccore.NuccoreClient`
    (at most 2.5 requests a second). ``opener``, ``sleep``, ``monotonic`` and ``now`` are the seams of the unit tier."""

    def __init__(self, *, now: Callable[[], datetime] = lambda: datetime.now(timezone.utc), **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._now = now

    def _day(self, stamp: str | None) -> str:
        try:
            if stamp:
                return parsedate_to_datetime(stamp).astimezone(timezone.utc).date().isoformat()
        except (TypeError, ValueError):
            pass
        return self._now().date().isoformat()

    def fetch_proteins(self, request: ProteinRequest) -> ProteinResponse:
        """NCBI's answer to ``request``: HTTP 200 with the records it holds, or HTTP 400 when it holds none of them (both are kept)."""
        url = request.url(self.email, self.api_key)

        def read(response: Any) -> tuple[str, str | None]:
            return response.read().decode("utf-8"), response.headers.get("Date")

        try:
            body, stamp = self.request(url, reader=read)
        except NuccoreError as exc:
            if exc.status != STATUS_NOT_FOUND:
                raise
            if not not_found(exc.body):
                raise ProteinFetchError(f"NCBI answered 400 to {request.url()} and its reason is not 'Failed to retrieve sequence': {(exc.body or '')[:200]!r}") from exc
            return ProteinResponse(request, STATUS_NOT_FOUND, self._day(None), exc.body or "")
        return ProteinResponse(request, STATUS_OK, self._day(stamp), body)


def client_from_environment() -> NcbiProteinClient:
    """The client of ``funsuite setup``: the optional email and API key come from ``FUNSUITE_NCBI_EMAIL`` and ``FUNSUITE_NCBI_API_KEY``."""
    return NcbiProteinClient(email=os.environ.get(EMAIL_VARIABLE), api_key=os.environ.get(API_KEY_VARIABLE))


def parse_protein_fasta(response: ProteinResponse) -> dict[str, tuple[str, str]]:
    """The records of an answer by ``accession.version``: ``(definition line after the accession, sequence)``. An answer of HTTP 400 holds none. A
    body of HTTP 200 that is not FASTA, or names an accession twice with different records (an identifier asked for twice is answered twice, alike), is
    an error here and never "no such record"."""
    if response.http_status == STATUS_NOT_FOUND:
        if not not_found(response.body):
            raise ProteinFetchError(f"{response.request.url()}: the recorded 400 is not 'Failed to retrieve sequence'")
        return {}
    if response.http_status != STATUS_OK:
        raise ProteinFetchError(f"{response.request.url()}: recorded status {response.http_status}")
    text = response.body.strip()
    if text and not text.startswith(">"):
        raise ProteinFetchError(f"{response.request.url()}: the answer is not FASTA ({text[:120]!r})")
    records: dict[str, tuple[str, str]] = {}
    for block in text.split("\n>") if text else []:
        head, _, rest = block.lstrip(">").partition("\n")
        words = head.split(None, 1)
        if not words:
            raise ProteinFetchError(f"{response.request.url()}: a FASTA record with no accession")
        record = (words[1] if len(words) > 1 else "", "".join(rest.split()).upper())
        if words[0] in records and records[words[0]] != record:
            raise ProteinFetchError(f"{response.request.url()}: the answer holds {words[0]} twice, with different definition lines or sequences")
        records[words[0]] = record
    return records


@dataclass(frozen=True)
class NcbiProtein:
    """The record NCBI Protein returned for an identifier: ``asked`` as PHI-base wrote it, ``accession`` as ``accession.version``."""

    asked: str
    accession: str
    sequence: str
    description: str


@dataclass
class ProteinResolution:
    """What :func:`resolve_proteins` found: a record for each identifier it could, a reason for each it could not."""

    found: dict[str, NcbiProtein] = field(default_factory=dict)
    failed: dict[str, str] = field(default_factory=dict)
    #: Records an answer held that no identifier of its request names, by accession (never taken for an identifier).
    unmatched: dict[str, str] = field(default_factory=dict)
    requests: int = 0
    cached: int = 0


def _batches(ids: Sequence[str], size: int) -> Iterable[tuple[str, ...]]:
    for start in range(0, len(ids), size):
        yield tuple(ids[start : start + size])


def _match(asked: str, records: dict[str, tuple[str, str]]) -> tuple[str | None, str | None]:
    """``(accession.version of the record that IS the identifier, or None; why not)``."""
    base, _, version = asked.partition(".")
    if version:
        return (asked, None) if asked in records else (None, f"NCBI Protein returned no record for {asked} (a version it does not hold, or a withdrawn record)")
    held = sorted(accession for accession in records if accession.partition(".")[0] == base)
    if len(held) == 1:
        return held[0], None
    if held:
        return None, f"NCBI Protein returned several versions of {asked} ({', '.join(held)}) for one identifier"
    return None, f"NCBI Protein returned no record for {asked} (an accession it does not hold, or a withdrawn record)"


def resolve_proteins(
    accessions: Iterable[str],
    cache: ProteinCache,
    client: NcbiProteinClient | None,
    *,
    batch_size: int = BATCH_SIZE,
    progress: Callable[[str], None] | None = None,
) -> ProteinResolution:
    """The protein record of each accession, from NCBI Protein (``client`` is ``None`` for an offline rebuild: every answer must be in the cache).
    Every answer is kept as received. An identifier is resolved only by the record that is that accession (see the module's last rule); one NCBI
    does not hold, or answers with another accession's record only, is in :attr:`ProteinResolution.failed` with the reason."""
    result = ProteinResolution()
    wanted = sorted(set(accessions))
    for batch in _batches(wanted, batch_size):
        request = ProteinRequest(batch)
        response = cache.get(request)
        if response is not None:
            result.cached += 1
        else:
            if client is None:
                raise ProteinFetchError(
                    f"the NCBI Protein answer for {len(batch)} accession(s) (first: {batch[0]}) is not in {cache.directory} and this build may not use "
                    "the network; run 'funsuite setup --tools phibase' with network access"
                )
            if progress:
                progress(f"NCBI Protein: {len(batch)} accession(s) from {batch[0]}")
            try:
                response = client.fetch_proteins(request)
            except NuccoreError as exc:
                raise ProteinFetchError(f"NCBI Protein could not be asked for {len(batch)} accession(s) from {batch[0]}: {exc}. Run setup again to resume.") from exc
            cache.put(response)
            result.requests += 1
        records = parse_protein_fasta(response)
        if response.http_status == STATUS_NOT_FOUND:
            for asked in batch:
                result.failed[asked] = f"NCBI Protein could not retrieve {asked} (HTTP 400: Failed to retrieve sequence)"
            continue
        used: set[str] = set()
        failed: dict[str, str] = {}
        for asked in batch:
            accession, why = _match(asked, records)
            if accession is None:
                failed[asked] = why or f"NCBI Protein returned no record for {asked}"
                continue
            used.add(accession)
            description, sequence = records[accession]
            result.found[asked] = NcbiProtein(asked, accession, sequence, description)
        unmatched = {accession: description for accession, (description, _sequence) in records.items() if accession not in used}
        result.unmatched.update(unmatched)
        if unmatched:
            extra = ", ".join(sorted(unmatched)[:5])
            failed = {asked: f"{why}; its answer also held a record of another accession ({extra}), which is not taken for it" for asked, why in failed.items()}
        result.failed.update(failed)
    return result


__all__ = [
    "BATCH_SIZE",
    "NcbiProtein",
    "NcbiProteinClient",
    "PROTEIN_ACCESSION",
    "ProteinCache",
    "ProteinFetchError",
    "ProteinRequest",
    "ProteinResolution",
    "ProteinResponse",
    "client_from_environment",
    "not_found",
    "parse_protein_fasta",
    "resolve_proteins",
]
