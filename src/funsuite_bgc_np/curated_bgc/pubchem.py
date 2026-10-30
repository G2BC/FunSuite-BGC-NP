"""PubChem PUG-REST at setup time: names and CIDs to structures, every raw response kept (T597; board decision 68, D-C4).

``funsuite setup --tools curated_bgc`` asks PubChem for the structure of a compound NAME (``compound/name/<name>/property/...``) and
for the structure behind a CID that MIBiG records (``compound/cid/<cid>/property/...``). **Nothing here runs outside setup**: a run
reads the tables built from the answers, never the network.

* **Politeness.** PUG-REST asks for no more than five requests a second (and 400 a minute) from a program: requests start at least
  :data:`MIN_INTERVAL_S` seconds apart (0.2 s is five a second, 300 a minute), a busy server (HTTP 503, 429, 504) is retried a few
  times with a growing wait, and the ``User-Agent`` names the software (https://pubchem.ncbi.nlm.nih.gov/docs/programmatic-access,
  https://pubchem.ncbi.nlm.nih.gov/docs/pug-rest#section=Request-Volume-Limitations).
* **Every raw response is kept.** One file per request in ``<asset root>/cache/pubchem/`` (:class:`PubchemCache`): the request (kind,
  query, URL, the property names asked for), the HTTP status, the retrieval date (the server's ``Date`` header) and the body exactly
  as received. PubChem has no release number, so those files ARE the record of the data used: a rebuild reads them and opens no
  connection, so the tables it writes are byte for byte the same. A file that is there is never fetched again (an interrupted setup
  resumes where it stopped); an answer that is a definite no (HTTP 404, ``PUGREST.NotFound``) is kept too, so the same name is not
  asked again.
* **What is asked for.** The properties :data:`PROPERTIES` (``InChIKey``, ``SMILES``, ``MolecularFormula``): the structure as
  PubChem holds it. The molecular formula, the monoisotopic mass and the InChIKey the tables carry are computed by RDKit from the
  SMILES, never by hand; PubChem's own are kept for comparison.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

PUG_REST = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
USER_AGENT = "FunSuite-BGC-NP"
#: The property names asked for, in the order PUG-REST is given them (they are in every request URL and every cache file).
PROPERTIES: tuple[str, ...] = ("InChIKey", "SMILES", "MolecularFormula")
#: PubChem's ceiling is five requests a second: requests start at least this far apart.
MIN_INTERVAL_S = 0.2
#: The statuses worth another attempt (PUG-REST answers 503 ``PUGREST.ServerBusy`` and 504 ``PUGREST.Timeout`` when it is loaded, 429 above its rate).
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
CACHE_SUBDIR = Path("cache") / "pubchem"
KIND_NAME = "name"
KIND_CID = "cid"


class PubchemError(RuntimeError):
    """PubChem could not be asked, or answered something this package does not understand."""


@dataclass(frozen=True)
class PubchemRequest:
    """One question to PubChem: a compound name or a CID."""

    kind: str
    query: str

    def __post_init__(self) -> None:
        if self.kind not in (KIND_NAME, KIND_CID):
            raise ValueError(f"unknown PubChem request kind {self.kind!r}")

    def url(self) -> str:
        quoted = urllib.parse.quote(self.query, safe="")
        return f"{PUG_REST}/compound/{self.kind}/{quoted}/property/{','.join(PROPERTIES)}/JSON"

    def filename(self) -> str:
        if self.kind == KIND_CID:
            return f"cid-{self.query}.json"
        return f"name-{hashlib.sha256(self.query.encode('utf-8')).hexdigest()}.json"


@dataclass(frozen=True)
class PubchemResponse:
    """A recorded answer: what was asked, the HTTP status, the retrieval date and the body as received."""

    request: PubchemRequest
    http_status: int
    retrieved: str
    body: str

    @property
    def found(self) -> bool:
        return self.http_status == 200

    @property
    def fault_code(self) -> str | None:
        """``PUGREST.NotFound`` and the like, for a status that is not 200."""
        if self.found:
            return None
        try:
            return json.loads(self.body)["Fault"]["Code"]
        except (ValueError, KeyError, TypeError):
            return None

    def properties(self) -> list[dict[str, Any]]:
        """The ``PropertyTable`` rows of a 200 answer, each with ``CID``, ``SMILES``, ``InChIKey`` and ``MolecularFormula``; empty for any other answer."""
        if not self.found:
            return []
        try:
            rows = json.loads(self.body)["PropertyTable"]["Properties"]
        except (ValueError, KeyError, TypeError) as exc:
            raise PubchemError(f"{self.request.url()}: the answer is not a PUG-REST property table ({exc})") from exc
        return [dict(row) for row in rows]

    def record(self) -> dict[str, Any]:
        return {
            "kind": self.request.kind,
            "query": self.request.query,
            "url": self.request.url(),
            "properties": list(PROPERTIES),
            "http_status": self.http_status,
            "retrieved": self.retrieved,
            "body": self.body,
        }

    @classmethod
    def from_record(cls, record: Mapping[str, Any]) -> PubchemResponse:
        return cls(PubchemRequest(record["kind"], record["query"]), int(record["http_status"]), record["retrieved"], record["body"])


def dump_record(response: PubchemResponse) -> str:
    """The text of a cache file: sorted keys, so the same answer is the same bytes."""
    return json.dumps(response.record(), sort_keys=True, ensure_ascii=False, indent=1) + "\n"


class PubchemCache:
    """The raw responses in a directory (``<asset root>/cache/pubchem/``), one file per request."""

    def __init__(self, directory: Path) -> None:
        self.directory = Path(directory)

    def path(self, request: PubchemRequest) -> Path:
        return self.directory / request.filename()

    def get(self, request: PubchemRequest) -> PubchemResponse | None:
        path = self.path(request)
        if not path.is_file():
            return None
        try:
            response = PubchemResponse.from_record(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError) as exc:
            raise PubchemError(f"{path} is not a recorded PubChem response ({exc}); delete it and run setup again") from exc
        if response.request != request:
            raise PubchemError(f"{path} records another request ({response.request.kind} {response.request.query!r}) than the one it is named for")
        return response

    def put(self, response: PubchemResponse) -> Path:
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.path(response.request)
        part = path.with_name(f".{path.name}.part")
        part.write_text(dump_record(response), encoding="utf-8")
        os.replace(part, path)
        return path

    def responses(self) -> list[PubchemResponse]:
        """Every recorded response, by file name (a fixed order)."""
        if not self.directory.is_dir():
            return []
        return [self.get_file(path) for path in sorted(self.directory.glob("*.json"))]

    def get_file(self, path: Path) -> PubchemResponse:
        try:
            return PubchemResponse.from_record(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError) as exc:
            raise PubchemError(f"{path} is not a recorded PubChem response ({exc})") from exc


@dataclass
class Retrieval:
    """What a fetch pass did: the requests it sent and the ones the cache already held."""

    sent: int = 0
    cached: int = 0
    failed: list[str] = field(default_factory=list)


class PubchemClient:
    """GET of PUG-REST property tables, politely. ``opener``, ``sleep`` and ``monotonic`` are the seams of the unit tests; the
    default opener is :func:`urllib.request.urlopen`."""

    def __init__(
        self,
        *,
        opener: Callable[..., Any] = urllib.request.urlopen,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        min_interval_s: float = MIN_INTERVAL_S,
        timeout_s: float = 60.0,
        attempts: int = 5,
    ) -> None:
        self._opener = opener
        self._sleep = sleep
        self._monotonic = monotonic
        self._now = now
        self.min_interval_s = min_interval_s
        self.timeout_s = timeout_s
        self.attempts = max(1, attempts)
        self._last_start: float | None = None
        self._turn = threading.Lock()
        self.requests = 0

    def _wait_for_turn(self) -> None:
        """Requests start at least ``min_interval_s`` apart whatever the number of threads asking (the lock hands out the turns)."""
        with self._turn:
            if self._last_start is not None:
                remaining = self.min_interval_s - (self._monotonic() - self._last_start)
                if remaining > 0:
                    self._sleep(remaining)
            self._last_start = self._monotonic()
            self.requests += 1

    def _retrieved(self, headers: Any) -> str:
        """The day the server says it answered (its ``Date`` header, UTC), else today's."""
        stamp = headers.get("Date") if headers is not None else None
        try:
            if stamp:
                return parsedate_to_datetime(stamp).astimezone(timezone.utc).date().isoformat()
        except (TypeError, ValueError):
            pass
        return self._now().date().isoformat()

    def fetch(self, request: PubchemRequest) -> PubchemResponse:
        """The answer to ``request``: a 200 or a definite 404 as recorded; a 400 too (a name PUG-REST refuses is a recorded answer); a busy
        server is retried and then an error."""
        url = request.url()
        last: Exception | None = None
        for attempt in range(1, self.attempts + 1):
            self._wait_for_turn()
            http = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            try:
                with self._opener(http, timeout=self.timeout_s) as response:
                    body = response.read().decode("utf-8")
                    return PubchemResponse(request, int(getattr(response, "status", 200)), self._retrieved(response.headers), body)
            except urllib.error.HTTPError as exc:
                last = exc
                if exc.code in RETRY_STATUSES:
                    pass
                elif exc.code in (400, 404):
                    return PubchemResponse(request, exc.code, self._retrieved(exc.headers), exc.read().decode("utf-8", errors="replace"))
                else:
                    raise PubchemError(f"PubChem answered {exc.code} to {url}") from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last = exc
            if attempt < self.attempts:
                self._sleep(min(2.0**attempt, 30.0))
        raise PubchemError(f"PubChem did not answer {url} after {self.attempts} attempts: {last}")


