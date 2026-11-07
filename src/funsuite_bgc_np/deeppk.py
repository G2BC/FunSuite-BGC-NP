"""Deep-PK REST adapter: pharmacokinetic and toxicity predictions per SMILES (Bioactivity & Properties, T91).

Deep-PK (Myung, de Sá & Ascher 2024, *Nucleic Acids Res.* 52(W1): W469-W475,
DOI 10.1093/nar/gkae254) predicts 73 endpoints, 64 ADMET and 9 general properties, with graph
neural networks and graph-based signatures. The University of Queensland serves it at
https://biosig.lab.uq.edu.au/deeppk/ ("This website is free for all users"); no code or model
weights are published, so it can only be called. This module computes no descriptor and loads no
model: every value it returns was produced by the service, and a molecule the service did not
predict has no Deep-PK record, never a filled-in one. Sending a SMILES here sends it to that
server, which keeps submitted molecules for 7 days (privacy page, policy of 2024-02-14).

Verified on 2026-09-28 against the API documentation (https://biosig.lab.uq.edu.au/deeppk/api_docs),
the two upstream sample scripts (Bitbucket snippet ``ascherslab/Bz6e4b``: ``deeppk_api_post.py``,
``deeppk_api_get.py``) and live calls (fixtures in ``tests/fixtures/deeppk/``):

* Submission: ``POST {endpoint}`` as ``multipart/form-data`` with ``smiles`` (one SMILES) or
  ``smiles_file`` (a file whose first line is the header ``SMILES``, then one SMILES per line)
  and ``pred_type``. The service accepts only the lower-case values ``absorption``,
  ``distribution``, ``excretion``, ``metabolism``, ``toxicity`` and ``admet``: the documented
  ``ADMET`` answers ``400 {"message": {"pred_type": "Choose a prediction type among [...]"}}``.
  ``admet`` returns all 73 endpoints (Absorption 8, Distribution 5, Metabolism 13, Excretion 3,
  Toxicity 35, General Properties 9). The answer is ``200 {"job_id": "admet_<timestamp>"}``,
  or ``200 {"ERROR": "No valid molecules were provided. Or your input is not in the requested
  format"}`` when the input holds no molecule the service accepts (checked with one invalid
  SMILES).
* Polling: ``GET {endpoint}`` with the *form-encoded body* ``job_id=<id>`` (what the upstream
  script's ``requests.get(URL, data=params)`` sends). A query string (``?job_id=``) and an
  unknown job id both answer ``500 {"message": "Internal Server Error"}``. A queued or running
  job answers ``200 {"status": "running"}``; a failed job ``200 {"status": "ERROR while
  running!"}``. A finished job answers ``200`` with a JSON *string* that itself holds a JSON
  object: one record per molecule keyed ``"0"``, ``"1"``, ... in submission order. Each record
  echoes the submitted ``SMILES`` verbatim (not canonicalised) and has, per endpoint,
  ``[<Category>/<Endpoint>] Predictions`` (a number or a label), ``... Probability`` (only for
  classification endpoints) and ``... Interpretation`` (free text, sometimes with HTML line
  breaks, ``"None"`` when there is none). The API returns **no unit, no model task and no
  version**: the task recorded here is ``classification`` when the service returned a
  probability for the endpoint and ``regression`` otherwise (its documented example marks
  regression endpoints with the probability ``"-"``); units are only those the endpoint name or
  the interpretation state (e.g. ``Caco-2 (logPaap)``, see the Theory page); the provenance label
  carries the retrieval date, ``upstream:deep-pk@<YYYY-MM-DD>``.
* One invalid SMILES in a ``smiles_file`` makes the whole job end with ``ERROR while
  running!`` (after 3-3.5 minutes). The client therefore submits the unique SMILES of a
  run as one job and, only when that job fails, re-submits them one at a time so that the
  molecules the service cannot process are named, each as a per-molecule failure.
* Timing seen: 66-75 s for one molecule and 111 s for two, from submission to answer.
  The service publishes no rate limit or batch limit for the API; the web form accepts "up to
  2,000 molecules", which is the chunk size used here. Requests are sequential, polls are
  ``poll_interval_s`` apart (default 30 s) and two submissions at least ``SUBMIT_SPACING_S``.

Answers are cached on disk per canonical SMILES (RDKit; two spellings of aspirin gave identical
answers for all 73 endpoints), ``pred_type`` and endpoint. The same key decides what is sent (T119):
the spellings of one molecule in a run are submitted once, as their first-seen spelling, and the
answer is given to every spelling (``smiles`` the one asked about, ``submitted_smiles`` the one
sent); a failure of that molecule is recorded under every spelling. A service that cannot be
reached, an HTTP error that persists after the retries, a job that outlives ``job_timeout_s`` or an answer
that does not follow the shape above raise :class:`DeepPKError` subclasses from :meth:`DeepPKClient.predict_many`.
``funsuite deeppk``, whose only work is Deep-PK, lets them stop the command. Bioactivity & Properties asks
``predict_many`` to record them instead (``record_service_errors=True``, T433, decision 53): every molecule
that got no answer is a failure with the error's message, ``DeepPKClient.service_error`` holds it, and the
step still writes its report with the PIKAChU and ADMET-AI values, as Chemical Classification does when
ClassyFire cannot answer.

A SMILES with a wildcard (dummy) atom, which RAIChU draws for an unassigned module (T113,
decision 19), is a fragment and not a compound: it is never sent to the server, not even as part of
a job. :meth:`DeepPKClient.predict_many` reports it among the failures with ``withheld: true`` and
the reason ``incomplete structure: ...`` before any cache read, job or request.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .consolidation.models import upstream_method
from .npclassifier import unique_smiles
from .step_status import rest_response
from .structure_completeness import split_wildcard
from .tool_assets import HOME, default_asset_root

#: A child of Bioactivity & Properties' logger (T119): its records (the job id of a submission, a retry, a withheld
#: SMILES) reach the terminal and the log file ``funsuite.bioactivity_properties`` writes, which a logger of its own
#: name without a handler never did. ``funsuite deeppk`` alone configures no handler: its answer
#: lists each molecule's job id.
logger = logging.getLogger("funsuite.bioactivity_properties.deeppk")

#: Public Deep-PK API (job submission and polling share this URL).
DEFAULT_ENDPOINT = "https://biosig.lab.uq.edu.au/deeppk/api/predict"
#: The ``pred_type`` values the live service accepts (its own 400 answer, 2026-09-28).
PRED_TYPES: tuple[str, ...] = ("absorption", "distribution", "excretion", "metabolism", "toxicity", "admet")
#: ``admet`` returns all 73 endpoints, general properties included.
DEFAULT_PRED_TYPE = "admet"
#: Per-HTTP-request timeout (seconds).
DEFAULT_TIMEOUT_S = 60.0
#: Attempts per HTTP request (first request + retries) on a transport error, 5xx or 429.
DEFAULT_MAX_RETRIES = 3
DEFAULT_POLL_INTERVAL_S = 30.0
#: Deadline of one job, from submission to answer (seconds).
DEFAULT_JOB_TIMEOUT_S = 1800.0
#: The web form's stated limit ("up to 2,000 molecules"); the API documents none.
MAX_MOLECULES_PER_JOB = 2000
#: Minimum spacing between two job submissions (seconds).
SUBMIT_SPACING_S = 5.0
MAX_BACKOFF_S = 30.0
SMILES_FILE_HEADER = "SMILES"
RUNNING_STATUS = "running"
TOOL_LABEL = "deep-pk"

#: ``[<Category>/<Endpoint>] <field>`` keys of a molecule record.
ENDPOINT_KEY_RE = re.compile(r"^\[(?P<category>[^/\]]+)/(?P<name>[^\]]+)\] (?P<field>Predictions|Probability|Interpretation)$")
#: The documented example's "no probability" marker for regression endpoints.
NO_PROBABILITY = "-"

#: ``(status, headers, body)`` as returned by a transport.
HttpResponse = tuple[int, dict[str, str], bytes]
#: ``transport(method, url, body, headers, timeout_s)``.
Transport = Callable[[str, str, bytes, dict[str, str], float], HttpResponse]


def default_cache_dir() -> Path:
    """Managed on-disk cache of service answers (shared by every sample and run): ``~/.funsuite/deeppk/cache``
    (:func:`tool_assets.default_asset_root`, T131; ``cache_dir`` / ``--cache-dir`` name another)."""
    return default_asset_root("deeppk", HOME) / "cache"


def _user_agent() -> str:
    try:
        from importlib.metadata import version

        pkg_version = version("funsuite-bgc-np")
    except Exception:  # noqa: BLE001  (metadata missing in a source checkout)
        pkg_version = "unknown"
    return f"funsuite-bgc-np/{pkg_version} (+https://github.com/alexandrelenz/FunSuite-BGC-NP)"


# ------------------------------------------------------------------------------ errors


class DeepPKError(RuntimeError):
    """Base class: Deep-PK gave no usable answer."""


class DeepPKUnavailableError(DeepPKError):
    """The service could not be reached, kept failing, or a job outlived its deadline."""


class DeepPKResponseError(DeepPKError):
    """An answer that does not follow the verified API shape (the adapter needs updating)."""

    def __init__(self, message: str, *, status: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.status = status
        self.retryable = retryable


class DeepPKJobError(DeepPKError):
    """The service refused the input or the job ended in error; carries the service's words."""

    def __init__(self, message: str, *, job_id: str | None = None):
        super().__init__(message)
        self.job_id = job_id


