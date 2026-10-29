"""antiSMASH's active-site finder as integrity evidence (T534; ``docs/bgc_annotate.md`` §7.1 and §16.9).

``antismash.modules.active_site_finder`` (``--asf``; antiSMASH 8.0.4) writes, for each domain it checked, a list of sentences into the
JSON: ``pairings`` is ``[[domain_id, [sentence, ...]], ...]``. ``antismash_harvest`` has always kept them whole as one
``antismash_active_site`` row per domain (T267). This module turns the residue checks among them into an integrity state per domain, the
``integrity_status`` row ``catalytic_integrity`` writes for the domains its rules cover (T277), so that reconciliation reads the PKS-type
domains of a BGC beside them (the finder checks no NRPS domain: an A, C or T domain stays ``not_assessed``).

Nothing is guessed. ``antismash_asf_messages.yaml`` lists every sentence the finder can write (the format strings of the twelve analyses
of ``analysis.py``, copied once) with the domain it is written on and what it means: a residue ``check`` (a state), an ``inconclusive``
check (``not_assessed``), a ``prediction`` of a specificity or a stereochemistry (no state) or a sentence recognised and left to another
annotator (``not_ingested``). A sentence the table does not know, or one written on a domain the table does not list it for, stops the
harvest with :class:`UnrecognisedActiveSiteMessage`: antiSMASH has changed the finder, and a silent skip would hide a lost catalytic
residue.

The state of a domain is the most severe of its checks (degraded, then not_assessed, then competent: the order of the policies'
``integrity.severity``). The ``scaffold matched <motif>`` half of a KS or AT sentence is not part of it: it is the qualifier
``scaffold_matched`` of the row.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import cache
from importlib import resources
from typing import Any

from ..step_reports import ReportInputError

#: The package data file of the table (``antismash_asf_messages.yaml``).
MESSAGES_FILE = "antismash_asf_messages.yaml"
#: The module of the antiSMASH JSON that holds the finder's pairings, and its name in the harvest map.
ASF_MODULE = "antismash.modules.active_site_finder"
#: What a sentence can be (documented in the table's header).
KINDS = ("check", "inconclusive", "prediction", "not_ingested")
#: The states a domain's integrity row can carry, most severe first (the policies' ``integrity.severity`` without ``truncated_model``,
#: which only a residue alignment to a model's extent gives).
STATES = ("degraded", "not_assessed", "competent")
#: ``{name}`` in a message template: the bool Python wrote.
_PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
_BOOL = {"True": True, "False": False}


class UnrecognisedActiveSiteMessage(ReportInputError):
    """A sentence of antiSMASH's active-site finder that ``antismash_asf_messages.yaml`` does not list for its domain."""


@dataclass(frozen=True)
class AsfMessage:
    """One sentence of the finder: the domain it is written on, the analysis that writes it, what it means and the pattern that reads it."""

    domain: str
    analysis: str
    template: str
    kind: str
    pattern: re.Pattern[str]
    site: str | None = None
    state_from: str | None = None
    scaffold_motif: str | None = None
    scaffold_from: str | None = None
    reason: str | None = None


@dataclass(frozen=True)
class AsfTable:
    """The parsed ``antismash_asf_messages.yaml``."""

    version: str
    antismash_version: str
    sha256: str
    method_name: str
    domains: Mapping[str, tuple[AsfMessage, ...]]

    def messages(self) -> tuple[AsfMessage, ...]:
        return tuple(message for entries in self.domains.values() for message in entries)