#: How many requests are in flight at once. PubChem limits the RATE (five a second), not the concurrency; the client's turn lock keeps the
#: rate whatever this is, and a few in flight hide the latency of each answer (a request takes a half to one and a half seconds).
WORKERS = 4


def retrieve(
    requests: Iterable[PubchemRequest],
    cache: PubchemCache,
    client: PubchemClient | None = None,
    progress: Callable[[int, int, int], None] | None = None,
    workers: int = WORKERS,
) -> Retrieval:
    """Make sure every request has a recorded response: the cache's, else PubChem's (at most five requests a second, a few in flight, each
    answer written as it arrives so an interrupted setup resumes). ``client`` is ``None`` for an offline rebuild: a request the cache
    lacks is then an error that says so. ``progress(done, total, sent)`` is called now and then."""
    wanted = sorted(set(requests), key=lambda request: (request.kind, request.query))
    result = Retrieval()
    missing = [request for request in wanted if cache.get(request) is None]
    result.cached = len(wanted) - len(missing)
    if missing and client is None:
        first = missing[0]
        raise PubchemError(
            f"{len(missing)} PubChem response(s) are not in {cache.directory} and this build may not use the network "
            f"(first: {first.kind} {first.query!r}); run 'funsuite setup --tools curated_bgc' with network access"
        )
    if not missing:
        return result
    assert client is not None

    def one(request: PubchemRequest) -> None:
        cache.put(client.fetch(request))

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = [pool.submit(one, request) for request in missing]
        try:
            for done, future in enumerate(as_completed(futures), start=1):
                future.result()  # the first failure stops the pass; the answers already written stay
                result.sent = done
                if progress is not None and (done % 100 == 0 or done == len(missing)):
                    progress(done, len(missing), result.sent)
        except BaseException:
            for future in futures:
                future.cancel()
            raise
    return result


def cache_digest(responses: Sequence[PubchemResponse]) -> str:
    """One sha256 over the recorded answers (request, status, date and the body's own sha256, by file name), so the manifest names the exact
    set of answers a build used."""
    digest = hashlib.sha256()
    for response in sorted(responses, key=lambda r: r.request.filename()):
        line = "\t".join(
            (response.request.filename(), str(response.http_status), response.retrieved, hashlib.sha256(response.body.encode("utf-8")).hexdigest())
        )
        digest.update(line.encode("utf-8") + b"\n")
    return digest.hexdigest()