# ------------------------------------------------------------------------------ config


@dataclass(frozen=True)
class DeepPKConfig:
    """Connection settings; the keys mirror ``config/config.yaml`` ``deeppk:``."""

    endpoint: str = DEFAULT_ENDPOINT
    pred_type: str = DEFAULT_PRED_TYPE
    timeout_s: float = DEFAULT_TIMEOUT_S
    max_retries: int = DEFAULT_MAX_RETRIES
    poll_interval_s: float = DEFAULT_POLL_INTERVAL_S
    job_timeout_s: float = DEFAULT_JOB_TIMEOUT_S
    cache_dir: Path = field(default_factory=default_cache_dir)

    def __post_init__(self) -> None:
        object.__setattr__(self, "endpoint", str(self.endpoint).strip())
        object.__setattr__(self, "pred_type", str(self.pred_type).strip().lower())
        object.__setattr__(self, "cache_dir", Path(self.cache_dir).expanduser())
        if self.pred_type not in PRED_TYPES:
            raise ValueError(f"deeppk.pred_type must be one of {', '.join(PRED_TYPES)}, got {self.pred_type!r}")
        if self.timeout_s <= 0:
            raise ValueError("deeppk.timeout_s must be > 0")
        if self.max_retries < 1:
            raise ValueError("deeppk.max_retries must be >= 1 (total attempts)")
        if self.poll_interval_s <= 0:
            raise ValueError("deeppk.poll_interval_s must be > 0")
        if self.job_timeout_s <= 0:
            raise ValueError("deeppk.job_timeout_s must be > 0")

    @classmethod
    def from_mapping(cls, mapping: dict[str, Any] | None) -> DeepPKConfig:
        """Build from a ``config/config.yaml`` ``deeppk:`` section (another key is ignored here; the workflow refuses
        it when it is parsed, T367)."""
        cfg = dict(mapping or {})
        kwargs: dict[str, Any] = {}
        for key in ("endpoint", "pred_type"):
            if cfg.get(key):
                kwargs[key] = str(cfg[key])
        for key in ("timeout_s", "poll_interval_s", "job_timeout_s"):
            if cfg.get(key) is not None:
                kwargs[key] = float(cfg[key])
        if cfg.get("max_retries") is not None:
            kwargs["max_retries"] = int(cfg["max_retries"])
        if cfg.get("cache_dir"):
            kwargs["cache_dir"] = Path(str(cfg["cache_dir"]))
        return cls(**kwargs)


