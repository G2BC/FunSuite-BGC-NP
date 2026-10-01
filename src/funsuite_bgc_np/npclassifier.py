"""NPClassifier REST adapter: natural-product pathway / superclass / class from a SMILES.

NPClassifier (Kim et al. 2021, *J. Nat. Prod.* 84(11): 2795-2807,
DOI 10.1021/acs.jnatprod.1c00399) is a deep-neural-network classifier that GNPS2 serves at
``https://npclassifier.gnps2.org`` (upstream source: https://github.com/mwang87/NP-Classifier,
Flask route ``/classify`` in ``app.py``; self-hostable through its ``docker-compose.yml`` after
``Classifier/models_folder/models/get_models.sh``). This module only *calls* that service. It
computes no fingerprint, loads no model and holds no ontology: every ``npclassifier_*`` value in
a FunSuite output was returned by the service, and ``None`` means the service was not called
(no SMILES, ``--skip-npclassifier``) or did not answer.

Verified against the live service and the upstream source on 2026-09-23:

* ``GET {endpoint}/classify?smiles=<url-encoded SMILES>`` answers ``200`` with the JSON body
  ``{"class_results": [...], "superclass_results": [...], "pathway_results": [...],
  "isglycoside": bool}`` (the documented API, https://ccms-ucsd.github.io/GNPSDocumentation/api/).
  The view returns ``json.dumps(...)`` as a plain Flask string, so the ``Content-Type`` is
  ``text/html; charset=utf-8`` even on success: the status and the body are checked, the
  content type is only recorded.
* An unparseable SMILES answers ``500`` with an HTML error page. The same page is served when
  the service is overloaded, so a ``500`` is retried a bounded number of times and then
  reported as a failure (the record keeps ``None``).
* The API exposes no version (the Dash page states "Version - 1.5"; the served models are
  ``NP_classifier_*_V1`` from Zenodo record 5068687): the provenance label carries the
  retrieval date instead, ``upstream:npclassifier@<YYYY-MM-DD>``.
* GNPS publishes no rate limit and no bulk-query terms (upstream README and the GNPS API
  documentation, checked 2026-09-23). The client therefore spaces requests at
  ``requests_per_second`` (default one per second), sends a SMILES once thanks to the on-disk
  cache, and identifies itself with a ``User-Agent``.

A SMILES with a wildcard (dummy) atom, which RAIChU draws for an unassigned module (T113,
decision 19), is a fragment and not a compound: it is never sent. ``classify`` refuses it with the
reason and ``classify_many`` returns it among the failures with ``withheld: true``, ``attempts: 0``
and no request counted; RDKit counts the dummy atoms (``structure_completeness``), so the check
needs RDKit, which ``check_npclassifier_health`` verifies.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import logging
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .consolidation.models import upstream_method
from .structure_completeness import split_wildcard
from .tool_assets import HOME, default_asset_root

logger = logging.getLogger("funsuite.npclassifier")

#: Public GNPS2 deployment of NPClassifier.
DEFAULT_ENDPOINT = "https://npclassifier.gnps2.org"
DEFAULT_TIMEOUT_S = 30.0
#: Total attempts per SMILES (first request + retries).
DEFAULT_MAX_RETRIES = 3
#: Self-imposed spacing between requests; GNPS publishes no limit.
DEFAULT_REQUESTS_PER_SECOND = 1.0
#: Longest back-off between two attempts on the same SMILES (seconds).
MAX_BACKOFF_S = 8.0

#: Keys of a well-formed ``/classify`` answer (upstream ``_process_full_classification``).
LIST_KEYS: tuple[str, ...] = ("pathway_results", "superclass_results", "class_results")
RESPONSE_KEYS: tuple[str, ...] = LIST_KEYS + ("isglycoside",)

#: ``(status, headers, body)`` as returned by a transport.
HttpResponse = tuple[int, dict[str, str], bytes]
Transport = Callable[[str, float], HttpResponse]


def default_cache_dir() -> Path:
    """Managed on-disk cache of service answers (shared by every sample and run): ``~/.funsuite/npclassifier/cache``
    (:func:`tool_assets.default_asset_root`, T131; ``cache_dir`` / ``--cache-dir`` name another)."""
    return default_asset_root("npclassifier", HOME) / "cache"


def _user_agent() -> str:
    try:
        from importlib.metadata import version

        pkg_version = version("funsuite-bgc-np")
    except Exception:  # noqa: BLE001  (metadata missing in a source checkout)
        pkg_version = "unknown"
    return f"funsuite-bgc-np/{pkg_version} (+https://github.com/alexandrelenz/FunSuite-BGC-NP)"


class NPClassifierError(RuntimeError):
    """The service did not return a usable classification for one SMILES."""

    def __init__(self, smiles: str, message: str, *, attempts: int = 0, status: int | None = None):
        super().__init__(message)
        self.smiles = smiles
        self.attempts = attempts
        self.status = status


class NPClassifierTransportError(NPClassifierError):
    """No HTTP answer at all (DNS, connection, TLS, timeout)."""


class NPClassifierResponseError(NPClassifierError):
    """An HTTP answer that is not a well-formed classification."""

    def __init__(self, smiles: str, message: str, *, status: int | None, retryable: bool):
        super().__init__(smiles, message, status=status)
        self.retryable = retryable


@dataclass(frozen=True)
class NPClassifierConfig:
    """Connection settings; the keys mirror ``config/config.yaml`` ``npclassifier:``."""

    endpoint: str = DEFAULT_ENDPOINT
    timeout_s: float = DEFAULT_TIMEOUT_S
    max_retries: int = DEFAULT_MAX_RETRIES
    requests_per_second: float = DEFAULT_REQUESTS_PER_SECOND
    cache_dir: Path = field(default_factory=default_cache_dir)

    def __post_init__(self) -> None:
        object.__setattr__(self, "endpoint", str(self.endpoint).strip().rstrip("/"))
        object.__setattr__(self, "cache_dir", Path(self.cache_dir).expanduser())
        if self.timeout_s <= 0:
            raise ValueError("npclassifier.timeout_s must be > 0")
        if self.max_retries < 1:
            raise ValueError("npclassifier.max_retries must be >= 1 (total attempts)")
        if self.requests_per_second < 0:
            raise ValueError("npclassifier.requests_per_second must be >= 0 (0 = no spacing)")

    @classmethod
    def from_mapping(cls, mapping: dict[str, Any] | None) -> NPClassifierConfig:
        """Build from a ``config/config.yaml`` ``npclassifier:`` section (unknown keys ignored)."""
        cfg = dict(mapping or {})
        kwargs: dict[str, Any] = {}
        if cfg.get("endpoint"):
            kwargs["endpoint"] = str(cfg["endpoint"])
        if cfg.get("timeout_s") is not None:
            kwargs["timeout_s"] = float(cfg["timeout_s"])
        if cfg.get("max_retries") is not None:
            kwargs["max_retries"] = int(cfg["max_retries"])
        if cfg.get("requests_per_second") is not None:
            kwargs["requests_per_second"] = float(cfg["requests_per_second"])
        if cfg.get("cache_dir"):
            kwargs["cache_dir"] = Path(str(cfg["cache_dir"]))
        return cls(**kwargs)

    def classify_url(self, smiles: str) -> str:
        return f"{self.endpoint}/classify?{urllib.parse.urlencode({'smiles': smiles})}"


@dataclass(frozen=True)
class NPClassifierResult:
    """One service answer. ``retrieved_at`` is when the service produced it (cache hits keep it)."""

    smiles: str
    pathway_results: tuple[str, ...]
    superclass_results: tuple[str, ...]
    class_results: tuple[str, ...]
    isglycoside: bool
    endpoint: str
    retrieved_at: str
    from_cache: bool = False

    @property
    def method(self) -> str:
        """``upstream:npclassifier@<YYYY-MM-DD>``: the API exposes no version, so the date."""
        return upstream_method("npclassifier", self.retrieved_at[:10])

    @staticmethod
    def join(values: tuple[str, ...]) -> str | None:
        """Scalar form for the ``npclassifier_*`` schema fields: ``"; "``-joined, ``None`` if empty."""
        return "; ".join(values) if values else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "smiles": self.smiles,
            "pathway_results": list(self.pathway_results),
            "superclass_results": list(self.superclass_results),
            "class_results": list(self.class_results),
            "isglycoside": self.isglycoside,
            "endpoint": self.endpoint,
            "retrieved_at": self.retrieved_at,
            "from_cache": self.from_cache,
            "method": self.method,
        }


def _is_html(text: str) -> bool:
    head = text.lstrip()[:15].lower()
    return head.startswith(("<!doctype", "<html", "<title"))


def validate_payload(data: Any) -> dict[str, Any]:
    """Return the four documented fields of a decoded answer or raise ``ValueError``.

    A missing key, a list holding non-strings or a non-boolean ``isglycoside`` are all
    reported as ``ValueError`` (the answer does not follow the documented shape).
    """
    if not isinstance(data, dict):
        raise TypeError(f"expected a JSON object, got {type(data).__name__}")
    missing = [k for k in RESPONSE_KEYS if k not in data]
    if missing:
        raise ValueError(f"answer lacks {', '.join(missing)}")
    out: dict[str, Any] = {}
    for key in LIST_KEYS:
        values = data[key]
        well_formed = isinstance(values, list) and all(isinstance(v, str) for v in values)
        if not well_formed:
            raise ValueError(f"{key} must be a list of strings, got {values!r}")
        out[key] = list(values)
    glycoside = data["isglycoside"]
    if type(glycoside) is not bool:
        raise ValueError(f"isglycoside must be a boolean, got {glycoside!r}")
    out["isglycoside"] = glycoside
    return out


def parse_classify_response(smiles: str, status: int, content_type: str, body: bytes) -> dict[str, Any]:
    """Turn an HTTP answer of ``/classify`` into the four documented fields.

    The status is checked first (a ``500`` carries an HTML page, never JSON), then the body
    must be a JSON object with ``pathway_results`` / ``superclass_results`` /
    ``class_results`` (lists of strings) and ``isglycoside`` (bool). The content type is
    reported in messages but not required to be ``application/json``: the live service
    labels its JSON ``text/html``.
    """
    text = body.decode("utf-8", errors="replace").strip()
    if status != 200:
        detail = "HTML error page" if _is_html(text) else f"body {text[:80]!r}"
        if status == 500:
            hint = " (the service could not parse the SMILES or is overloaded)"
        else:
            hint = ""
        raise NPClassifierResponseError(
            smiles,
            f"HTTP {status} from NPClassifier, {detail}{hint}",
            status=status,
            retryable=status >= 500 or status == 429,
        )
    if not text.startswith(("{", "[")):
        kind = "HTML page" if _is_html(text) else "non-JSON body"
        raise NPClassifierResponseError(
            smiles,
            f"HTTP 200 with a {kind} (Content-Type {content_type!r}): {text[:80]!r}",
            status=status,
            retryable=True,
        )
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise NPClassifierResponseError(
            smiles, f"HTTP 200 with malformed JSON: {exc}", status=status, retryable=True
        ) from exc
    try:
        return validate_payload(data)
    except (TypeError, ValueError) as exc:
        raise NPClassifierResponseError(
            smiles, f"unexpected answer shape: {exc}", status=status, retryable=False
        ) from exc


def urllib_transport(url: str, timeout_s: float) -> HttpResponse:
    """Default transport: one ``GET`` with the stdlib; HTTP errors are answers, not exceptions."""
    req = urllib.request.Request(url, headers={"User-Agent": _user_agent(), "Accept": "application/json, */*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            headers = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, headers, resp.read()
    except urllib.error.HTTPError as exc:
        headers = {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
        return exc.code, headers, exc.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise NPClassifierTransportError("", f"{type(exc).__name__}: {exc}") from exc


class NPClassifierClient:
    """One ``GET /classify`` per unique SMILES, cached on disk, retried a bounded number of times.

    ``transport``, ``sleep`` and ``clock`` are injectable so the tests never touch the network.
    """

    def __init__(
        self,
        config: NPClassifierConfig | None = None,
        *,
        transport: Transport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config or NPClassifierConfig()
        # Resolved at construction so tests can patch ``urllib_transport`` on the module.
        self._transport = transport or urllib_transport
        self._sleep = sleep
        self._clock = clock
        self._next_allowed_at = 0.0
        self.requests_sent = 0
        self.cache_hits = 0

    # ------------------------------------------------------------------ cache
    def _cache_path(self, smiles: str) -> Path:
        key = hashlib.sha256(f"{self.config.endpoint}\n{smiles}".encode()).hexdigest()
        return self.config.cache_dir / key[:2] / f"{key}.json"

    def _read_cache(self, smiles: str) -> NPClassifierResult | None:
        path = self._cache_path(smiles)
        if not path.is_file():
            return None
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            if record.get("smiles") != smiles or record.get("endpoint") != self.config.endpoint:
                return None
            payload = validate_payload(record.get("response"))
            retrieved_at = str(record["retrieved_at"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.warning("NPClassifier: ignoring unreadable cache entry %s (%s)", path, exc)
            return None
        return self._result(smiles, payload, retrieved_at, from_cache=True)

    def _write_cache(self, result: NPClassifierResult) -> None:
        path = self._cache_path(result.smiles)
        record = {
            "smiles": result.smiles,
            "endpoint": result.endpoint,
            "retrieved_at": result.retrieved_at,
            "response": {
                "pathway_results": list(result.pathway_results),
                "superclass_results": list(result.superclass_results),
                "class_results": list(result.class_results),
                "isglycoside": result.isglycoside,
            },
        }
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
            tmp.write_text(json.dumps(record, indent=2), encoding="utf-8")
            os.replace(tmp, path)  # atomic: concurrent Snakemake jobs share the cache
        except OSError as exc:
            logger.warning("NPClassifier: could not write cache entry %s (%s)", path, exc)

    def _result(
        self, smiles: str, payload: dict[str, Any], retrieved_at: str, *, from_cache: bool
    ) -> NPClassifierResult:
        return NPClassifierResult(
            smiles=smiles,
            pathway_results=tuple(payload["pathway_results"]),
            superclass_results=tuple(payload["superclass_results"]),
            class_results=tuple(payload["class_results"]),
            isglycoside=payload["isglycoside"],
            endpoint=self.config.endpoint,
            retrieved_at=retrieved_at,
            from_cache=from_cache,
        )

    # ---------------------------------------------------------------- network
    def _respect_rate(self) -> None:
        wait = self._next_allowed_at - self._clock()
        if wait > 0:
            self._sleep(wait)

    def _mark_request(self) -> None:
        rps = self.config.requests_per_second
        self._next_allowed_at = self._clock() + (1.0 / rps if rps > 0 else 0.0)
        self.requests_sent += 1

    def _fetch(self, smiles: str) -> NPClassifierResult:
        """Bounded attempts: transport errors, 5xx, 429 and non-JSON 200 bodies are retried.

        Raises ``NPClassifierTransportError`` when no attempt got an HTTP answer at all (the
        endpoint is unreachable), ``NPClassifierError`` otherwise.
        """
        url = self.config.classify_url(smiles)
        last_error: NPClassifierError | None = None
        transport_only = True
        for attempt in range(1, self.config.max_retries + 1):
            self._respect_rate()
            try:
                self._mark_request()
                status, headers, body = self._transport(url, self.config.timeout_s)
                payload = parse_classify_response(smiles, status, headers.get("content-type", ""), body)
            except NPClassifierTransportError as exc:
                last_error = NPClassifierTransportError(smiles, str(exc), attempts=attempt)
            except NPClassifierResponseError as exc:
                transport_only = False
                exc.attempts = attempt
                last_error = exc
                if not exc.retryable:
                    break
            else:
                retrieved_at = datetime.now(timezone.utc).isoformat()
                return self._result(smiles, payload, retrieved_at, from_cache=False)
            if attempt < self.config.max_retries:
                backoff = min(2.0 ** (attempt - 1), MAX_BACKOFF_S)
                logger.warning(
                    "NPClassifier attempt %d/%d failed for %s (%s); retrying in %.0fs",
                    attempt, self.config.max_retries, smiles, last_error, backoff,
                )
                self._sleep(backoff)
        assert last_error is not None
        error_cls = NPClassifierTransportError if transport_only else NPClassifierError
        raise error_cls(
            smiles,
            f"NPClassifier gave no usable answer after {last_error.attempts} attempt(s): {last_error}",
            attempts=last_error.attempts,
            status=last_error.status,
        )

    # ----------------------------------------------------------------- public
    def classify(self, smiles: str) -> NPClassifierResult:
        """Classification of one SMILES (cache first). Raises ``NPClassifierError`` on failure."""
        smiles = smiles.strip()
        if not smiles:
            raise NPClassifierError(smiles, "empty SMILES")
        _, fragments = split_wildcard([smiles])
        if fragments:
            raise NPClassifierError(smiles, f"{fragments[smiles]}; nothing was sent to NPClassifier")
        cached = self._read_cache(smiles)
        if cached is not None:
            self.cache_hits += 1
            return cached
        result = self._fetch(smiles)
        self._write_cache(result)
        return result

    def classify_many(
        self, smiles_iterable: Iterable[str]
    ) -> tuple[dict[str, NPClassifierResult], list[dict[str, Any]]]:
        """Classify each *unique* SMILES once; failures are returned, never raised.

        Returns ``({smiles: result}, [{"stage": "npclassifier", "smiles", "message",
        "attempts", "http_status"}])``. A SMILES that failed is absent from the mapping.
        Once a SMILES fails without any HTTP answer (the endpoint is unreachable), the
        remaining uncached SMILES of this call are not attempted and are reported with
        ``attempts: 0``; cached answers are still served. A SMILES with a wildcard atom (T113) is
        never sent, not even looked up in the cache: it is reported first, with the reason as its
        message, ``withheld: true`` and ``attempts: 0``.
        """
        results: dict[str, NPClassifierResult] = {}
        failures: list[dict[str, Any]] = []
        unreachable: str | None = None
        whole, fragments = split_wildcard(unique_smiles(smiles_iterable))
        for smiles, reason in fragments.items():
            logger.warning("NPClassifier: %s: %s; not sent", smiles, reason)
            failures.append(
                {
                    "stage": "npclassifier",
                    "smiles": smiles,
                    "message": f"{reason}; nothing was sent to NPClassifier",
                    "attempts": 0,
                    "http_status": None,
                    "withheld": True,
                }
            )
        for smiles in whole:
            if unreachable is not None:
                cached = self._read_cache(smiles)
                if cached is not None:
                    self.cache_hits += 1
                    results[smiles] = cached
                    continue
                failures.append(
                    {
                        "stage": "npclassifier",
                        "smiles": smiles,
                        "message": f"not attempted: {self.config.endpoint} is unreachable ({unreachable})",
                        "attempts": 0,
                        "http_status": None,
                    }
                )
                continue
            try:
                results[smiles] = self.classify(smiles)
            except NPClassifierError as exc:
                if isinstance(exc, NPClassifierTransportError):
                    unreachable = str(exc)
                    logger.warning(
                        "NPClassifier: %s is unreachable; the remaining uncached SMILES of this "
                        "run are not attempted (%s)",
                        self.config.endpoint, exc,
                    )
                else:
                    logger.warning("NPClassifier: %s: %s", smiles, exc)
                failures.append(
                    {
                        "stage": "npclassifier",
                        "smiles": smiles,
                        "message": str(exc),
                        "attempts": exc.attempts,
                        "http_status": exc.status,
                    }
                )
        return results, failures


def unique_smiles(values: Iterable[Any]) -> list[str]:
    """Non-empty SMILES strings in first-seen order, each once."""
    seen: set[str] = set()
    out: list[str] = []
    for value in values:
        if not isinstance(value, str):
            continue
        smiles = value.strip()
        if smiles and smiles not in seen:
            seen.add(smiles)
            out.append(smiles)
    return out


def smiles_from_input(path: Path) -> list[str]:
    """Unique SMILES from a FunSuite JSON report or a text file (one SMILES per line).

    JSON: ``predictions[].predicted_structure_smiles`` (Step 2 report),
    ``bgcs[].structure_prediction.predicted_structure_smiles`` (Step 1 report with structures)
    or ``classifications[].predicted_structure_smiles`` (Step 3 report). Text: the first
    whitespace-separated token of each non-empty, non-``#`` line.
    """
    path = Path(path)
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        records: list[Any]
        if isinstance(data, dict) and isinstance(data.get("predictions"), list):
            records = data["predictions"]
            values = [r.get("predicted_structure_smiles") for r in records if isinstance(r, dict)]
        elif isinstance(data, dict) and isinstance(data.get("bgcs"), list):
            values = [
                (b.get("structure_prediction") or {}).get("predicted_structure_smiles")
                for b in data["bgcs"]
                if isinstance(b, dict)
            ]
        elif isinstance(data, dict) and isinstance(data.get("classifications"), list):
            values = [
                c.get("predicted_structure_smiles") for c in data["classifications"] if isinstance(c, dict)
            ]
        else:
            raise ValueError(
                f"{path}: expected a Step 2 (predictions), Step 1 (bgcs) or Step 3 (classifications) report"
            )
        return unique_smiles(values)
    values = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#"):
                values.append(line.split()[0])
    return unique_smiles(values)


def run_npclassifier(smiles_list: Iterable[str], client: NPClassifierClient) -> dict[str, Any]:
    """Standalone ``funsuite npclassifier`` payload: one entry per unique SMILES plus failures."""
    results, failures = client.classify_many(smiles_list)
    return {
        "tool": "npclassifier",
        "endpoint": client.config.endpoint,
        "results": [r.to_dict() for r in results.values()],
        "failures": failures,
        "requests_sent": client.requests_sent,
        "cache_hits": client.cache_hits,
    }


def check_npclassifier_health(config: NPClassifierConfig | None = None) -> dict[str, Any]:
    """Readiness of the REST adapter without touching the network.

    NPClassifier installs nothing locally: the check verifies that the endpoint is an
    ``http(s)`` URL with a host and that the cache directory (or its nearest existing parent)
    is writable. Reachability is only known at run time, where a failed call leaves the
    ``npclassifier_*`` fields ``null`` with the reason in ``metadata.npclassifier_warnings``.
    """
    status: dict[str, Any] = {
        "name": "npclassifier",
        "ready": True,
        "binaries": {},
        "packages": {},
        "assets": {},
        "errors": [],
    }
    rdkit_present = importlib.util.find_spec("rdkit") is not None
    status["packages"]["rdkit"] = rdkit_present
    if not rdkit_present:
        status["ready"] = False
        status["errors"].append(
            "Missing Python package: rdkit (a SMILES with a wildcard atom is withheld from "
            "NPClassifier, and RDKit counts the atoms). It is installed when the environment is "
            "created from environment.yml (conda-forge rdkit) or workflow/envs/bgc_mac_map.yaml "
            "(Step 3 rule); nothing is pip-installed at run time."
        )
    try:
        cfg = config or NPClassifierConfig()
    except ValueError as exc:
        status["ready"] = False
        status["errors"].append(f"Invalid npclassifier configuration: {exc}")
        return status
    parsed = urllib.parse.urlparse(cfg.endpoint)
    endpoint_ok = parsed.scheme in ("http", "https") and bool(parsed.netloc)
    status["assets"]["endpoint"] = endpoint_ok
    if not endpoint_ok:
        status["ready"] = False
        status["errors"].append(
            f"npclassifier.endpoint must be an http(s) URL with a host, got {cfg.endpoint!r} "
            f"(default {DEFAULT_ENDPOINT})."
        )
    probe = cfg.cache_dir
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    cache_ok = probe.is_dir() and os.access(probe, os.W_OK)
    status["assets"]["cache_dir"] = cache_ok
    if not cache_ok:
        status["ready"] = False
        status["errors"].append(
            f"NPClassifier cache directory {cfg.cache_dir} is not writable (nearest existing "
            f"parent: {probe}); set npclassifier.cache_dir / --npclassifier-cache-dir to a "
            "writable location."
        )
    return status
