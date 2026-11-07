"""ClassyFire REST adapter: ChemOnt kingdom / superclass / class / subclass from a SMILES (T39).

ClassyFire (Djoumbou Feunang et al. 2016, *J. Cheminform.* 8:61,
DOI 10.1186/s13321-016-0174-y) is the Wishart lab's rule-based structural classifier over the
ChemOnt ontology, served at ``http://classyfire.wishartlab.com`` (API documentation and Ruby
client: https://bitbucket.org/wishartlab/classyfire_api). The Fiehn lab mirrors its entity
classifications over HTTPS at ``https://cfb.fiehnlab.ucdavis.edu`` ("ClassyFire Batch", a
database cache of the origin's answers for InChIKeys). This module only *calls* those services:
no ChemOnt node, rule or ontology lives in this repository. Every ``classyfire_*`` value in a
FunSuite output was returned by ClassyFire together with its ``chemont_id`` and
``classification_version``; ``None`` means the service was not called (no SMILES,
``--skip-classyfire``), holds no classification for the structure, or did not answer.

Verified against the live services and the upstream API documentation on 2026-09-23:

* The structure key is the standard InChIKey, computed here with RDKit (``Chem.MolToInchiKey``);
  a SMILES RDKit cannot parse is reported as a failure without any request, and so is one RDKit
  parses but InChI cannot encode (the two messages differ). An InChI has no wildcard atom, so a
  SMILES with a dummy atom, which RAIChU draws for an unassigned module, has no InChIKey: it is a
  fragment and not a compound (T113, decision 19) and is withheld before any lookup, cache read
  or submission, with the reason ``incomplete structure: ...`` (``withheld: true`` in the
  failures), never as a parse error.
* ``GET {mirror}/entities/{InChIKey}.json`` answers ``200`` ``application/json`` with the entity:
  ``inchikey`` (``"InChIKey=..."``), ``smiles``, ``classification_version`` (``"2.1"``),
  ``kingdom`` / ``superclass`` / ``class`` / ``subclass`` / ``direct_parent`` (each
  ``{name, description, chemont_id, url}`` or ``null``), ``intermediate_nodes`` and
  ``alternative_parents`` (lists of such nodes), ``molecular_framework``, ``substituents``,
  ``ancestors``, ``description``, ``predicted_chebi_terms``, ``predicted_lipidmaps_terms``,
  ``external_descriptors``. A miss on the mirror is HTTP **200** with the body
  ``{"_id": "<key>", "error": "Not Found", "status": 404}``, so the body is inspected, not only
  the status. The mirror forwards a miss to the origin and relays the origin's errors in the
  same wrapper: when the origin is rate-limited the mirror answers HTTP ``429`` with
  ``{"error": "<origin JSON>", "status": "429"}``.
* ``GET {endpoint}/entities/{InChIKey}.json`` (origin) returns the same entity JSON; a miss is
  HTTP ``404`` ``{"status": 404, "error": "Not Found"}``. The origin refuses HTTPS (port 443
  closed), hence ``http://``.
* **The mirror answers the stereo-free entity for a stereo InChIKey (T462, verified live on 2026-10-28).** Asked for
  ``VDMMFAOUINDEGC-UFBFGSQYSA-N`` (cyclo-Ala-Trp of the Af293 run) and ``LSGOTAXPWMCUCK-RYUDHWBXSA-N`` (cyclo-Pro-Tyr), the mirror answered
  HTTP ``200`` with the entity of ``VDMMFAOUINDEGC-UHFFFAOYSA-N`` / ``LSGOTAXPWMCUCK-UHFFFAOYSA-N``: the same first block, the standard
  stereo-free second block ``UHFFFAOYSA``, a stereo-free SMILES and ``_id`` the flat key (it keeps one entity per skeleton). The origin
  answered the first stereo key with the entity of exactly that key. The client refused such an answer until T462; since board decision 57
  it accepts it **flagged**: ``matched_on`` is ``stereo_free_inchikey`` and the record keeps both keys (``inchikey`` asked,
  ``entity_inchikey`` answered). Only that case is accepted: any other entity whose key is not the one asked for stays refused. A
  stereo-free answer is kept aside while the next host is asked, because an exact entity (``exact_inchikey``) is better when a host holds it.
* ``POST {endpoint}/queries.json`` with the JSON body ``{"label", "query_input", "query_type":
  "STRUCTURE"}`` (the Ruby client's ``submit_query``) answers JSON with the query ``id``;
  ``GET {endpoint}/queries/{id}.json`` answers ``{id, label, classification_status,
  number_of_elements, number_of_pages, invalid_entities: [...], entities: [entity +
  identifier]}`` and ``classification_status`` becomes ``"Done"`` when the structures are
  classified (verified live on an existing query; the Ruby client documents ``'Done'`` /
  ``'In progress'``). **Unverified against a live acceptance:** on 2026-09-23 the origin answered
  HTTP ``500`` ``{"status": 500, "error": "Internal Server Error"}`` to every submission (JSON
  body to ``/queries`` and ``/queries.json``; a form body gets ``400``), so the submission path
  follows the documentation and could not be exercised end to end. ``/queries/{id}/status.json``
  returns the bare word ``Done`` (not JSON) and is not used.
* Rate limit, stated by the origin's own ``429`` answer (relayed by the mirror on 2026-09-23):
  "You are allowed 12 POST requests per minute and 10 GET requests per second in order to
  ensure a fair usage of this shared resource." The API README and the Ruby client give no
  figure (the client sleeps 20 s between two chunk submissions and 60 s after every two). The
  client below spaces every request at ``requests_per_second`` (default one per second, a
  tenth of the limit), waits :data:`QUERY_SUBMIT_SPACING_S` (5 s, twelve per minute) between
  two submissions, retries a ``429`` with back-off like a ``5xx``, sends each structure once
  thanks to the on-disk cache keyed by InChIKey, and identifies itself with a ``User-Agent``.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import logging
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .consolidation.models import CLASSYFIRE_MATCHED_ON, upstream_method
from .npclassifier import smiles_from_input, unique_smiles
from .step_status import rest_response
from .structure_completeness import incomplete_reason, split_wildcard
from .tool_assets import HOME, default_asset_root

__all__ = [
    "DEFAULT_ENDPOINT",
    "DEFAULT_MIRROR",
    "MATCH_EXACT",
    "MATCH_STEREO_FREE",
    "ChemOntNode",
    "ClassyFireClient",
    "ClassyFireConfig",
    "ClassyFireError",
    "ClassyFireResponseError",
    "ClassyFireResult",
    "ClassyFireTransportError",
    "check_classyfire_health",
    "check_classyfire_reachability",
    "entity_match",
    "inchikey_from_smiles",
    "parse_entity_response",
    "parse_query_response",
    "parse_query_submission",
    "run_classyfire",
    "smiles_from_input",
    "stereo_free_inchikey_from_smiles",
    "unique_smiles",
    "validate_entity",
]

logger = logging.getLogger("funsuite.classyfire")

#: Fiehn lab HTTPS mirror of the entity classifications (tried first; ``""`` disables it).
DEFAULT_MIRROR = "https://cfb.fiehnlab.ucdavis.edu"
#: Wishart lab origin: entity fallback and the only host that accepts query submissions.
DEFAULT_ENDPOINT = "http://classyfire.wishartlab.com"
DEFAULT_TIMEOUT_S = 30.0
#: Total attempts per HTTP request (first request + retries).
DEFAULT_MAX_RETRIES = 3
#: Self-imposed spacing between requests; ClassyFire publishes no limit.
DEFAULT_REQUESTS_PER_SECOND = 1.0
#: Seconds between two polls of a submitted query and the total time a query may take.
DEFAULT_POLL_INTERVAL_S = 10.0
DEFAULT_POLL_TIMEOUT_S = 600.0
#: Longest back-off between two attempts of the same request (seconds).
MAX_BACKOFF_S = 8.0
#: Pause between two query submissions: the origin allows 12 POST requests per minute (its
#: own 429 message); the upstream Ruby client sleeps 20 s between chunks of 10 structures.
QUERY_SUBMIT_SPACING_S = 5.0
#: ``label`` of the queries FunSuite submits.
QUERY_LABEL = "funsuite-bgc-np"
#: ``classification_status`` value of a finished query (Ruby client: ``'Done'`` / ``'In progress'``).
QUERY_DONE = "Done"

#: Taxonomy levels of an entity, each a ChemOnt node or ``null``.
LEVEL_KEYS: tuple[str, ...] = ("kingdom", "superclass", "class", "subclass", "direct_parent")
NODE_LIST_KEYS: tuple[str, ...] = ("intermediate_nodes", "alternative_parents")
INCHIKEY_RE = re.compile(r"^[A-Z]{14}-[A-Z]{10}-[A-Z]$")
CHEMONT_ID_RE = re.compile(r"^CHEMONTID:\d{7}$")
#: InChIKey of aspirin: the entity the setup-time reachability probe asks for.
PROBE_INCHIKEY = "BSYNRYMUTXBXSQ-UHFFFAOYSA-N"
#: ``matched_on`` values (T462, ``consolidation.models.CLASSYFIRE_MATCHED_ON``): the entity answered is the one of the InChIKey asked for,
#: or the entity of the same structure without its stereochemistry.
MATCH_EXACT, MATCH_STEREO_FREE = CLASSYFIRE_MATCHED_ON
#: Second block of the standard InChIKey of a structure with no stereo, isotope, charge or other layer beyond the connectivity.
STEREO_FREE_SECOND_BLOCK = "UHFFFAOYSA"

#: ``(status, headers, body)`` as returned by a transport.
HttpResponse = tuple[int, dict[str, str], bytes]
#: ``transport(method, url, timeout_s, body)``; ``body`` is a JSON payload for ``POST``.
Transport = Callable[[str, str, float, bytes | None], HttpResponse]


def default_cache_dir() -> Path:
    """Managed on-disk cache of service answers (shared by every sample and run): ``~/.funsuite/classyfire/cache``
    (:func:`tool_assets.default_asset_root`, T131; ``cache_dir`` / ``--cache-dir`` name another)."""
    return default_asset_root("classyfire", HOME) / "cache"


def _user_agent() -> str:
    try:
        from importlib.metadata import version

        pkg_version = version("funsuite-bgc-np")
    except Exception:  # noqa: BLE001  (metadata missing in a source checkout)
        pkg_version = "unknown"
    return f"funsuite-bgc-np/{pkg_version} (+https://github.com/alexandrelenz/FunSuite-BGC-NP)"


def _as_bool(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() not in ("", "0", "false", "no", "off")
    return bool(value)


# ------------------------------------------------------------------------------ errors


class ClassyFireError(RuntimeError):
    """ClassyFire did not provide a usable classification for one SMILES."""

    def __init__(
        self,
        smiles: str,
        message: str,
        *,
        inchikey: str | None = None,
        attempts: int = 0,
        status: int | None = None,
    ):
        super().__init__(message)
        self.smiles = smiles
        self.inchikey = inchikey
        self.attempts = attempts
        self.status = status


class ClassyFireTransportError(ClassyFireError):
    """No HTTP answer at all (DNS, connection, TLS, timeout)."""


class ClassyFireResponseError(ClassyFireError):
    """An HTTP answer that is not a well-formed entity / query document."""

    def __init__(
        self,
        smiles: str,
        message: str,
        *,
        status: int | None,
        retryable: bool,
        inchikey: str | None = None,
    ):
        super().__init__(smiles, message, inchikey=inchikey, status=status)
        self.retryable = retryable


# ------------------------------------------------------------------------------ config


@dataclass(frozen=True)
class ClassyFireConfig:
    """Connection settings; the keys mirror ``config/config.yaml`` ``classyfire:``."""

    mirror: str = DEFAULT_MIRROR
    endpoint: str = DEFAULT_ENDPOINT
    submit_queries: bool = True
    timeout_s: float = DEFAULT_TIMEOUT_S
    max_retries: int = DEFAULT_MAX_RETRIES
    requests_per_second: float = DEFAULT_REQUESTS_PER_SECOND
    poll_interval_s: float = DEFAULT_POLL_INTERVAL_S
    poll_timeout_s: float = DEFAULT_POLL_TIMEOUT_S
    cache_dir: Path = field(default_factory=default_cache_dir)

    def __post_init__(self) -> None:
        object.__setattr__(self, "mirror", str(self.mirror or "").strip().rstrip("/"))
        object.__setattr__(self, "endpoint", str(self.endpoint or "").strip().rstrip("/"))
        object.__setattr__(self, "cache_dir", Path(self.cache_dir).expanduser())
        if not self.mirror and not self.endpoint:
            raise ValueError("classyfire: at least one of mirror / endpoint must be set")
        if self.submit_queries and not self.endpoint:
            raise ValueError(
                "classyfire.submit_queries requires classyfire.endpoint (queries are posted to the origin)"
            )
        if self.timeout_s <= 0:
            raise ValueError("classyfire.timeout_s must be > 0")
        if self.max_retries < 1:
            raise ValueError("classyfire.max_retries must be >= 1 (total attempts)")
        if self.requests_per_second < 0:
            raise ValueError("classyfire.requests_per_second must be >= 0 (0 = no spacing)")
        if self.poll_interval_s <= 0:
            raise ValueError("classyfire.poll_interval_s must be > 0")
        if self.poll_timeout_s <= 0:
            raise ValueError("classyfire.poll_timeout_s must be > 0")

    @classmethod
    def from_mapping(cls, mapping: dict[str, Any] | None) -> ClassyFireConfig:
        """Build from a ``config/config.yaml`` ``classyfire:`` section (another key is ignored here; the workflow
        refuses it when it is parsed, T367).

        ``mirror`` / ``endpoint`` set to ``""`` disable that host; ``None`` keeps the default.
        """
        cfg = dict(mapping or {})
        kwargs: dict[str, Any] = {}
        if cfg.get("mirror") is not None:
            kwargs["mirror"] = str(cfg["mirror"])
        if cfg.get("endpoint") is not None:
            kwargs["endpoint"] = str(cfg["endpoint"])
        if cfg.get("submit_queries") is not None:
            kwargs["submit_queries"] = _as_bool(cfg["submit_queries"])
        if cfg.get("timeout_s") is not None:
            kwargs["timeout_s"] = float(cfg["timeout_s"])
        if cfg.get("max_retries") is not None:
            kwargs["max_retries"] = int(cfg["max_retries"])
        if cfg.get("requests_per_second") is not None:
            kwargs["requests_per_second"] = float(cfg["requests_per_second"])
        if cfg.get("poll_interval_s") is not None:
            kwargs["poll_interval_s"] = float(cfg["poll_interval_s"])
        if cfg.get("poll_timeout_s") is not None:
            kwargs["poll_timeout_s"] = float(cfg["poll_timeout_s"])
        if cfg.get("cache_dir"):
            kwargs["cache_dir"] = Path(str(cfg["cache_dir"]))
        return cls(**kwargs)

    def hosts(self) -> tuple[str, ...]:
        """Entity hosts in lookup order: the HTTPS mirror, then the origin (each if set)."""
        return tuple(h for h in (self.mirror, self.endpoint) if h)

    @staticmethod
    def entity_url(host: str, inchikey: str) -> str:
        return f"{host}/entities/{urllib.parse.quote(inchikey, safe='')}.json"

    def queries_url(self) -> str:
        return f"{self.endpoint}/queries.json"

    def query_url(self, query_id: int) -> str:
        return f"{self.endpoint}/queries/{int(query_id)}.json"


# ------------------------------------------------------------------------------ results


@dataclass(frozen=True)
class ChemOntNode:
    """One ChemOnt taxonomy node as ClassyFire returns it: a label and its identifier."""

    name: str
    chemont_id: str

    def to_dict(self) -> dict[str, str]:
        return {"name": self.name, "chemont_id": self.chemont_id}


def _node(value: Any, key: str) -> ChemOntNode | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise TypeError(f"{key} must be a ChemOnt node object or null, got {value!r}")
    name, chemont_id = value.get("name"), value.get("chemont_id")
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"{key}.name must be a non-empty string, got {name!r}")
    if not isinstance(chemont_id, str) or not CHEMONT_ID_RE.match(chemont_id):
        raise ValueError(f"{key}.chemont_id must look like CHEMONTID:0000000, got {chemont_id!r}")
    return ChemOntNode(name=name.strip(), chemont_id=chemont_id)


def normalize_inchikey(value: Any) -> str:
    """``"InChIKey=XXX"`` or ``"XXX"`` -> ``"XXX"``; raises ``ValueError`` for anything else."""
    if not isinstance(value, str):
        raise TypeError(f"inchikey must be a string, got {value!r}")
    key = value.strip()
    if key.lower().startswith("inchikey="):
        key = key[len("inchikey=") :]
    if not INCHIKEY_RE.match(key):
        raise ValueError(f"not an InChIKey: {value!r}")
    return key


def validate_entity(data: Any) -> dict[str, Any]:
    """Return the documented fields of a decoded entity or raise ``ValueError``.

    Requires ``inchikey`` and a non-empty ``classification_version``; each taxonomy level is a
    ChemOnt node (``name`` + ``chemont_id``) or ``null``. An entity without ``kingdom`` is one
    ClassyFire holds but has not classified and is rejected as well.
    """
    if not isinstance(data, dict):
        raise TypeError(f"expected a JSON object, got {type(data).__name__}")
    if "kingdom" not in data:
        raise ValueError("answer lacks kingdom (not an entity document)")
    out: dict[str, Any] = {"inchikey": normalize_inchikey(data.get("inchikey"))}
    version = data.get("classification_version")
    if not isinstance(version, str) or not version.strip():
        raise ValueError(f"classification_version must be a non-empty string, got {version!r}")
    out["classification_version"] = version.strip()
    for key in LEVEL_KEYS:
        node = _node(data.get(key), key)
        out[key] = node.to_dict() if node else None
    if out["kingdom"] is None:
        raise ValueError("entity has no kingdom: ClassyFire holds the structure but has not classified it")
    for key in NODE_LIST_KEYS:
        values = data.get(key) or []
        if not isinstance(values, list):
            raise TypeError(f"{key} must be a list, got {values!r}")
        nodes = [_node(v, key) for v in values]
        out[key] = [n.to_dict() for n in nodes if n is not None]
    framework = data.get("molecular_framework")
    if framework is not None and not isinstance(framework, str):
        raise TypeError(f"molecular_framework must be a string or null, got {framework!r}")
    out["molecular_framework"] = framework
    substituents = data.get("substituents") or []
    if not isinstance(substituents, list) or not all(isinstance(s, str) for s in substituents):
        raise TypeError(f"substituents must be a list of strings, got {substituents!r}")
    out["substituents"] = list(substituents)
    description = data.get("description")
    out["description"] = description if isinstance(description, str) else None
    smiles = data.get("smiles")
    out["smiles"] = smiles if isinstance(smiles, str) else None
    return out


@dataclass(frozen=True)
class ClassyFireResult:
    """One classified structure. ``retrieved_at`` is when ClassyFire answered (cache hits keep it).

    ``smiles`` is the SMILES FunSuite asked about; ``entity_smiles`` is ClassyFire's own
    representation of the entity. ``via`` is ``"entity"`` (found by InChIKey lookup) or
    ``"query"`` (classified on demand through ``/queries``); ``source`` is the host that answered.

    ``inchikey`` is the InChIKey FunSuite asked about (RDKit's, for ``smiles``) and ``entity_inchikey`` the key of the entity ClassyFire
    answered (T462). ``matched_on`` says how the two relate: ``exact_inchikey`` (the same key) or ``stereo_free_inchikey`` (the entity
    of the structure without its stereochemistry: the first block is the same and the second is ``UHFFFAOYSA``; the class is then the
    compound's without stereochemistry, :data:`~funsuite_bgc_np.consolidation.models.CLASSYFIRE_STEREO_FREE_TEXT`). ``None`` is "not
    recorded": a cache entry written before T462 (never inferred).
    """

    smiles: str
    inchikey: str
    classification_version: str
    kingdom: ChemOntNode | None
    superclass: ChemOntNode | None
    chem_class: ChemOntNode | None
    subclass: ChemOntNode | None
    direct_parent: ChemOntNode | None
    intermediate_nodes: tuple[ChemOntNode, ...]
    alternative_parents: tuple[ChemOntNode, ...]
    molecular_framework: str | None
    substituents: tuple[str, ...]
    description: str | None
    entity_smiles: str | None
    source: str
    via: str
    retrieved_at: str
    from_cache: bool = False
    #: The provenance of the answer (T452, a ``RestResponse``): ``reproducible`` false, the host, the HTTP status, the SHA-256 of the response
    #: body as received, its size, the ``Server`` header and ``classification_version``; ``None`` only for a result built by hand.
    response: dict[str, Any] | None = None
    #: The key of the entity that answered (T462); it equals ``inchikey`` for ``exact_inchikey``.
    entity_inchikey: str | None = None
    #: ``exact_inchikey`` / ``stereo_free_inchikey``; ``None``: not recorded (an entry cached before T462).
    matched_on: str | None = None

    @property
    def stereo_free(self) -> bool:
        """``True`` when the class is of the compound without stereochemistry (``matched_on`` is ``stereo_free_inchikey``)."""
        return self.matched_on == MATCH_STEREO_FREE

    @property
    def method(self) -> str:
        """``upstream:classyfire@<classification_version>`` (``upstream:classyfire@2.1`` today)."""
        return upstream_method("classyfire", self.classification_version)

    def label(self, level: str) -> str | None:
        """Name of a taxonomy level (``kingdom`` / ``superclass`` / ``class`` / ``subclass``) or ``None``."""
        node = getattr(self, "chem_class" if level == "class" else level)
        return node.name if isinstance(node, ChemOntNode) else None

    def to_dict(self) -> dict[str, Any]:
        def dump(node: ChemOntNode | None) -> dict[str, str] | None:
            return node.to_dict() if node else None

        return {
            "smiles": self.smiles,
            "inchikey": self.inchikey,
            "entity_inchikey": self.entity_inchikey,
            "matched_on": self.matched_on,
            "classification_version": self.classification_version,
            "kingdom": dump(self.kingdom),
            "superclass": dump(self.superclass),
            "class": dump(self.chem_class),
            "subclass": dump(self.subclass),
            "direct_parent": dump(self.direct_parent),
            "intermediate_nodes": [n.to_dict() for n in self.intermediate_nodes],
            "alternative_parents": [n.to_dict() for n in self.alternative_parents],
            "molecular_framework": self.molecular_framework,
            "substituents": list(self.substituents),
            "description": self.description,
            "entity_smiles": self.entity_smiles,
            "source": self.source,
            "via": self.via,
            "retrieved_at": self.retrieved_at,
            "from_cache": self.from_cache,
            "method": self.method,
            "response": self.response,
        }


# ------------------------------------------------------------------------------ parsing


def _is_html(text: str) -> bool:
    head = text.lstrip()[:15].lower()
    return head.startswith(("<!doctype", "<html", "<title"))


def _decode_json_object(
    smiles: str, inchikey: str | None, status: int, content_type: str, body: bytes, what: str
) -> dict[str, Any]:
    """Body of a ``200`` answer as a JSON object; anything else is a retryable response error."""
    text = body.decode("utf-8", errors="replace").strip()
    if not text.startswith("{"):
        kind = "HTML page" if _is_html(text) else "non-JSON body"
        raise ClassyFireResponseError(
            smiles,
            f"HTTP {status} with a {kind} for {what} (Content-Type {content_type!r}): {text[:80]!r}",
            status=status,
            retryable=True,
            inchikey=inchikey,
        )
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ClassyFireResponseError(
            smiles, f"HTTP {status} with malformed JSON for {what}: {exc}", status=status, retryable=True, inchikey=inchikey
        ) from exc
    if not isinstance(data, dict):
        raise ClassyFireResponseError(
            smiles, f"HTTP {status}: expected a JSON object for {what}", status=status, retryable=False, inchikey=inchikey
        )
    return data


def _raise_for_status(
    smiles: str, inchikey: str | None, status: int, body: bytes, what: str, *, not_found_ok: bool
) -> None:
    text = body.decode("utf-8", errors="replace").strip()
    detail = "HTML error page" if _is_html(text) else f"body {text[:80]!r}"
    if status == 404 and not_found_ok:
        return
    if status >= 500 or status == 429:
        if status == 429:
            hint = " (rate limit: 10 GET/s, 12 POST/min)"
        else:
            hint = " (the service is overloaded or its classifier back end is down)"
        raise ClassyFireResponseError(
            smiles, f"HTTP {status} from ClassyFire for {what}, {detail}{hint}", status=status, retryable=True, inchikey=inchikey
        )
    raise ClassyFireResponseError(
        smiles, f"HTTP {status} from ClassyFire for {what}, {detail}", status=status, retryable=False, inchikey=inchikey
    )


def entity_match(query_key: str, answered_key: str, flat_key: str | None = None) -> str | None:
    """How the entity of ``answered_key`` relates to the InChIKey asked for: ``exact_inchikey``, ``stereo_free_inchikey`` or ``None``.

    The only answer accepted besides the exact one is the entity of the same structure without its stereochemistry (T462, board decision
    57): the first block of the InChIKey (the skeleton) is the same, the second block is the standard stereo-free ``UHFFFAOYSA`` and the
    third (protonation) is the same. Any other difference is ``None``: another structure, or a flat entity for a key that differs in more
    than its stereo layers. ``flat_key``, when the caller knows it, is the standard InChIKey of the structure asked about with its
    stereochemistry removed (RDKit); the stereo-free answer must then be that key, so that a charged or isotope-labelled structure is not
    matched to a neutral entity that lacks those layers.
    """
    if answered_key == query_key:
        return MATCH_EXACT
    query, answered = query_key.split("-"), answered_key.split("-")
    if len(query) != 3 or len(answered) != 3:
        return None
    if query[0] == answered[0] and query[2] == answered[2] and answered[1] == STEREO_FREE_SECOND_BLOCK:
        if flat_key is not None and flat_key != answered_key:
            return None
        return MATCH_STEREO_FREE
    return None


def parse_entity_response(
    smiles: str,
    inchikey: str,
    status: int,
    content_type: str,
    body: bytes,
    *,
    flat_inchikey: Callable[[], str] | None = None,
) -> dict[str, Any] | None:
    """Turn an answer of ``GET /entities/{InChIKey}.json`` into an entity payload or ``None``.

    ``None`` is a documented miss: HTTP ``404`` (origin) or HTTP ``200`` whose JSON body carries
    ``error`` / ``status: 404`` instead of an entity (mirror). ``5xx`` / ``429`` and non-JSON
    ``200`` bodies raise a retryable ``ClassyFireResponseError``; other ``4xx`` answers and an
    entity of unexpected shape raise a non-retryable one. The entity of another InChIKey raises a non-retryable one too, except the entity
    of the same structure without its stereochemistry (:func:`entity_match`, T462): it is returned, and the caller records
    ``stereo_free_inchikey``. ``flat_inchikey`` (a callable, asked only for such an answer) gives the structure's own stereo-free key.
    """
    what = f"entity {inchikey}"
    if status == 404:
        return None
    if status != 200:
        _raise_for_status(smiles, inchikey, status, body, what, not_found_ok=True)
    data = _decode_json_object(smiles, inchikey, status, content_type, body, what)
    if "kingdom" not in data and (data.get("error") is not None or data.get("status") is not None):
        # Mirror-style error document: the origin's answer wrapped as {"error", "status"}.
        try:
            code: int | None = int(data.get("status"))
        except (TypeError, ValueError):
            code = None
        if code == 404 or str(data.get("error", "")).strip().lower() == "not found":
            return None
        retryable = code is not None and (code >= 500 or code == 429)
        hint = " (rate limit: 10 GET/s, 12 POST/min)" if code == 429 else ""
        raise ClassyFireResponseError(
            smiles,
            f"HTTP {status} with an error document for {what}{hint}: {str(data.get('error'))[:160]!r}",
            status=code or status,
            retryable=retryable,
            inchikey=inchikey,
        )
    try:
        entity = validate_entity(data)
    except (TypeError, ValueError) as exc:
        raise ClassyFireResponseError(
            smiles, f"unexpected entity shape for {what}: {exc}", status=status, retryable=False, inchikey=inchikey
        ) from exc
    answered = entity["inchikey"]
    match = entity_match(inchikey, answered)
    if match == MATCH_STEREO_FREE and flat_inchikey is not None:
        match = entity_match(inchikey, answered, flat_inchikey())
    if match is None:
        raise ClassyFireResponseError(
            smiles,
            f"ClassyFire answered entity {answered} to a request for {inchikey}",
            status=status,
            retryable=False,
            inchikey=inchikey,
        )
    return entity


def parse_query_submission(smiles: str, inchikey: str, status: int, content_type: str, body: bytes) -> int:
    """Query ``id`` from the answer of ``POST /queries.json``.

    ``200`` / ``201`` with a JSON object holding an integer ``id`` is accepted. ``5xx`` / ``429``
    are retryable (the origin answered ``500`` to every submission on 2026-09-23); ``400`` /
    ``422`` mean the input was rejected and are not retried.
    """
    what = f"query submission for {inchikey}"
    if status not in (200, 201):
        _raise_for_status(smiles, inchikey, status, body, what, not_found_ok=False)
    data = _decode_json_object(smiles, inchikey, status, content_type, body, what)
    query_id = data.get("id")
    if isinstance(query_id, bool) or not isinstance(query_id, int):
        raise ClassyFireResponseError(
            smiles, f"{what}: answer lacks an integer id: {data!r}", status=status, retryable=False, inchikey=inchikey
        )
    return query_id


def parse_query_response(
    smiles: str, inchikey: str, query_id: int, status: int, content_type: str, body: bytes
) -> tuple[str, dict[str, Any] | None, list[Any]]:
    """``(classification_status, entity or None, invalid_entities)`` from ``GET /queries/{id}.json``.

    The entity is the element of ``entities`` whose ``inchikey`` is the requested one (a query
    may hold several structures). A ``404`` means the query does not exist and is not retried.
    """
    what = f"query {query_id}"
    if status != 200:
        _raise_for_status(smiles, inchikey, status, body, what, not_found_ok=False)
    data = _decode_json_object(smiles, inchikey, status, content_type, body, what)
    state = data.get("classification_status")
    if not isinstance(state, str):
        raise ClassyFireResponseError(
            smiles, f"{what}: answer lacks classification_status: {data!r}", status=status, retryable=False, inchikey=inchikey
        )
    entities = data.get("entities") or []
    invalid = data.get("invalid_entities") or []
    if not isinstance(entities, list) or not isinstance(invalid, list):
        raise ClassyFireResponseError(
            smiles, f"{what}: entities / invalid_entities must be lists", status=status, retryable=False, inchikey=inchikey
        )
    match: dict[str, Any] | None = None
    for raw in entities:
        if not isinstance(raw, dict):
            continue
        try:
            key = normalize_inchikey(raw.get("inchikey"))
        except (TypeError, ValueError):
            continue
        if key == inchikey:
            try:
                match = validate_entity(raw)
            except (TypeError, ValueError) as exc:
                raise ClassyFireResponseError(
                    smiles, f"unexpected entity shape in {what}: {exc}", status=status, retryable=False, inchikey=inchikey
                ) from exc
            break
    return state, match, invalid


# ------------------------------------------------------------------------------ transport


def urllib_transport(method: str, url: str, timeout_s: float, body: bytes | None = None) -> HttpResponse:
    """Default transport with the stdlib; HTTP errors are answers, not exceptions."""
    headers = {"User-Agent": _user_agent(), "Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, method=method.upper(), headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, resp_headers, resp.read()
    except urllib.error.HTTPError as exc:
        resp_headers = {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
        return exc.code, resp_headers, exc.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ClassyFireTransportError("", f"{type(exc).__name__}: {exc}") from exc


def inchikey_from_smiles(smiles: str) -> str:
    """Standard InChIKey of a SMILES with RDKit; ``ClassyFireError`` when RDKit cannot parse it.

    RDKit is imported here so that the rest of the module (and the pre-flight) works without
    it; a missing package is reported by ``check_classyfire_health`` before any run.
    """
    try:
        from rdkit import Chem, rdBase
    except ImportError as exc:  # pragma: no cover - guarded by the pre-flight
        raise RuntimeError(
            "ClassyFire needs RDKit to compute InChIKeys; it is installed with the environment "
            "(environment.yml / workflow/envs/classyfire.yaml). Nothing is pip-installed at run time."
        ) from exc
    with rdBase.BlockLogs():
        mol = Chem.MolFromSmiles(smiles)
        if mol is None:
            raise ClassyFireError(
                smiles, "RDKit could not parse the SMILES, no InChIKey; nothing was sent to ClassyFire"
            )
        wildcards = sum(1 for atom in mol.GetAtoms() if atom.GetAtomicNum() == 0)
        if wildcards:
            # RDKit parses `[*]`, but an InChI has no wildcard atom: there is no key to look up.
            raise ClassyFireError(
                smiles, f"{incomplete_reason(wildcards)}; nothing was sent to ClassyFire"
            )
        key = Chem.MolToInchiKey(mol)
    if not key or not INCHIKEY_RE.match(key):
        raise ClassyFireError(
            smiles,
            "RDKit parsed the SMILES but InChI gave no valid InChIKey for it; nothing was sent to ClassyFire",
        )
    return key


def stereo_free_inchikey_from_smiles(smiles: str) -> str:
    """Standard InChIKey of the structure of a SMILES with its stereochemistry removed (RDKit's ``RemoveStereochemistry``, then InChI).

    It is the key a stereo-free ClassyFire answer must have to be the same compound without stereochemistry (:func:`entity_match`): a
    structure that also has a charge or isotope layer gets a second block other than ``UHFFFAOYSA``, which no flat entity can match.
    """
    try:
        from rdkit import Chem, rdBase
    except ImportError as exc:  # pragma: no cover - guarded by the pre-flight
        raise RuntimeError(
            "ClassyFire needs RDKit to compute InChIKeys; it is installed with the environment "
            "(environment.yml / workflow/envs/classyfire.yaml). Nothing is pip-installed at run time."
        ) from exc
    with rdBase.BlockLogs():
        mol = Chem.MolFromSmiles(smiles)
        if mol is None:
            raise ClassyFireError(smiles, "RDKit could not parse the SMILES, no InChIKey; nothing was sent to ClassyFire")
        Chem.RemoveStereochemistry(mol)
        key = Chem.MolToInchiKey(mol)
    if not key or not INCHIKEY_RE.match(key):
        raise ClassyFireError(
            smiles, "RDKit parsed the SMILES but InChI gave no valid InChIKey for its stereo-free form; nothing was sent to ClassyFire"
        )
    return key


# ------------------------------------------------------------------------------ client


class ClassyFireClient:
    """InChIKey lookup on the mirror, then the origin; optional query submission; disk cache.

    ``transport``, ``sleep``, ``clock``, ``inchikey_fn`` and ``flat_inchikey_fn`` are injectable so the tests never
    touch the network or need RDKit. ``flat_inchikey_fn`` gives the stereo-free InChIKey of a SMILES (T462): left out, it is RDKit's when
    ``inchikey_fn`` is RDKit's too (the production case) and unused when a caller injects its own ``inchikey_fn``.
    """

    def __init__(
        self,
        config: ClassyFireConfig | None = None,
        *,
        transport: Transport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        inchikey_fn: Callable[[str], str] | None = None,
        flat_inchikey_fn: Callable[[str], str] | None = None,
    ) -> None:
        self.config = config or ClassyFireConfig()
        # Resolved at construction so tests can patch ``urllib_transport`` on the module.
        self._transport = transport or urllib_transport
        self._sleep = sleep
        self._clock = clock
        self._inchikey = inchikey_fn or inchikey_from_smiles
        self._flat_inchikey = flat_inchikey_fn or (stereo_free_inchikey_from_smiles if inchikey_fn is None else None)
        self._next_allowed_at = 0.0
        self._last_submit_at: float | None = None
        self._down_hosts: set[str] = set()
        self._submissions_unavailable: str | None = None
        self.requests_sent = 0
        self.cache_hits = 0
        self.queries_submitted = 0
        # The response that held each InChIKey's classification, by InChIKey (T452): taken by ``classify`` into the result.
        self._traces: dict[str, dict[str, Any]] = {}

    # ------------------------------------------------------------------ cache
    def _cache_path(self, inchikey: str) -> Path:
        key = hashlib.sha256(f"classyfire\n{inchikey}".encode()).hexdigest()
        return self.config.cache_dir / key[:2] / f"{key}.json"

    def _read_cache(self, smiles: str, inchikey: str) -> ClassyFireResult | None:
        path = self._cache_path(inchikey)
        if not path.is_file():
            return None
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            if record.get("inchikey") != inchikey:
                return None
            entity = validate_entity(record.get("entity"))
            matched_on = record.get("matched_on")
            if matched_on is None:
                # An entry written before T462 holds the entity of the key asked for and no ``matched_on``: not recorded, never inferred.
                if entity["inchikey"] != inchikey:
                    return None
            elif matched_on not in CLASSYFIRE_MATCHED_ON or entity_match(inchikey, entity["inchikey"]) != matched_on:
                return None
            if record.get("entity_inchikey") not in (None, entity["inchikey"]):
                return None
            response = record.get("response")
            if not isinstance(response, dict):
                # A cache entry written before T452 kept the entity, not the response it came in: no hash, said so.
                response = rest_response(
                    "ClassyFire",
                    source=str(record["source"]),
                    http_status=None,
                    headers=None,
                    body=None,
                    service_version=entity["classification_version"],
                    retrieved_at=str(record["retrieved_at"]),
                    note="answered from a cache entry written before FunSuite recorded the response hash",
                )
            return self._result(
                smiles,
                entity,
                source=str(record["source"]),
                via=str(record["via"]),
                retrieved_at=str(record["retrieved_at"]),
                from_cache=True,
                response=response,
                query_inchikey=inchikey,
                matched_on=matched_on,
            )
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.warning("ClassyFire: ignoring unreadable cache entry %s (%s)", path, exc)
            return None

    def _write_cache(self, result: ClassyFireResult, entity: dict[str, Any]) -> None:
        path = self._cache_path(result.inchikey)
        record = {
            "inchikey": result.inchikey,
            "entity_inchikey": result.entity_inchikey,
            "matched_on": result.matched_on,
            "smiles": result.smiles,
            "source": result.source,
            "via": result.via,
            "retrieved_at": result.retrieved_at,
            "response": result.response,
            "entity": entity,
        }
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
            tmp.write_text(json.dumps(record, indent=2), encoding="utf-8")
            os.replace(tmp, path)  # atomic: concurrent Snakemake jobs share the cache
        except OSError as exc:
            logger.warning("ClassyFire: could not write cache entry %s (%s)", path, exc)

    @staticmethod
    def _result(
        smiles: str,
        entity: dict[str, Any],
        *,
        source: str,
        via: str,
        retrieved_at: str,
        from_cache: bool,
        response: dict[str, Any] | None = None,
        query_inchikey: str | None = None,
        matched_on: str | None = None,
    ) -> ClassyFireResult:
        """The result of one entity. ``query_inchikey`` is the key asked for (``None``: the entity's own, as when the answer was exact);
        ``matched_on`` is how the entity relates to it (``None``: not recorded)."""

        def node(value: dict[str, str] | None) -> ChemOntNode | None:
            return ChemOntNode(**value) if value else None

        return ClassyFireResult(
            smiles=smiles,
            inchikey=query_inchikey or entity["inchikey"],
            entity_inchikey=entity["inchikey"],
            matched_on=matched_on,
            classification_version=entity["classification_version"],
            kingdom=node(entity["kingdom"]),
            superclass=node(entity["superclass"]),
            chem_class=node(entity["class"]),
            subclass=node(entity["subclass"]),
            direct_parent=node(entity["direct_parent"]),
            intermediate_nodes=tuple(ChemOntNode(**n) for n in entity["intermediate_nodes"]),
            alternative_parents=tuple(ChemOntNode(**n) for n in entity["alternative_parents"]),
            molecular_framework=entity["molecular_framework"],
            substituents=tuple(entity["substituents"]),
            description=entity["description"],
            entity_smiles=entity["smiles"],
            source=source,
            via=via,
            retrieved_at=retrieved_at,
            from_cache=from_cache,
            response=response,
        )

    # ---------------------------------------------------------------- network
    def _respect_rate(self) -> None:
        wait = self._next_allowed_at - self._clock()
        if wait > 0:
            self._sleep(wait)

    def _request(self, method: str, url: str, body: bytes | None = None) -> HttpResponse:
        """One rate-limited HTTP request; a failed connection is a ``ClassyFireTransportError``."""
        self._respect_rate()
        rps = self.config.requests_per_second
        self._next_allowed_at = self._clock() + (1.0 / rps if rps > 0 else 0.0)
        self.requests_sent += 1
        return self._transport(method, url, self.config.timeout_s, body)

    def _with_retries(self, smiles: str, inchikey: str, describe: str, request: Callable[[], Any]) -> Any:
        """Bounded attempts of ``request``: transport errors and retryable answers are retried.

        Raises ``ClassyFireTransportError`` when no attempt got an HTTP answer at all,
        ``ClassyFireError`` otherwise.
        """
        last_error: ClassyFireError | None = None
        transport_only = True
        for attempt in range(1, self.config.max_retries + 1):
            try:
                return request()
            except ClassyFireTransportError as exc:
                last_error = ClassyFireTransportError(smiles, str(exc), inchikey=inchikey, attempts=attempt)
            except ClassyFireResponseError as exc:
                transport_only = False
                exc.attempts = attempt
                last_error = exc
                if not exc.retryable:
                    break
            if attempt < self.config.max_retries:
                backoff = min(2.0 ** (attempt - 1), MAX_BACKOFF_S)
                logger.warning(
                    "ClassyFire attempt %d/%d failed for %s (%s); retrying in %.0fs",
                    attempt, self.config.max_retries, describe, last_error, backoff,
                )
                self._sleep(backoff)
        assert last_error is not None
        error_cls = ClassyFireTransportError if transport_only else ClassyFireError
        raise error_cls(
            smiles,
            f"ClassyFire gave no usable answer for {describe} after {last_error.attempts} attempt(s): {last_error}",
            inchikey=inchikey,
            attempts=last_error.attempts,
            status=last_error.status,
        )

    def _fetch_entity(self, host: str, smiles: str, inchikey: str) -> dict[str, Any] | None:
        url = self.config.entity_url(host, inchikey)
        status, headers, body = self._request("GET", url)
        flat = (lambda: self._flat_inchikey(smiles)) if self._flat_inchikey is not None else None  # asked only of a stereo-free answer
        entity = parse_entity_response(smiles, inchikey, status, headers.get("content-type", ""), body, flat_inchikey=flat)
        if entity is not None:
            self._traces[inchikey] = self._trace(host, status, headers, body, entity)
        return entity

    def _lookup(self, smiles: str, inchikey: str) -> tuple[dict[str, Any] | None, str | None]:
        """``(entity, host)`` from the first host that holds the InChIKey; ``(None, None)`` on miss.

        A host that never answers (transport error on every attempt) is marked down for the
        rest of this client's life and skipped afterwards. Raises ``ClassyFireTransportError``
        when every configured host is down.

        A host that answers the entity of the structure WITHOUT its stereochemistry (T462, ``stereo_free_inchikey``) is not the end of the
        lookup: that answer is kept and the next host is asked, because an exact entity is better when one holds it (the Fiehn mirror keeps
        one entity per skeleton, while the origin holds the entity of the stereo key). It is returned, with its response record, when no
        host holds the exact one; a miss then never reaches the query submission.
        """
        hosts = self.config.hosts()
        last_transport: ClassyFireTransportError | None = None
        held: tuple[dict[str, Any], str, dict[str, Any] | None] | None = None
        for host in hosts:
            if host in self._down_hosts:
                continue
            try:
                entity = self._with_retries(
                    smiles, inchikey, f"entity {inchikey} at {host}",
                    lambda host=host: self._fetch_entity(host, smiles, inchikey),
                )
            except ClassyFireTransportError as exc:
                self._down_hosts.add(host)
                last_transport = exc
                logger.warning(
                    "ClassyFire: %s is unreachable; it is not asked again during this run (%s)", host, exc
                )
                continue
            if entity is None:
                continue
            if entity_match(inchikey, entity["inchikey"]) == MATCH_EXACT:
                return entity, host
            trace = self._traces.pop(inchikey, None)
            if held is None:
                held = (entity, host, trace)
        if held is not None:
            entity, host, trace = held
            if trace is not None:
                self._traces[inchikey] = trace
            return entity, host
        if all(host in self._down_hosts for host in hosts):
            assert last_transport is not None
            raise ClassyFireTransportError(
                smiles,
                f"every ClassyFire host is unreachable ({', '.join(hosts)}): {last_transport}",
                inchikey=inchikey,
                attempts=last_transport.attempts,
            )
        return None, None

    @staticmethod
    def _trace(host: str, status: int, headers: dict[str, str], body: bytes, entity: dict[str, Any]) -> dict[str, Any]:
        """The ``RestResponse`` of the answer that held ``entity`` (T452): the SHA-256 of ``body`` as received, its size, the ``Server``
        header and the ``classification_version`` the entity states."""
        return rest_response(
            "ClassyFire",
            source=host,
            http_status=status,
            headers=headers,
            body=body,
            service_version=entity.get("classification_version"),
            retrieved_at=None,
        )

    def _post_query(self, smiles: str, inchikey: str) -> int:
        payload = json.dumps({"label": QUERY_LABEL, "query_input": smiles, "query_type": "STRUCTURE"}).encode()
        status, headers, body = self._request("POST", self.config.queries_url(), payload)
        return parse_query_submission(smiles, inchikey, status, headers.get("content-type", ""), body)

    def _get_query(self, smiles: str, inchikey: str, query_id: int) -> tuple[str, dict[str, Any] | None, list[Any]]:
        status, headers, body = self._request("GET", self.config.query_url(query_id))
        answer = parse_query_response(smiles, inchikey, query_id, status, headers.get("content-type", ""), body)
        if answer[0] == QUERY_DONE and answer[1] is not None:
            self._traces[inchikey] = self._trace(self.config.endpoint, status, headers, body, answer[1])
        return answer

    def _submit_and_poll(self, smiles: str, inchikey: str) -> dict[str, Any]:
        """``POST /queries.json`` then poll ``GET /queries/{id}.json`` until ``Done`` (bounded).

        A submission that fails without an HTTP answer or with ``5xx`` after the bounded attempts
        marks submissions unavailable for the rest of this client's life (the remaining unknown
        structures are reported as not submitted instead of each waiting through the retries).
        """
        if self._submissions_unavailable is not None:
            raise ClassyFireError(
                smiles,
                f"no ClassyFire entity for InChIKey {inchikey}; not submitted: query submission at "
                f"{self.config.endpoint} is unavailable ({self._submissions_unavailable})",
                inchikey=inchikey,
            )
        if self._last_submit_at is not None:
            wait = self._last_submit_at + QUERY_SUBMIT_SPACING_S - self._clock()
            if wait > 0:
                self._sleep(wait)
        try:
            query_id = self._with_retries(
                smiles, inchikey, f"query submission for {inchikey}", lambda: self._post_query(smiles, inchikey)
            )
        except ClassyFireError as exc:
            if exc.status is None or exc.status >= 500 or exc.status == 429:
                self._submissions_unavailable = str(exc)
            raise
        self._last_submit_at = self._clock()
        self.queries_submitted += 1
        logger.info("ClassyFire: submitted query %d for %s (%s)", query_id, inchikey, smiles)

        deadline = self._clock() + self.config.poll_timeout_s
        while True:
            state, entity, invalid = self._with_retries(
                smiles, inchikey, f"query {query_id}", lambda: self._get_query(smiles, inchikey, query_id)
            )
            if state == QUERY_DONE:
                if entity is not None:
                    return entity
                detail = f"; invalid_entities: {json.dumps(invalid)[:200]}" if invalid else ""
                raise ClassyFireError(
                    smiles,
                    f"ClassyFire query {query_id} finished without classifying InChIKey {inchikey}{detail}",
                    inchikey=inchikey,
                    attempts=1,
                    status=200,
                )
            if self._clock() >= deadline:
                raise ClassyFireError(
                    smiles,
                    f"ClassyFire query {query_id} still '{state}' after {self.config.poll_timeout_s:.0f}s "
                    f"(classyfire.poll_timeout_s); InChIKey {inchikey} left unclassified",
                    inchikey=inchikey,
                    attempts=1,
                    status=200,
                )
            self._sleep(self.config.poll_interval_s)

    # ----------------------------------------------------------------- public
    def classify(self, smiles: str) -> ClassyFireResult:
        """Classification of one SMILES (cache first). Raises ``ClassyFireError`` on failure."""
        smiles = smiles.strip()
        if not smiles:
            raise ClassyFireError(smiles, "empty SMILES")
        _, fragments = split_wildcard([smiles])
        if fragments:
            raise ClassyFireError(smiles, f"{fragments[smiles]}; nothing was sent to ClassyFire")
        inchikey = self._inchikey(smiles)
        cached = self._read_cache(smiles, inchikey)
        if cached is not None:
            self.cache_hits += 1
            return cached
        entity, host = self._lookup(smiles, inchikey)
        via = "entity"
        if entity is None:
            if not self.config.submit_queries:
                raise ClassyFireError(
                    smiles,
                    f"no ClassyFire entity for InChIKey {inchikey} on {', '.join(self.config.hosts())} "
                    "(query submission disabled: classyfire.submit_queries = false)",
                    inchikey=inchikey,
                    attempts=1,
                    status=404,
                )
            if self.config.endpoint in self._down_hosts:
                # Not a transport error: the mirror still answers, so the run goes on.
                raise ClassyFireError(
                    smiles,
                    f"no ClassyFire entity for InChIKey {inchikey} on {self.config.mirror or 'the mirror'}; "
                    f"not submitted: the origin {self.config.endpoint} that accepts query submissions "
                    "is unreachable",
                    inchikey=inchikey,
                )
            entity = self._submit_and_poll(smiles, inchikey)
            host, via = self.config.endpoint, "query"
        assert host is not None
        retrieved_at = datetime.now(timezone.utc).isoformat()
        trace = self._traces.pop(inchikey, None)
        if trace is not None:
            trace["retrieved_at"] = retrieved_at
        matched_on = entity_match(inchikey, entity["inchikey"])
        assert matched_on is not None  # parse_entity_response / parse_query_response refuse any other entity
        result = self._result(
            smiles, entity, source=host, via=via, retrieved_at=retrieved_at, from_cache=False, response=trace,
            query_inchikey=inchikey, matched_on=matched_on,
        )
        if result.stereo_free:
            logger.info(
                "ClassyFire: %s answered the entity %s (no stereochemistry) for %s; accepted, flagged stereo_free_inchikey",
                host, entity["inchikey"], inchikey,
            )
        self._write_cache(result, entity)
        return result

    def classify_many(
        self, smiles_iterable: Iterable[str]
    ) -> tuple[dict[str, ClassyFireResult], list[dict[str, Any]]]:
        """Classify each *unique* SMILES once; failures are returned, never raised.

        Returns ``({smiles: result}, [{"stage": "classyfire", "smiles", "inchikey", "message",
        "attempts", "http_status"}])``. A SMILES that failed is absent from the mapping. Once
        every configured host is unreachable, the remaining uncached SMILES of this call are not
        attempted and are reported with ``attempts: 0``; cached answers are still served. A SMILES
        with a wildcard atom (T113) is never looked up, cached or submitted: it is reported first,
        with the reason as its message, ``withheld: true`` and ``attempts: 0``.
        """
        results: dict[str, ClassyFireResult] = {}
        failures: list[dict[str, Any]] = []
        unreachable: str | None = None
        whole, fragments = split_wildcard(unique_smiles(smiles_iterable))
        for smiles, reason in fragments.items():
            logger.warning("ClassyFire: %s: %s; not sent", smiles, reason)
            failures.append(
                {
                    "stage": "classyfire",
                    "smiles": smiles,
                    "inchikey": None,
                    "message": f"{reason}; nothing was sent to ClassyFire",
                    "attempts": 0,
                    "http_status": None,
                    "withheld": True,
                }
            )
        for smiles in whole:
            if unreachable is not None:
                try:
                    inchikey = self._inchikey(smiles)
                    cached = self._read_cache(smiles, inchikey)
                except ClassyFireError as exc:
                    inchikey, cached = None, None
                    failures.append(self._failure(exc))
                    continue
                if cached is not None:
                    self.cache_hits += 1
                    results[smiles] = cached
                    continue
                failures.append(
                    {
                        "stage": "classyfire",
                        "smiles": smiles,
                        "inchikey": inchikey,
                        "message": f"not attempted: every ClassyFire host is unreachable ({unreachable})",
                        "attempts": 0,
                        "http_status": None,
                    }
                )
                continue
            try:
                results[smiles] = self.classify(smiles)
            except ClassyFireError as exc:
                if isinstance(exc, ClassyFireTransportError):
                    unreachable = str(exc)
                    logger.warning(
                        "ClassyFire: no host answers; the remaining uncached SMILES of this run are not attempted (%s)",
                        exc,
                    )
                else:
                    logger.warning("ClassyFire: %s: %s", smiles, exc)
                failures.append(self._failure(exc))
        return results, failures

    @staticmethod
    def _failure(exc: ClassyFireError) -> dict[str, Any]:
        return {
            "stage": "classyfire",
            "smiles": exc.smiles,
            "inchikey": exc.inchikey,
            "message": str(exc),
            "attempts": exc.attempts,
            "http_status": exc.status,
        }


def run_classyfire(smiles_list: Iterable[str], client: ClassyFireClient) -> dict[str, Any]:
    """Standalone ``funsuite classyfire`` payload: one entry per unique SMILES plus failures."""
    results, failures = client.classify_many(smiles_list)
    return {
        "tool": "classyfire",
        "mirror": client.config.mirror or None,
        "endpoint": client.config.endpoint or None,
        "submit_queries": client.config.submit_queries,
        "results": [r.to_dict() for r in results.values()],
        "failures": failures,
        "requests_sent": client.requests_sent,
        "cache_hits": client.cache_hits,
        "queries_submitted": client.queries_submitted,
    }


# ------------------------------------------------------------------------------ pre-flight


def _url_ok(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def check_classyfire_health(config: ClassyFireConfig | None = None) -> dict[str, Any]:
    """Readiness of the REST adapter without touching the network.

    ClassyFire installs nothing locally: the check verifies that RDKit (InChIKeys) is
    importable, that each configured host is an ``http(s)`` URL with a host name, and that the
    cache directory (or its nearest existing parent) is writable. Reachability is only known at
    run time, where a failed call leaves the ``classyfire_*`` fields ``null`` with the reason in
    ``metadata.classyfire_warnings``; ``funsuite setup`` probes it once at installation time
    (:func:`check_classyfire_reachability`).
    """
    status: dict[str, Any] = {
        "name": "classyfire",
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
            "Missing Python package: rdkit (ClassyFire keys structures by InChIKey). It is installed "
            "when the environment is created from environment.yml (conda-forge rdkit), "
            "workflow/envs/classyfire.yaml or workflow/envs/bgc_mac_map.yaml (Chemical Classification rule); nothing "
            "is pip-installed at run time."
        )
    try:
        cfg = config or ClassyFireConfig()
    except ValueError as exc:
        status["ready"] = False
        status["errors"].append(f"Invalid classyfire configuration: {exc}")
        return status
    for label, url in (("mirror", cfg.mirror), ("endpoint", cfg.endpoint)):
        if not url:
            status["assets"][label] = None  # host disabled on purpose
            continue
        ok = _url_ok(url)
        status["assets"][label] = ok
        if not ok:
            status["ready"] = False
            status["errors"].append(
                f"classyfire.{label} must be an http(s) URL with a host, got {url!r} "
                f"(defaults: mirror {DEFAULT_MIRROR}, endpoint {DEFAULT_ENDPOINT})."
            )
    probe = cfg.cache_dir
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    cache_ok = probe.is_dir() and os.access(probe, os.W_OK)
    status["assets"]["cache_dir"] = cache_ok
    if not cache_ok:
        status["ready"] = False
        status["errors"].append(
            f"ClassyFire cache directory {cfg.cache_dir} is not writable (nearest existing parent: "
            f"{probe}); set classyfire.cache_dir / --classyfire-cache-dir to a writable location."
        )
    return status


def check_classyfire_reachability(
    config: ClassyFireConfig | None = None, *, transport: Transport | None = None, timeout_s: float = 15.0
) -> dict[str, dict[str, Any]]:
    """One ``GET /entities/<aspirin>.json`` per configured host: ``{host: {reachable, status, message}}``.

    Installation-time information for ``funsuite setup`` (the Mandatory Rule allows network
    access there, never at pre-flight or run time). Nothing is cached or downloaded.
    """
    cfg = config or ClassyFireConfig()
    send = transport or urllib_transport
    report: dict[str, dict[str, Any]] = {}
    for host in cfg.hosts():
        url = cfg.entity_url(host, PROBE_INCHIKEY)
        try:
            status, headers, body = send("GET", url, timeout_s, None)
            entity = parse_entity_response("", PROBE_INCHIKEY, status, headers.get("content-type", ""), body)
        except ClassyFireTransportError as exc:
            report[host] = {"reachable": False, "status": None, "message": f"unreachable: {exc}"}
            continue
        except ClassyFireResponseError as exc:
            report[host] = {"reachable": True, "status": exc.status, "message": f"answered but not usable: {exc}"}
            continue
        if entity is None:
            report[host] = {"reachable": True, "status": status, "message": "answered, aspirin entity not held"}
        else:
            report[host] = {
                "reachable": True,
                "status": status,
                "message": f"answered (classification_version {entity['classification_version']})",
            }
    return report