# ------------------------------------------------------------------------------ records


@dataclass(frozen=True)
class DeepPKEndpoint:
    """One endpoint of one molecule, as the service returned it."""

    category: str
    name: str
    task: str  # "classification" (a probability was returned) or "regression"
    prediction: float | str
    probability: float | None
    interpretation: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "name": self.name,
            "task": self.task,
            "prediction": self.prediction,
            "probability": self.probability,
            "interpretation": self.interpretation,
        }


@dataclass(frozen=True)
class DeepPKResult:
    """Deep-PK's answer for one SMILES.

    ``smiles`` is the SMILES asked for; ``submitted_smiles`` the one the service predicted (the
    same, except for a cache hit recorded under another spelling of the same molecule).
    ``retrieved_at`` is when the service produced the answer (cache hits keep it).
    """

    smiles: str
    submitted_smiles: str
    endpoints: tuple[DeepPKEndpoint, ...]
    pred_type: str
    endpoint_url: str
    job_id: str
    retrieved_at: str
    from_cache: bool = False
    #: The provenance of the answer (T452, a ``RestResponse``): ``reproducible`` false, the host, the HTTP status, the SHA-256 of the final poll's
    #: response body as received (shared by the molecules of one job), its size and the ``Server`` header. Deep-PK states no version.
    response: dict[str, Any] | None = None

    @property
    def method(self) -> str:
        """``upstream:deep-pk@<YYYY-MM-DD>``: the API exposes no version, so the retrieval date."""
        return upstream_method(TOOL_LABEL, self.retrieved_at[:10])

    def profile(self) -> dict[str, Any]:
        """The ``BioactivityProperties.deeppk`` block (``DeepPKProfile`` in the data contract)."""
        return {
            "method": self.method,
            "submitted_smiles": self.submitted_smiles,
            "pred_type": self.pred_type,
            "job_id": self.job_id,
            "retrieved_at": self.retrieved_at,
            "endpoints": [e.to_dict() for e in self.endpoints],
            "response": self.response,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "smiles": self.smiles,
            "endpoint_url": self.endpoint_url,
            "from_cache": self.from_cache,
            **self.profile(),
        }


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def parse_molecule_record(record: Any) -> tuple[str, tuple[DeepPKEndpoint, ...]]:
    """``(echoed SMILES, endpoints)`` of one molecule record, or ``DeepPKResponseError``.

    Every key besides ``SMILES`` must be ``[<Category>/<Endpoint>] Predictions|Probability|
    Interpretation``; every endpoint needs a prediction (a number or a label); a probability is a
    number (or the documented ``"-"``, read as none); an interpretation is text.
    """
    if not isinstance(record, dict):
        raise DeepPKResponseError(f"molecule record is a {type(record).__name__}, not an object")
    smiles = record.get("SMILES")
    if not isinstance(smiles, str) or not smiles.strip():
        raise DeepPKResponseError("molecule record lacks its SMILES")
    fields: dict[tuple[str, str], dict[str, Any]] = {}
    for key, value in record.items():
        if key == "SMILES":
            continue
        match = ENDPOINT_KEY_RE.match(key)
        if match is None:
            raise DeepPKResponseError(f"unexpected key {key!r} in the record of {smiles!r}")
        fields.setdefault((match["category"], match["name"]), {})[match["field"]] = value
    if not fields:
        raise DeepPKResponseError(f"the record of {smiles!r} holds no endpoint")
    endpoints: list[DeepPKEndpoint] = []
    for (category, name), parts in fields.items():
        where = f"{smiles!r} [{category}/{name}]"
        if "Predictions" not in parts:
            raise DeepPKResponseError(f"{where} has no prediction")
        prediction = parts["Predictions"]
        if not (_is_number(prediction) or isinstance(prediction, str)):
            raise DeepPKResponseError(f"{where} prediction is {prediction!r}")
        probability = parts.get("Probability")
        if probability == NO_PROBABILITY:
            probability = None
        if probability is not None and not _is_number(probability):
            raise DeepPKResponseError(f"{where} probability is {probability!r}")
        interpretation = parts.get("Interpretation")
        if interpretation is not None and not isinstance(interpretation, str):
            raise DeepPKResponseError(f"{where} interpretation is {interpretation!r}")
        endpoints.append(
            DeepPKEndpoint(
                category=category,
                name=name,
                task="classification" if probability is not None else "regression",
                prediction=float(prediction) if _is_number(prediction) else prediction,
                probability=float(probability) if probability is not None else None,
                interpretation=interpretation,
            )
        )
    return smiles, tuple(endpoints)