def parse_table(raw: Any, sha256: str) -> AsfTable:
    """Check the table (a broken one is a programming error of the card that edited it: ``ValueError``) and compile its patterns."""
    if not isinstance(raw, Mapping) or not isinstance(raw.get("domains"), Mapping):
        raise ValueError(f"{MESSAGES_FILE}: expected a mapping with a 'domains' section")
    for key in ("version", "antismash_version", "method_name"):
        if not str(raw.get(key) or "").strip():
            raise ValueError(f"{MESSAGES_FILE}: no {key}")
    domains: dict[str, tuple[AsfMessage, ...]] = {}
    seen: set[tuple[str, str]] = set()
    for domain, entries in raw["domains"].items():
        compiled = []
        for entry in entries or ():
            template = str(entry.get("message") or "")
            kind = entry.get("kind")
            where = f"{MESSAGES_FILE}: {domain}: {template!r}"
            if not template or kind not in KINDS:
                raise ValueError(f"{where}: a message and a kind of {KINDS}")
            if (domain, template) in seen:
                raise ValueError(f"{where}: listed twice")
            seen.add((domain, template))
            names = _PLACEHOLDER.findall(template)
            pattern = re.compile(
                "".join(
                    f"(?P<{part[1:-1]}>True|False)" if _PLACEHOLDER.fullmatch(part) else re.escape(part)
                    for part in re.split(r"(\{[a-z_]+\})", template)
                )
            )
            state_from, scaffold = entry.get("state_from"), entry.get("scaffold") or {}
            if kind == "check":
                if state_from not in names or not entry.get("site"):
                    raise ValueError(f"{where}: a check names its site and the placeholder its state comes from")
            elif state_from is not None:
                raise ValueError(f"{where}: only a check has a state_from")
            if kind == "inconclusive" and not entry.get("site"):
                raise ValueError(f"{where}: an inconclusive check names its site")
            if kind == "not_ingested" and not str(entry.get("reason") or "").strip():
                raise ValueError(f"{where}: a sentence that is not ingested states its reason")
            if scaffold and (kind != "check" or scaffold.get("from") not in names or not scaffold.get("motif")):
                raise ValueError(f"{where}: a scaffold belongs to a check and names its motif and its placeholder")
            compiled.append(
                AsfMessage(
                    domain=str(domain),
                    analysis=str(entry.get("analysis") or ""),
                    template=template,
                    kind=str(kind),
                    pattern=pattern,
                    site=str(entry["site"]) if entry.get("site") else None,
                    state_from=str(state_from) if state_from else None,
                    scaffold_motif=str(scaffold["motif"]) if scaffold else None,
                    scaffold_from=str(scaffold["from"]) if scaffold else None,
                    reason=" ".join(str(entry["reason"]).split()) if entry.get("reason") else None,
                )
            )
        domains[str(domain)] = tuple(compiled)
    return AsfTable(
        version=str(raw["version"]),
        antismash_version=str(raw["antismash_version"]),
        sha256=sha256,
        method_name=str(raw["method_name"]),
        domains=domains,
    )


@cache
def load_table() -> AsfTable:
    """The package's table, read and checked once."""
    import yaml  # PyYAML is a base dependency; imported here so that importing this module reads no file

    text = resources.files(__package__).joinpath(MESSAGES_FILE).read_text(encoding="utf-8")
    return parse_table(yaml.safe_load(text), hashlib.sha256(text.encode("utf-8")).hexdigest())


@dataclass(frozen=True)
class ReadMessage:
    """One sentence as the table reads it: its entry, the state it gives (``None``: a prediction or a sentence not ingested) and the
    bools it carries."""

    text: str
    entry: AsfMessage
    state: str | None
    values: Mapping[str, bool]

    @property
    def scaffold_matched(self) -> bool | None:
        return self.values[self.entry.scaffold_from] if self.entry.scaffold_from else None


@dataclass(frozen=True)
class DomainReading:
    """What the finder said about one domain: every sentence read, and the domain's state (``None``: it gave no residue check, so no
    integrity row)."""

    domain: str
    messages: tuple[ReadMessage, ...]
    state: str | None
    lost_sites: tuple[str, ...] = field(default=())

    @property
    def counts_for_integrity(self) -> bool:
        return self.state is not None


def read_message(table: AsfTable, domain: str, text: str, *, where: str = "", antismash_version: str | None = None) -> ReadMessage:
    """Read one sentence written on ``domain`` (an ``aSDomain`` name, or ``p450``). Raises :class:`UnrecognisedActiveSiteMessage`."""
    for entry in table.domains.get(domain, ()):
        found = entry.pattern.fullmatch(text)
        if found is None:
            continue
        values = {name: _BOOL[value] for name, value in found.groupdict().items()}
        state = None
        if entry.kind == "check":
            state = "competent" if values[str(entry.state_from)] else "degraded"
        elif entry.kind == "inconclusive":
            state = "not_assessed"
        return ReadMessage(text, entry, state, values)
    known = [entry.template for entry in table.domains.get(domain, ())]
    raise UnrecognisedActiveSiteMessage(
        f"antiSMASH's active-site finder wrote the sentence {text!r} on the domain {domain!r}"
        + (f" ({where})" if where else "")
        + f", which {MESSAGES_FILE} (version {table.version}, written for antiSMASH {table.antismash_version}) does not list"
        + (f" for it (it lists: {'; '.join(known)})" if known else f" ({domain!r} is a domain the table lists no sentence for)")
        + (f"; this run is antiSMASH {antismash_version}" if antismash_version else "")
        + ". antiSMASH has changed the finder or the JSON is not antiSMASH's: compare antismash/modules/active_site_finder/analysis.py "
        "with the table and extend it before this run is harvested (T534). Nothing is skipped silently."
    )