def _decode_json(status: int, body: bytes, what: str) -> Any:
    text = body.decode("utf-8", errors="replace").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise DeepPKResponseError(
            f"HTTP {status} to the {what} is not JSON: {text[:120]!r}",
            status=status,
            retryable=status >= 500 or status == 429,
        ) from exc


def _raise_for_http_status(status: int, data: Any, what: str) -> None:
    if status == 200:
        return
    detail = data.get("message") if isinstance(data, dict) and "message" in data else data
    raise DeepPKResponseError(
        f"HTTP {status} to the {what}: {detail!r}",
        status=status,
        retryable=status >= 500 or status == 429,
    )


def parse_submit_response(status: int, body: bytes) -> str:
    """The ``job_id`` of a submission answer.

    ``{"ERROR": ...}`` (input refused) raises :class:`DeepPKJobError`; any other non-200 or
    unexpected body raises :class:`DeepPKResponseError` (5xx and 429 marked retryable).
    """
    data = _decode_json(status, body, "submission")
    _raise_for_http_status(status, data, "submission")
    if isinstance(data, dict) and isinstance(data.get("job_id"), str) and data["job_id"].strip():
        return data["job_id"].strip()
    if isinstance(data, dict) and "ERROR" in data:
        raise DeepPKJobError(f"Deep-PK refused the input: {data['ERROR']}")
    raise DeepPKResponseError(f"submission answer has no job_id: {data!r}"[:300], status=status)


def parse_poll_response(status: int, body: bytes, job_id: str) -> dict[str, Any] | None:
    """``None`` while the job runs, else the molecule records ``{"0": {...}, ...}``.

    A ``status`` other than ``running`` (e.g. ``ERROR while running!``) raises
    :class:`DeepPKJobError`; a non-200 or unexpected body raises :class:`DeepPKResponseError`.
    """
    data = _decode_json(status, body, f"poll of job {job_id}")
    _raise_for_http_status(status, data, f"poll of job {job_id}")
    if isinstance(data, dict) and "status" in data and len(data) == 1:
        if data["status"] == RUNNING_STATUS:
            return None
        raise DeepPKJobError(f"Deep-PK job {job_id} ended with status {data['status']!r}", job_id=job_id)
    if isinstance(data, str):  # the finished answer is a JSON document inside a JSON string
        try:
            data = json.loads(data)
        except json.JSONDecodeError as exc:
            raise DeepPKResponseError(f"job {job_id}: the answer string is not JSON: {data[:120]!r}") from exc
    if not isinstance(data, dict) or not data or not all(k.isdigit() for k in data):
        raise DeepPKResponseError(f"job {job_id}: expected records keyed '0', '1', ...; got {str(data)[:200]!r}")
    return data


def _multipart(fields: dict[str, str], files: dict[str, tuple[str, bytes]]) -> tuple[bytes, str]:
    """``multipart/form-data`` body and content type (what ``curl -F`` sends)."""
    boundary = f"funsuite-{uuid.uuid4().hex}"
    parts: list[bytes] = []
    for name, value in fields.items():
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        )
    for name, (filename, content) in files.items():
        parts.append(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
                "Content-Type: text/plain\r\n\r\n"
            ).encode()
            + content
            + b"\r\n"
        )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def urllib_transport(method: str, url: str, body: bytes, headers: dict[str, str], timeout_s: float) -> HttpResponse:
    """Default transport: one stdlib request; HTTP errors are answers, not exceptions.

    ``urllib`` sends the body with any method, which the poll (a GET with a form body) needs.
    """
    req = urllib.request.Request(
        url,
        data=body,
        method=method,
        headers={"User-Agent": _user_agent(), "Accept": "application/json", **headers},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except urllib.error.HTTPError as exc:
        resp_headers = {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
        return exc.code, resp_headers, exc.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise DeepPKUnavailableError(f"{type(exc).__name__}: {exc}") from exc


def rdkit_canonical_smiles(smiles: str) -> str:
    """RDKit canonical SMILES (the cache key); the SMILES itself when RDKit cannot parse it."""
    try:
        from rdkit import Chem, rdBase
    except ImportError as exc:  # pragma: no cover - guarded by the pre-flight
        raise RuntimeError(
            "Deep-PK keys its cache by RDKit canonical SMILES; rdkit comes with environment.yml "
            "(and workflow/envs/admet_ai.yaml). Nothing is pip-installed at run time."
        ) from exc
    with rdBase.BlockLogs():
        mol = Chem.MolFromSmiles(smiles)
        return Chem.MolToSmiles(mol) if mol is not None else smiles


# ------------------------------------------------------------------------------ client


class DeepPKClient:
    """Submit a job per batch of SMILES, poll it to a deadline, parse and cache the records.

    ``transport``, ``sleep``, ``clock`` and ``canonical_fn`` are injectable so the tests never
    touch the network or need RDKit.
    """

    def __init__(
        self,
        config: DeepPKConfig | None = None,
        *,
        transport: Transport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        canonical_fn: Callable[[str], str] | None = None,
    ) -> None:
        self.config = config or DeepPKConfig()
        # Resolved at construction so tests can patch ``urllib_transport`` on the module.
        self._transport = transport or urllib_transport
        self._sleep = sleep
        self._clock = clock
        self._canonical = canonical_fn or rdkit_canonical_smiles
        self._last_submit_at: float | None = None
        self.requests_sent = 0
        self.cache_hits = 0
        self.jobs: list[dict[str, Any]] = []
        # The answer of the last request that parsed (status, headers, body), kept for the response record of the job it ends (T452).
        self._last_answer: tuple[int, dict[str, str], bytes] | None = None
        #: The message of the :class:`DeepPKError` that :meth:`predict_many` recorded instead of raising
        #: (``record_service_errors=True``), else ``None``.
        self.service_error: str | None = None

    # ------------------------------------------------------------------ cache
    def _cache_path(self, smiles: str) -> Path:
        cfg = self.config
        key = hashlib.sha256(f"{cfg.endpoint}\n{cfg.pred_type}\n{self._canonical(smiles)}".encode()).hexdigest()
        return cfg.cache_dir / key[:2] / f"{key}.json"

    def _read_cache(self, smiles: str) -> DeepPKResult | None:
        path = self._cache_path(smiles)
        if not path.is_file():
            return None
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
            if entry.get("endpoint") != self.config.endpoint or entry.get("pred_type") != self.config.pred_type:
                return None
            submitted, endpoints = parse_molecule_record(entry["record"])
            response = entry.get("response")
            if not isinstance(response, dict):
                # A cache entry written before T452 kept the molecule's record, not the response it came in: no hash, said so.
                response = rest_response(
                    "Deep-PK",
                    source=self.config.endpoint,
                    http_status=None,
                    headers=None,
                    body=None,
                    service_version=None,
                    retrieved_at=str(entry["retrieved_at"]),
                    note="answered from a cache entry written before FunSuite recorded the response hash",
                )
            result = DeepPKResult(
                smiles=smiles,
                submitted_smiles=submitted,
                endpoints=endpoints,
                pred_type=self.config.pred_type,
                endpoint_url=self.config.endpoint,
                job_id=str(entry["job_id"]),
                retrieved_at=str(entry["retrieved_at"]),
                from_cache=True,
                response=response,
            )
        except (OSError, ValueError, KeyError, TypeError, DeepPKError) as exc:
            logger.warning("Deep-PK: ignoring unreadable cache entry %s (%s)", path, exc)
            return None
        return result

    def _write_cache(
        self, smiles: str, record: dict[str, Any], job_id: str, retrieved_at: str, response: dict[str, Any] | None = None
    ) -> None:
        path = self._cache_path(smiles)
        entry = {
            "smiles": smiles,
            "endpoint": self.config.endpoint,
            "pred_type": self.config.pred_type,
            "job_id": job_id,
            "retrieved_at": retrieved_at,
            "response": response,
            "record": record,
        }
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
            tmp.write_text(json.dumps(entry, indent=2), encoding="utf-8")
            os.replace(tmp, path)  # atomic: concurrent Snakemake jobs share the cache
        except OSError as exc:
            logger.warning("Deep-PK: could not write cache entry %s (%s)", path, exc)

    # ---------------------------------------------------------------- network
    def _request(self, method: str, body: bytes, headers: dict[str, str], what: str, parse: Callable[[int, bytes], Any]) -> Any:
        """One logical call with bounded attempts on transport errors, 5xx and 429.

        Raises :class:`DeepPKUnavailableError` when every attempt failed that way, the parser's
        own error (:class:`DeepPKResponseError` / :class:`DeepPKJobError`) otherwise.
        """
        last: Exception | None = None
        for attempt in range(1, self.config.max_retries + 1):
            self.requests_sent += 1
            try:
                status, answer_headers, answer = self._transport(method, self.config.endpoint, body, headers, self.config.timeout_s)
                parsed = parse(status, answer)
                self._last_answer = (status, answer_headers, answer)
                return parsed
            except DeepPKUnavailableError as exc:
                last = exc
            except DeepPKResponseError as exc:
                if not exc.retryable:
                    raise
                last = exc
            if attempt < self.config.max_retries:
                backoff = min(5.0 * 2 ** (attempt - 1), MAX_BACKOFF_S)
                logger.warning(
                    "Deep-PK %s attempt %d/%d failed (%s); retrying in %.0fs",
                    what, attempt, self.config.max_retries, last, backoff,
                )
                self._sleep(backoff)
        raise DeepPKUnavailableError(
            f"Deep-PK at {self.config.endpoint} gave no usable answer to the {what} after "
            f"{self.config.max_retries} attempt(s): {last}. Check that the service is up "
            "(https://biosig.lab.uq.edu.au/deeppk/), or run without it (Deep-PK is opt-in: leave "
            "--deeppk, deeppk.enabled and the launcher's Deep-PK box off)."
        )

    def submit(self, smiles_list: list[str]) -> str:
        """Submit one job (``smiles`` for one molecule, ``smiles_file`` for several); its id."""
        if self._last_submit_at is not None:
            wait = self._last_submit_at + SUBMIT_SPACING_S - self._clock()
            if wait > 0:
                self._sleep(wait)
        fields = {"pred_type": self.config.pred_type}
        files: dict[str, tuple[str, bytes]] = {}
        if len(smiles_list) == 1:
            fields["smiles"] = smiles_list[0]
        else:
            content = "\n".join([SMILES_FILE_HEADER, *smiles_list]) + "\n"
            files["smiles_file"] = ("funsuite_deeppk.smi", content.encode())
        body, content_type = _multipart(fields, files)
        try:
            return self._request("POST", body, {"Content-Type": content_type}, "submission", parse_submit_response)
        finally:
            self._last_submit_at = self._clock()

    def wait(self, job_id: str) -> dict[str, Any]:
        """Poll ``job_id`` every ``poll_interval_s`` until it finishes; its molecule records."""
        body = urllib.parse.urlencode({"job_id": job_id}).encode()
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        deadline = self._clock() + self.config.job_timeout_s
        while True:
            self._sleep(self.config.poll_interval_s)
            records = self._request(
                "GET", body, headers, f"poll of job {job_id}", lambda s, b: parse_poll_response(s, b, job_id)
            )
            if records is not None:
                return records
            if self._clock() >= deadline:
                raise DeepPKUnavailableError(
                    f"Deep-PK job {job_id} was still running after {self.config.job_timeout_s:.0f} s "
                    "(deeppk.job_timeout_s / --deeppk-job-timeout); nothing from it is used."
                )

    def _job_response(self, retrieved_at: str) -> dict[str, Any] | None:
        """The ``RestResponse`` of the poll that ended the job (T452): its body is the one that held every molecule's record, so the
        molecules of one job share its hash. Deep-PK states no version, so ``service_version`` is ``None``."""
        if self._last_answer is None:
            return None
        status, headers, body = self._last_answer
        return rest_response(
            "Deep-PK",
            source=self.config.endpoint,
            http_status=status,
            headers=headers,
            body=body,
            service_version=None,
            retrieved_at=retrieved_at,
        )

    def run_job(self, smiles_list: list[str]) -> tuple[dict[str, DeepPKResult], list[dict[str, Any]]]:
        """One job over ``smiles_list``: ``({smiles: result}, failures)``.

        A molecule the answer has no record for is a failure; a record whose echoed SMILES is not
        the one submitted at its position raises :class:`DeepPKResponseError` (the mapping could
        not be trusted). :class:`DeepPKJobError` (input refused, job failed) propagates.
        """
        started = self._clock()
        job: dict[str, Any] = {"job_id": None, "molecules": len(smiles_list), "status": "submitting"}
        self.jobs.append(job)
        try:
            job_id = self.submit(smiles_list)
            job.update(job_id=job_id, status=RUNNING_STATUS)
            logger.info("Deep-PK job %s submitted (%d molecule(s), pred_type %s)", job_id, len(smiles_list), self.config.pred_type)
            records = self.wait(job_id)
        except DeepPKError as exc:
            job.update(status="failed", message=str(exc), seconds=round(self._clock() - started, 1))
            if isinstance(exc, DeepPKJobError) and exc.job_id is None:
                exc.job_id = job.get("job_id")
            raise
        retrieved_at = datetime.now(timezone.utc).isoformat()
        response = self._job_response(retrieved_at)
        job.update(status="done", seconds=round(self._clock() - started, 1), records=len(records))
        if response is not None:
            job["response_sha256"] = response["response_sha256"]
        unknown = sorted(set(records) - {str(i) for i in range(len(smiles_list))}, key=int)
        if unknown:
            raise DeepPKResponseError(f"job {job_id}: records {unknown} do not match the {len(smiles_list)} submitted molecule(s)")
        results: dict[str, DeepPKResult] = {}
        failures: list[dict[str, Any]] = []
        for index, smiles in enumerate(smiles_list):
            record = records.get(str(index))
            if record is None:
                failures.append(_failure(smiles, f"Deep-PK job {job_id} returned no record for this molecule", job_id))
                continue
            echoed, endpoints = parse_molecule_record(record)
            if echoed != smiles:
                raise DeepPKResponseError(
                    f"job {job_id}: record {index} is for {echoed!r}, not the submitted {smiles!r}"
                )
            results[smiles] = DeepPKResult(
                smiles=smiles,
                submitted_smiles=echoed,
                endpoints=endpoints,
                pred_type=self.config.pred_type,
                endpoint_url=self.config.endpoint,
                job_id=job_id,
                retrieved_at=retrieved_at,
                response=response,
            )
            self._write_cache(smiles, record, job_id, retrieved_at, response)
        return results, failures

    def _run_chunk(self, chunk: list[str], results: dict[str, DeepPKResult], failures: list[dict[str, Any]]) -> None:
        """One job over ``chunk``, its answers and per-molecule failures added to ``results`` and ``failures``.

        A job the service refuses or ends in error (:class:`DeepPKJobError`) is re-submitted one molecule at
        a time, so the molecule(s) it cannot process are named; any other :class:`DeepPKError` propagates
        with what was already added kept in place.
        """
        try:
            done, missing = self.run_job(chunk)
        except DeepPKJobError as exc:
            if len(chunk) == 1:
                logger.warning("Deep-PK: %s: %s", chunk[0], exc)
                failures.append(_failure(chunk[0], str(exc), exc.job_id))
                return
            logger.warning(
                "Deep-PK: %s; re-submitting its %d molecules one at a time to name the one(s) "
                "the service cannot process", exc, len(chunk),
            )
            for smiles in chunk:
                try:
                    one, gone = self.run_job([smiles])
                except DeepPKJobError as single_exc:
                    logger.warning("Deep-PK: %s: %s", smiles, single_exc)
                    failures.append(_failure(smiles, str(single_exc), single_exc.job_id))
                    continue
                results.update(one)
                failures.extend(gone)
            return
        results.update(done)
        failures.extend(missing)

    def predict_many(
        self, smiles_iterable: Iterable[Any], *, record_service_errors: bool = False
    ) -> tuple[dict[str, DeepPKResult], list[dict[str, Any]]]:
        """Deep-PK answers for each unique SMILES: ``({smiles: result}, failures)``.

        Cached answers are served first; the rest go out as one job per
        :data:`MAX_MOLECULES_PER_JOB`. The spellings of one molecule (the same canonical SMILES,
        T119) are submitted once, as the first one seen, and the answer goes to every spelling:
        ``smiles`` is the caller's, ``submitted_smiles`` the one sent, and the results keep the
        order of the caller's SMILES. When a job of several molecules fails, its molecules are
        re-submitted one at a time and those the service refuses or cannot process become
        failures ``{"stage": "deeppk", "smiles", "message", "job_id"}``, one per spelling. An
        unreachable service, a job past its deadline or a malformed answer raise
        :class:`DeepPKError`, unless ``record_service_errors`` is true (Bioactivity & Properties, T433,
        decision 53): the error is then kept in :attr:`service_error`, every molecule of that job that has no
        answer yet is a failure with the error's message (the answers already in ``results``, from the cache or
        an earlier job, are kept) and the jobs after it are not submitted, each of their molecules a failure
        that says so. A SMILES with a wildcard atom (T113) is never sent: it is reported
        first, before any cache read, as a failure with the reason, ``withheld: true`` and no
        ``job_id``.
        """
        self.service_error = None
        results: dict[str, DeepPKResult] = {}
        failures: list[dict[str, Any]] = []
        whole, fragments = split_wildcard(unique_smiles(smiles_iterable))
        for smiles, reason in fragments.items():
            logger.warning("Deep-PK: %s: %s; not sent", smiles, reason)
            failures.append(
                {**_failure(smiles, f"{reason}; nothing was sent to Deep-PK", None), "withheld": True}
            )
        # The spellings of each molecule the cache does not hold, by canonical SMILES (the cache key).
        spellings: dict[str, list[str]] = {}
        for smiles in whole:
            cached = self._read_cache(smiles)
            if cached is not None:
                self.cache_hits += 1
                results[smiles] = cached
            else:
                spellings.setdefault(self._canonical(smiles), []).append(smiles)
        pending = [group[0] for group in spellings.values()]
        asked = sum(len(group) for group in spellings.values())
        if len(pending) < asked:
            logger.info(
                "Deep-PK: %d SMILES not in the cache spell %d distinct molecule(s); each is submitted once "
                "and its answer goes to every spelling",
                asked, len(pending),
            )
        for start in range(0, len(pending), MAX_MOLECULES_PER_JOB):
            chunk = pending[start : start + MAX_MOLECULES_PER_JOB]
            if self.service_error is not None:
                failures.extend(
                    _failure(smiles, f"not submitted: the service failed earlier in this run: {self.service_error}", None)
                    for smiles in chunk
                )
                continue
            try:
                self._run_chunk(chunk, results, failures)
            except DeepPKError as exc:
                if not record_service_errors:
                    raise
                self.service_error = str(exc)
                logger.warning(
                    "Deep-PK: %s; recorded as the reason of each molecule it left without an answer, "
                    "and the jobs after it are not submitted", exc,
                )
                answered = set(results) | {f["smiles"] for f in failures}
                failures.extend(
                    _failure(smiles, self.service_error, getattr(exc, "job_id", None))
                    for smiles in chunk
                    if smiles not in answered
                )
        # Fan the answer (or the failure) of each submitted spelling out to its other spellings.
        for sent, *others in spellings.values():
            own_failures = [f for f in failures if f["smiles"] == sent]
            for other in others:
                if sent in results:
                    results[other] = replace(results[sent], smiles=other)
                failures.extend(
                    {**f, "smiles": other, "message": f"{f['message']} (this molecule was submitted once, as {sent!r})"}
                    for f in own_failures
                )
        return {smiles: results[smiles] for smiles in whole if smiles in results}, failures


def _failure(smiles: str, message: str, job_id: str | None) -> dict[str, Any]:
    return {"stage": "deeppk", "smiles": smiles, "message": message, "job_id": job_id}


def run_deeppk(smiles_list: Iterable[str], client: DeepPKClient) -> dict[str, Any]:
    """Standalone ``funsuite deeppk`` payload: one entry per unique SMILES plus failures."""
    results, failures = client.predict_many(smiles_list)
    return {
        "tool": "deeppk",
        "endpoint": client.config.endpoint,
        "pred_type": client.config.pred_type,
        "results": [r.to_dict() for r in results.values()],
        "failures": failures,
        "jobs": client.jobs,
        "requests_sent": client.requests_sent,
        "cache_hits": client.cache_hits,
    }


def check_deeppk_health(config: DeepPKConfig | None = None) -> dict[str, Any]:
    """Readiness of the REST adapter without touching the network.

    Deep-PK installs nothing locally: the check verifies the configuration (``pred_type`` among
    the values the service accepts, positive timeouts), that the endpoint is an ``http(s)`` URL
    with a host, that the cache directory (or its nearest existing parent) is writable and that
    rdkit (cache keys) is importable. Reachability is only known at run time, where an
    unreachable service is :class:`DeepPKUnavailableError`, which Bioactivity & Properties records per BGC
    (T433) and ``funsuite deeppk`` lets stop the command.
    """
    import importlib.util

    status: dict[str, Any] = {
        "name": "deeppk",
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
            "Missing Python package: rdkit (Deep-PK caches answers by canonical SMILES). It comes "
            "with environment.yml and workflow/envs/admet_ai.yaml; nothing is pip-installed at run time."
        )
    try:
        cfg = config or DeepPKConfig()
    except ValueError as exc:
        status["ready"] = False
        status["errors"].append(f"Invalid deeppk configuration: {exc}")
        return status
    parsed = urllib.parse.urlparse(cfg.endpoint)
    endpoint_ok = parsed.scheme in ("http", "https") and bool(parsed.netloc)
    status["assets"]["endpoint"] = endpoint_ok
    if not endpoint_ok:
        status["ready"] = False
        status["errors"].append(
            f"deeppk.endpoint must be an http(s) URL with a host, got {cfg.endpoint!r} (default {DEFAULT_ENDPOINT})."
        )
    probe = cfg.cache_dir
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    cache_ok = probe.is_dir() and os.access(probe, os.W_OK)
    status["assets"]["cache_dir"] = cache_ok
    if not cache_ok:
        status["ready"] = False
        status["errors"].append(
            f"Deep-PK cache directory {cfg.cache_dir} is not writable (nearest existing parent: {probe}); "
            "set deeppk.cache_dir / --deeppk-cache-dir to a writable location."
        )
    return status