def read_domain(
    table: AsfTable, domain: str, sentences: Iterable[str], *, where: str = "", antismash_version: str | None = None
) -> DomainReading:
    """The reading of one domain's sentences, in the order antiSMASH wrote them; its state is the most severe state of its checks."""
    messages = tuple(read_message(table, domain, str(text), where=where, antismash_version=antismash_version) for text in sentences)
    states = [message.state for message in messages if message.state is not None]
    state = min(states, key=STATES.index) if states else None
    lost = tuple(
        dict.fromkeys(str(message.entry.site) for message in messages if message.state == "degraded" and message.entry.site)
    )
    return DomainReading(domain, messages, state, lost)


def integrity_qualifiers(reading: DomainReading, table: AsfTable, antismash_version: str, domain_id: str) -> dict[str, Any]:
    """The qualifiers of the domain's ``integrity_status`` row: the state and why, every sentence read with what it means, the scaffold
    motifs (evidence beside the label, never part of the state) and the table that read them."""
    assert reading.state is not None
    scaffolds = {message.entry.scaffold_motif: message.scaffold_matched for message in reading.messages if message.entry.scaffold_motif}
    checks = [
        {
            "message": message.text,
            "analysis": message.entry.analysis,
            "kind": message.entry.kind,
            "site": message.entry.site,
            "state": message.state,
        }
        for message in reading.messages
        if message.state is not None
    ]
    sites = "; ".join(f"{check['site']}: {check['state']}" for check in checks)
    return {
        "status": reading.state,
        "reason": f"antiSMASH's active-site finder, {sites}",
        "status_rule": (
            "the most severe state of the domain's residue checks (degraded, not_assessed, competent); a check antiSMASH could not judge is "
            "not_assessed; the scaffold motif of a KS or AT sentence is not part of the state"
        ),
        "domain": reading.domain,
        "domain_id": domain_id,
        "checks": checks,
        "predictions": [message.text for message in reading.messages if message.entry.kind == "prediction"],
        "lost_essential_sites": list(reading.lost_sites),
        "scaffold_matched": next(iter(scaffolds.values())) if len(scaffolds) == 1 else None,
        "scaffold_motif": next(iter(scaffolds)) if len(scaffolds) == 1 else None,
        "source": ASF_MODULE,
        "antismash_version": antismash_version,
        "message_table": {"file": MESSAGES_FILE, "version": table.version, "sha256": table.sha256, "checked_against": table.antismash_version},
        "degraded_means": "an essential residue the finder looks for is not there; not a call that the protein is nonfunctional (spec §4.4, P9)",
    }


def summarise(table: AsfTable, readings: Iterable[DomainReading]) -> dict[str, Any]:
    """The run's account of the finder (``summary["active_site_finder"]`` of the harvest): the sentences by meaning, the domains by
    type and state, and the sentences recognised and not ingested."""
    by_kind: dict[str, int] = {}
    by_domain: dict[str, dict[str, int]] = {}
    not_ingested: dict[str, int] = {}
    domains = 0
    for reading in readings:
        domains += 1
        entry = by_domain.setdefault(reading.domain, {"domains": 0})
        entry["domains"] += 1
        if reading.state:
            entry[reading.state] = entry.get(reading.state, 0) + 1
        for message in reading.messages:
            by_kind[message.entry.kind] = by_kind.get(message.entry.kind, 0) + 1
            if message.entry.kind == "not_ingested":
                not_ingested[message.entry.domain] = not_ingested.get(message.entry.domain, 0) + 1
    return {
        "message_table": {"file": MESSAGES_FILE, "version": table.version, "sha256": table.sha256, "checked_against": table.antismash_version},
        "domains_checked": domains,
        "sentences_by_kind": dict(sorted(by_kind.items())),
        "by_domain": {domain: dict(sorted(counts.items())) for domain, counts in sorted(by_domain.items())},
        "not_ingested": dict(sorted(not_ingested.items())),
    }

