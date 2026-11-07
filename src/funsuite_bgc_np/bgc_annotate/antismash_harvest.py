"""BGC Annotate: harvest every annotation of the single BGC Mining antiSMASH run (T267; spec §4.1, §5, §7).

The annotator ``antismash_harvest`` runs no tool. It reads the antiSMASH JSON report BGC Mining wrote under
``<sample>/antismash/`` (decision 35: one 13-toggle run of antiSMASH 8.0.4 per sample) and turns each module output into
evidence rows of the vocabulary's antiSMASH feature types, as ``antismash_module_map.yaml`` maps them:

* gene rows (``evidence/antismash_harvest.tsv``) for the genes of the consolidated BGCs (spec §1): the rule-profile hits
  and core-gene calls of ``hmm_detection``, the NRPS/PKS domains, motifs and modules and antiSMASH's per-domain
  predictions, the terpene domains, smCOG and the other gene functions, the Pfam and TIGRFAM hits, the Pfam2GO terms, the
  active-site checks, the gene kind, RRE hits, RiPP precursors and TTA codons;
* BGC rows (``evidence/antismash_harvest.bgc.tsv``) for the consolidated BGCs that hold an antiSMASH region (the
  consolidated report's own link: a ``tool_predictions`` entry of ``antiSMASH_8`` with the region's id): the
  KnownClusterBlast, ClusterCompare and ClusterBlast rankings, the NRPS/PKS, terpene and T2PKS product predictions and the
  motif facts of each CASSIS prediction (the borders are BGC Mining's).

A module the map marks ``not_ingested`` is read and gives no row: its entries are counted in the summary with the map's
reason. That is the TFBS finder since T370 (decision 42): every one of its position weight matrices is a bacterial
regulator's. What the map does not know is kept as ``antismash_other`` rows with the JSON path and a snippet of at most 2 KB, and a
warning; what is not antiSMASH's output (the input file's own qualifiers, decision 34), BGC Mining's catalogue (regions,
protoclusters, candidate clusters) and the projections of a module into features are declared and counted. The run's
summary (``metadata.annotator_summaries.antismash_harvest`` of the report) says, for every key the JSON holds, what
became of it, and counts the module outputs on genes outside the consolidated BGCs, which are not ingested (spec §1.2).

The JSON is read through the repository's readers where they exist: ``consolidation.parsers.antismash`` (the report
files, the CASSIS predictions, a KnownClusterBlast entry as a MIBiG hit, the qualifier helpers) and
``routing_evidence`` (the ``active_site_finder`` checks and the NRPS/PKS region predictions); the rest is read here, one
reader per module. Nothing runs, nothing downloads; a re-harvest of an unchanged JSON is served from the runner's cache.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Any

from ..annotation_contract import NoUsableTranslation, sequence_key, vocabulary
from ..consolidation.mibig_label import METRIC_KEYS, LABEL_KEYS, LabelRule, annotate_hit
from ..consolidation.models import AnnotationDatabase, ConsolidatedSampleReport, upstream_method
from ..consolidation.ontology import scaffold_version_stem
from ..consolidation.parsers.antismash import (
    CASSIS_MODULE,
    AntiSMASHParser,
    _kcb_top_hit,
    _qualifier_text,
    _region_id,
    antismash_report_files,
    read_antismash_cassis_anchors,
)
from ..consolidation.parsers.base import read_json_report
from ..step_reports import ReportInputError, read_report
from ..results_layout import ResultsLayout
from . import antismash_asf as asf
from . import antismash_resfams as resfams
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    BgcInput,
    ProteinInput,
    RowsBySubject,
    register_annotator,
)

#: The annotator's id (spec §8) and the upstream tool whose output it reads.
ANNOTATOR = "antismash_harvest"
TOOL = "antiSMASH"
#: The package data file that maps antiSMASH's JSON keys to feature types (``antismash_module_map.yaml``).
MAP_FILE = "antismash_module_map.yaml"
#: Where BGC Mining writes antiSMASH's output, relative to the sample's results tree (``mining.py``: ``<sample>/antismash``).
ANTISMASH_DIR = "antismash"
#: The name of antiSMASH's run in the consolidated report's ``metadata.tool_runs`` and ``tool_predictions``.
ANTISMASH_TOOL_RUN = AntiSMASHParser.tool_name
#: The longest snippet an ``antismash_other`` row (or a qualifier kept whole) carries, in characters (card T267).
SNIPPET_CHARS = 2048
#: The version of this module's reading of the map: it is in the cache key, so a change re-harvests every protein.
#: 2 (T370): the TFBS finder's hits are counted, not written as ``antismash_tfbs`` rows. 3 (T479): every KnownClusterBlast
#: row carries the coverage metrics, the one-to-one similarity and the label eligibility for the BGC it is written on.
#: 4 (T503): the query-coverage floor of that eligibility is read over the genes of the BGC's core extent. 5 (T534): the active-site
#: finder's residue checks are also ``integrity_status`` rows, read through ``antismash_asf_messages.yaml``. 6 (T615): every KnownClusterBlast
#: row also carries its ``collinearity`` (the BGC's genes in the BGC's order with their strands against the reference genes' places). 7 (T690): a Resfams hit of
#: antiSMASH's ``resistance`` gene function is also a ``bacterial_amr_model_hit`` row (E5), with the profile's accession and GA cut-offs from the installed ``Resfams.hmm``.
HARVEST_VERSION = "7"
#: The level an ``antismash_other`` row carries: content the harvest has no reader for never informs a level.
OTHER_LEVEL = "E5"
#: The qualifiers two copies of one fact (one feature, same positions) merge as sorted unions.
_MERGED_QUALIFIERS = ("antismash_cds", "sources", "protoclusters", "regions", "pfam", "defines_rules", "query_genes")

_LOCATION_PART = re.compile(r"\[<?(\d+):>?(\d+)\](?:\(([+\-?.])\))?")
_GENE_FUNCTION_LINE = re.compile(r"^(?P<function>\S+) \((?P<tool>[^)]+)\) ?(?P<detail>.*)$")
_LEVELS = ("E1", "E2", "E3", "E4", "E5")


class AntismashOutputMissing(FileNotFoundError):
    """The sample's results tree holds no antiSMASH output to harvest: antiSMASH was not in its BGC Mining run, or its
    JSON report is missing. The message says which and what to do."""


# --------------------------------------------------------------------------- the map


@dataclass(frozen=True)
class HarvestMap:
    """The parsed ``antismash_module_map.yaml``."""

    antismash_version: str
    map_version: str
    sha256: str
    modules: dict[str, dict[str, Any]]
    genefunction_tools: dict[str, dict[str, Any]]
    gene_kind_sources: dict[str, str]
    cds_qualifiers: dict[str, dict[str, Any]]
    cds_qualifier_default: str
    feature_types: dict[str, dict[str, Any]]
    record_keys: dict[str, dict[str, Any]]
    top_level_keys: dict[str, dict[str, Any]]

    def part(self, module: str, part: str) -> tuple[str, str]:
        """``(feature type, level hint)`` of one part of a harvested module."""
        entry = self.modules[module]["parts"][part]
        return entry["feature_type"], entry["level_hint"]


def parse_harvest_map(raw: Any, sha256: str) -> HarvestMap:
    """Check the map against the vocabulary: every feature type it names belongs to ``antismash_harvest`` and is not
    retired, every level hint is one of E1-E5, and a ``not_ingested`` module states its reason and maps no part. A broken
    map is a programming error of the card that edited it (``ValueError``)."""
    if not isinstance(raw, dict):
        raise ValueError(f"{MAP_FILE}: expected a mapping")
    vocab = vocabulary()

    def check(feature_type: str, level: str, where: str) -> None:
        entry = vocab.feature_types.get(feature_type)
        if entry is None or ANNOTATOR not in {emitter.annotator for emitter in entry.emitters}:
            raise ValueError(f"{MAP_FILE}: {where} maps to {feature_type!r}, which {ANNOTATOR} does not emit")
        if entry.retired:
            raise ValueError(f"{MAP_FILE}: {where} maps to {feature_type!r}, which {entry.retired} retired: no row of it is written")
        if level not in _LEVELS:
            raise ValueError(f"{MAP_FILE}: {where} has level hint {level!r}, not one of E1-E5")

    modules = dict(raw.get("modules") or {})
    for name, entry in modules.items():
        if entry.get("status") not in ("harvested", "not_ingested", "other"):
            raise ValueError(f"{MAP_FILE}: module {name} has status {entry.get('status')!r}")
        if entry["status"] == "not_ingested" and (entry.get("parts") or not str(entry.get("reason") or "").strip()):
            raise ValueError(f"{MAP_FILE}: module {name} is not_ingested: it states its reason and maps no part")
        for part, spec in (entry.get("parts") or {}).items():
            if spec.get("feature_type") == "by genefunction_tools":
                continue
            check(spec["feature_type"], spec["level_hint"], f"{name}.{part}")
    tools = dict(raw.get("genefunction_tools") or {})
    for name, spec in tools.items():
        check(spec["feature_type"], spec["level_hint"], f"genefunction tool {name}")
        if spec.get("also"):  # T690: a second row of the same best hit
            check(spec["also"]["feature_type"], spec["also"]["level_hint"], f"genefunction tool {name} (also)")
    kind_sources = {str(k): str(v) for k, v in (raw.get("gene_kind_sources") or {}).items()}
    for source, level in kind_sources.items():
        if level not in _LEVELS:
            raise ValueError(f"{MAP_FILE}: gene_kind source {source} has level hint {level!r}")
    qualifiers = dict(raw.get("cds_qualifiers") or {})
    for name, spec in qualifiers.items():
        if spec.get("feature_type"):
            check(spec["feature_type"], "E3", f"cds qualifier {name}")
    return HarvestMap(
        antismash_version=str(raw.get("antismash_version") or ""),
        map_version=str(raw.get("map_version") or ""),
        sha256=sha256,
        modules=modules,
        genefunction_tools=tools,
        gene_kind_sources=kind_sources,
        cds_qualifiers=qualifiers,
        cds_qualifier_default=str(raw.get("cds_qualifier_default") or "input"),
        feature_types=dict(raw.get("feature_types") or {}),
        record_keys=dict(raw.get("record_keys") or {}),
        top_level_keys=dict(raw.get("top_level_keys") or {}),
    )


@cache
def harvest_map() -> HarvestMap:
    """The package's harvest map, read and checked once."""
    import yaml  # PyYAML is a base dependency; imported here so that importing this module reads no file

    text = resources.files(__package__).joinpath(MAP_FILE).read_text(encoding="utf-8")
    return parse_harvest_map(yaml.safe_load(text), hashlib.sha256(text.encode("utf-8")).hexdigest())


# --------------------------------------------------------------------------- facts


@dataclass
class Fact:
    """One feature antiSMASH reported, before the runner gives it a subject's identity: the fields of an evidence row
    that are the harvest's (spec §3.1). ``module`` is the JSON module (or qualifier) it was read from."""

    feature_type: str
    feature_id: str
    level_hint: str
    module: str
    feature_label: str | None = None
    q_start: int | None = None
    q_end: int | None = None
    score: float | None = None
    score_kind: str | None = None
    evalue: float | None = None
    identity: float | None = None
    database: tuple[str, str] | None = None  # (db_name, db_version)
    qualifiers: dict[str, Any] = field(default_factory=dict)
    #: The tool name of the row's ``method`` when it is not antiSMASH's whole run (``antismash-asf`` for the active-site finder, T534).
    method_tool: str | None = None

    @property
    def key(self) -> tuple[str, str, int | None, int | None]:
        return (self.feature_type, self.feature_id, self.q_start, self.q_end)

    def merge(self, other: Fact) -> None:
        """Fold ``other`` (the same feature at the same positions) into this one: the list qualifiers of
        :data:`_MERGED_QUALIFIERS` become sorted unions; every other value stays this fact's."""
        for name in _MERGED_QUALIFIERS:
            mine, theirs = self.qualifiers.get(name), other.qualifiers.get(name)
            if isinstance(mine, list) or isinstance(theirs, list):
                self.qualifiers[name] = sorted({*(mine or []), *(theirs or [])}, key=str)

    def row(self, version: str, version_sources: Mapping[str, str]) -> dict[str, Any]:
        """The fields of :data:`~funsuite_bgc_np.bgc_annotate.annotator.ROW_FIELDS` this fact fills."""
        evidence_class = next(
            emitter.evidence_class
            for emitter in vocabulary().feature_types[self.feature_type].emitters
            if emitter.annotator == ANNOTATOR
        )
        qualifiers = dict(self.qualifiers)
        db_name, db_version = self.database if self.database else (None, None)
        if db_name is not None and version_sources.get(db_name) == "pinned":
            qualifiers["version_source"] = "pinned"
        return {
            "tool": TOOL,
            "tool_version": version,
            "method": upstream_method(self.method_tool or TOOL, version),
            "db_name": db_name,
            "db_version": db_version,
            "feature_type": self.feature_type,
            "feature_id": _clean(self.feature_id),
            "feature_label": _clean(self.feature_label) if self.feature_label else None,
            "q_start": self.q_start,
            "q_end": self.q_end,
            "score": self.score,
            "score_kind": self.score_kind if self.score is not None else None,
            "evalue": self.evalue,
            "identity": self.identity,
            "evidence_class": evidence_class,
            "level_hint": self.level_hint,
            "qualifiers": _jsonable(qualifiers),
        }


def _clean(text: str | None) -> str:
    """One line of text: a run of whitespace (tabs and line breaks included) is one space."""
    return " ".join(str(text or "").split())


def _jsonable(value: Any) -> Any:
    return json.loads(json.dumps(value, sort_keys=True, default=str))


def snippet(value: Any) -> dict[str, Any]:
    """``{"snippet": <compact JSON, at most SNIPPET_CHARS characters>, "chars": <its full length>}`` of ``value``."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return {"snippet": text[:SNIPPET_CHARS], "chars": len(text)}


def _float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None  # NaN is no value


def _int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _protein_span(start: Any, end: Any) -> tuple[int | None, int | None]:
    """antiSMASH's protein positions (0-based start, exclusive end: the slice of the translation, checked on real
    output) as 1-based inclusive ones; ``(None, None)`` when either is missing or the span is empty."""
    first, last = _int(start), _int(end)
    if first is None or last is None or last <= first or first < 0:
        return None, None
    return first + 1, last


def _location_parts(location: str) -> list[tuple[int, int, str]]:
    """``[(start0, end0, strand)]`` of a location as antiSMASH serialises it (``[a:b](+)``, ``join{[a:b](+), ...}``)."""
    return [(int(a), int(b), s or "?") for a, b, s in _LOCATION_PART.findall(str(location or ""))]




# --------------------------------------------------------------------------- the harvest of one run


@dataclass(frozen=True)
class CdsEntry:
    """A CDS of the antiSMASH record: its name (antiSMASH's ``CDSFeature.get_name``: the locus tag, else the gene name,
    else the protein id), every identifier it has, its translation's sequence key (spec §1.5), its location (0-based
    parts) and whether antiSMASH made it (a CDS of no input gene, so never in scope)."""

    name: str
    record_id: str
    identifiers: tuple[str, ...]
    seq_key: str | None
    parts: tuple[tuple[int, int, str], ...]
    created_by_antismash: bool


@dataclass(frozen=True)
class DomainEntry:
    """A domain feature of the record (``aSDomain``, ``PFAM_domain``, ``CDS_motif``), by its ``domain_id``: the CDS it
    is on, its name, its protein positions (1-based inclusive), score, E-value and subtypes, as antiSMASH wrote them."""

    domain_id: str
    feature: str
    cds: str
    name: str
    q_start: int | None
    q_end: int | None
    score: float | None
    evalue: float | None
    subtypes: tuple[str, ...]


@dataclass
class ModuleCount:
    """What one module (or qualifier) gave: rows on genes of the consolidated BGCs, entries on other genes (counted, not
    ingested, spec §1.2), BGC rows, entries the harvest could not tie to a gene or a consolidated BGC, and the entries of
    a module the map marks ``not_ingested`` (read, counted, never a row)."""

    gene_rows: int = 0
    outside_scope: int = 0
    bgc_rows: int = 0
    unlinked: int = 0
    not_ingested: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "gene_rows": self.gene_rows,
            "outside_scope": self.outside_scope,
            "bgc_rows": self.bgc_rows,
            "unlinked": self.unlinked,
            "not_ingested": self.not_ingested,
        }


@dataclass
class Harvest:
    """Everything one harvest read: the facts by antiSMASH CDS name and by consolidated BGC, the CDS of the run, the
    databases, the coverage of every key and the notes (the report's warnings)."""

    version: str
    reports: list[str]
    report_sha256: dict[str, str]
    cds: dict[str, CdsEntry] = field(default_factory=dict)
    by_identifier: dict[str, str] = field(default_factory=dict)
    gene_facts: dict[str, dict[tuple, Fact]] = field(default_factory=dict)
    bgc_facts: dict[str, dict[tuple, Fact]] = field(default_factory=dict)
    databases: dict[str, AnnotationDatabase] = field(default_factory=dict)
    counts: dict[str, ModuleCount] = field(default_factory=dict)
    keys: dict[str, dict[str, Any]] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    #: Every domain the active-site finder checked in the JSON (in scope or not), as the message table read it (T534).
    asf_readings: list[asf.DomainReading] = field(default_factory=list)
    #: What the harvest knows of the installed ``Resfams.hmm`` (T690): ``read`` with its profiles and sha256, or not read with the reason.
    resfams: dict[str, Any] = field(default_factory=dict)

    def database(self, name: str, version: Any) -> tuple[str, str]:
        """Record a database antiSMASH searched (spec §3.4) and return ``(name, version)`` for a row. With no version in
        the JSON it is the release antiSMASH's own download step installs for this antiSMASH version (``pinned``)."""
        text = str(version).strip() if version not in (None, "") else ""
        source = "live" if text else "pinned"
        text = text or f"antismash-{self.version}"
        self.databases.setdefault(name, AnnotationDatabase(name=name, version=text, version_source=source))
        return name, text

    def count(self, module: str) -> ModuleCount:
        return self.counts.setdefault(module, ModuleCount())

    def resolve(self, identifier: Any) -> str | None:
        """The antiSMASH CDS name an identifier (locus tag, gene name, protein id) names."""
        return self.by_identifier.get(str(identifier))


@dataclass
class _Record:
    """One record of the JSON while it is read: its domains and modules, which region holds each protocluster, which
    consolidated BGCs hold each region, and the consolidated BGCs on the record's scaffold."""

    index: int
    record_id: str
    domains: dict[str, DomainEntry]
    asmodules: list[dict[str, Any]]
    protocluster_region: dict[int, int]
    region_bgcs: dict[int, list[str]]
    record_bgcs: list[str]
    #: The CDS antiSMASH calls ``biosynthetic`` (its core genes: the ``core_genes`` of the consolidated antiSMASH prediction).
    core_genes: frozenset[str] = frozenset()


def _domain_entry(kind: str, qualifiers: Mapping[str, Any]) -> DomainEntry:
    q_start, q_end = _protein_span(_qualifier_text(qualifiers, "protein_start"), _qualifier_text(qualifiers, "protein_end"))
    return DomainEntry(
        domain_id=_qualifier_text(qualifiers, "domain_id") or "",
        feature=kind,
        cds=_qualifier_text(qualifiers, "locus_tag") or "",
        name=_qualifier_text(qualifiers, "aSDomain") or _qualifier_text(qualifiers, "label") or kind,
        q_start=q_start,
        q_end=q_end,
        score=_float(_qualifier_text(qualifiers, "score")),
        evalue=_float(_qualifier_text(qualifiers, "evalue")),
        subtypes=tuple(str(s) for s in qualifiers.get("domain_subtypes") or [] if str(s)),
    )


def _asmodule(qualifiers: Mapping[str, Any]) -> dict[str, Any]:
    """An ``aSModule`` feature as the qualifiers of a module row (antiSMASH writes a flag as a key with no value)."""
    return {
        "type": _qualifier_text(qualifiers, "type") or "unknown",
        "domains": [str(d) for d in qualifiers.get("domains") or []],
        "locus_tags": [str(t) for t in qualifiers.get("locus_tags") or []],
        "complete": True if "complete" in qualifiers else (False if "incomplete" in qualifiers else None),
        "starter": "starter_module" in qualifiers,
        "final": "final_module" in qualifiers,
        "iterative": "iterative" in qualifiers,
    }


class _Reader:
    """Reads one antiSMASH output directory for one scope into a :class:`Harvest`."""

    def __init__(
        self,
        antismash_dir: Path,
        sample_dir: Path,
        scope_tags: set[str],
        bgcs: Sequence[BgcInput],
        region_links: Mapping[str, list[tuple[str, str]]],
        resfams_database: resfams.ResfamsDatabase | None = None,
        resfams_reason: str | None = None,
    ) -> None:
        self.dir = antismash_dir
        self.sample_dir = sample_dir
        self.scope_tags = scope_tags
        self.bgcs = list(bgcs)
        self.bgc_genes = {bgc.bgc_id: set(bgc.locus_tags) for bgc in bgcs}  # a pair counts for a BGC only on one of its genes
        # the BGC's genes with their strands in the BGC's order, the collinearity's query side (T615; a strand the report does not record is None)
        self.bgc_query_genes = {
            bgc.bgc_id: [(tag, (bgc.gene_coordinates.get(tag) or (None, None, None))[2]) for tag in bgc.locus_tags] for bgc in bgcs
        }
        # the genes of each BGC's core extent (None: the consolidated report records none), the query-coverage denominator (T503)
        self.bgc_core_extent = {
            bgc.bgc_id: None if bgc.core_extent_locus_tags is None else set(bgc.core_extent_locus_tags) for bgc in bgcs
        }
        self.region_links = region_links  # bgc id -> [(scaffold, antiSMASH region id)]
        self.map = harvest_map()
        self.harvest = Harvest(version="", reports=[], report_sha256={})
        # the profiles of the installed Resfams.hmm, for the accession and the GA cut-offs the JSON does not keep (T690); None: not read
        self.resfams = resfams_database
        self.harvest.resfams = resfams_database.record() if resfams_database is not None else resfams.not_read_record(resfams_reason)

    # ------------------------------------------------------------------ adding facts
    def add_gene(self, identifier: Any, fact: Fact) -> None:
        """A gene fact on the CDS ``identifier`` names: kept when the CDS is a gene of a consolidated BGC, counted when
        it is another gene (spec §1.2), counted as unlinked when the run holds no such CDS."""
        harvest = self.harvest
        count = harvest.count(fact.module)
        name = harvest.resolve(identifier)
        if name is None:
            count.unlinked += 1
            return
        entry = harvest.cds[name]
        if not set(entry.identifiers) & self.scope_tags:
            count.outside_scope += 1
            return
        count.gene_rows += 1
        fact.qualifiers.setdefault("antismash_cds", [name])
        facts = harvest.gene_facts.setdefault(name, {})
        if fact.key in facts:
            facts[fact.key].merge(fact)
        else:
            facts[fact.key] = fact

    def add_bgc(self, bgc_id: str, fact: Fact) -> None:
        self.harvest.count(fact.module).bgc_rows += 1
        facts = self.harvest.bgc_facts.setdefault(bgc_id, {})
        if fact.key in facts:
            facts[fact.key].merge(fact)
        else:
            facts[fact.key] = fact

    def add_region(
        self,
        record: _Record,
        region: int | None,
        template: Fact,
        module: str,
        adjust: Callable[[str, Fact], None] | None = None,
    ) -> None:
        """A region-level fact (a copy of ``template``) for every consolidated BGC that holds antiSMASH's region
        ``region`` of the record (the consolidated report's own link); counted as unlinked when none does. ``adjust`` is
        called on each copy with its BGC's id, for what depends on the BGC the fact is written on."""
        bgcs = record.region_bgcs.get(region or 0, [])
        if not bgcs:
            self.harvest.count(module).unlinked += 1
            return
        for bgc_id in bgcs:
            fact = Fact(**{**template.__dict__, "qualifiers": json.loads(json.dumps(template.qualifiers, default=str))})
            fact.qualifiers.setdefault("regions", [_region_id(region or 0)])
            fact.qualifiers.setdefault("record", record.record_id)
            if adjust is not None:
                adjust(bgc_id, fact)
            self.add_bgc(bgc_id, fact)

    def judge_kcb(self, record: _Record) -> Callable[[str, Fact], None]:
        """For a KnownClusterBlast row: the coverage metrics, the one-to-one similarity and the label eligibility of its
        reference for the BGC the row is written on (T479; ``consolidation.mibig_label``, the rule the consolidation applies to
        each tool prediction's rank-1 hit: same functions, same numbers, the BGC's genes, its core extent's and antiSMASH's core
        genes of the record). antiSMASH's own score and similarity stay as they are."""
        rule = LabelRule.from_defaults()

        def judge(bgc_id: str, fact: Fact) -> None:
            genes = self.bgc_genes.get(bgc_id)
            judged = annotate_hit(
                fact.qualifiers,
                bgc_genes=genes,
                core_genes=record.core_genes,
                core_extent_genes=self.bgc_core_extent.get(bgc_id),
                rule=rule,
                query_genes=self.bgc_query_genes.get(bgc_id),
            )
            fact.qualifiers.update({key: judged[key] for key in (*METRIC_KEYS, *LABEL_KEYS, "label_detail", "collinearity", "derived_by") if key in judged})

        return judge

    def other(self, record: _Record | None, module: str, path: str, value: Any, why: str, gene: Any = None) -> None:
        """Content the map has no reader for: an ``antismash_other`` row (on the gene ``gene``, else on every consolidated
        BGC of the record) with the raw path and a snippet of at most 2 KB, and a note. Never dropped."""
        self.harvest.notes.append(f"{path}: {why}; kept as antismash_other rows with the raw path and a snippet")
        qualifiers = {"path": path, **snippet(value)}
        if gene is not None:
            self.add_gene(gene, Fact("antismash_other", module, OTHER_LEVEL, module, qualifiers=qualifiers))
            return
        targets = record.record_bgcs if record is not None else [bgc.bgc_id for bgc in self.bgcs]
        if not targets:
            self.harvest.count(module).unlinked += 1
        for bgc_id in targets:
            self.add_bgc(bgc_id, Fact("antismash_other", module, OTHER_LEVEL, module, qualifiers=dict(qualifiers)))

    # ------------------------------------------------------------------ the run
    def read(self) -> Harvest:
        files = antismash_report_files(self.dir) if self.dir.is_dir() else []
        if not files:
            raise AntismashOutputMissing(
                f"no antiSMASH JSON report in {self.dir}: the antiSMASH output of this sample's BGC Mining run is missing. "
                "Re-run funsuite bgc-mining with antiSMASH on this sample."
            )
        loaded: list[tuple[Path, dict[str, Any]]] = []
        versions: set[str] = set()
        sha: dict[str, str] = {}
        for path in files:
            data, problem = read_json_report(path)
            if problem is None and not (isinstance(data, dict) and isinstance(data.get("records"), list)):
                problem = "is not an antiSMASH result (no top-level 'records' list)"
            if problem is not None:
                raise ReportInputError(f"{path} {problem}: the antiSMASH annotations it holds cannot be harvested")
            version = str(data.get("version") or "").strip()
            if not version:
                raise ReportInputError(f"{path} records no antiSMASH version: its rows could not name the tool that wrote them")
            versions.add(version)
            sha[self._tree_path(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
            loaded.append((path, data))
        if len(versions) != 1:
            raise ReportInputError(f"the antiSMASH reports in {self.dir} were written by different versions: {sorted(versions)}")
        harvest = self.harvest
        harvest.version = versions.pop()
        harvest.reports = sorted(sha)
        harvest.report_sha256 = sha
        if harvest.version != self.map.antismash_version:
            harvest.notes.append(
                f"the harvest map was checked against antiSMASH {self.map.antismash_version}; this run is antiSMASH "
                f"{harvest.version}: a key the map does not know is kept as antismash_other"
            )
        # The repository's readers, once for the directory: the active-site checks and the NRPS/PKS region predictions
        # (routing_evidence, T227/T229), and antiSMASH's own CASSIS predictions (consolidation.parsers.antismash, T260).
        from ..routing_evidence import read_antismash_json_table  # here: routing_evidence imports Chemical Structure

        table = read_antismash_json_table(self.dir)
        if table.problems:
            raise ReportInputError(table.problems[0].message)
        cassis = read_antismash_cassis_anchors(self.dir)
        harvest.notes.extend(cassis.notes)
        for path, data in loaded:
            self._classify("top_level_keys", data.keys(), self.map.top_level_keys, path.name)
            for index, record in enumerate(data["records"]):
                if not isinstance(record, dict):
                    raise ReportInputError(f"{path} is not an antiSMASH result (a record is not an object)")
                self._read_record(path, index, record, table, cassis)
        return harvest

    def _tree_path(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.sample_dir.resolve()).as_posix()
        except ValueError:
            return str(path)

    def _classify(self, section: str, keys: Iterable[Any], known: Mapping[str, Any], where: str) -> None:
        into = self.harvest.keys.setdefault(section, {})
        for key in keys:
            status = (known.get(str(key)) or {}).get("status")
            entry = into.setdefault(str(key), {"status": status or "other", "count": 0})
            entry["count"] += 1
            if status is None and entry["count"] == 1:
                self.harvest.notes.append(f"{where}: key {key!r} is not in the harvest map; it is counted, not harvested")

    def _read_record(self, path: Path, index: int, data: dict[str, Any], table: Any, cassis: Any) -> None:
        harvest = self.harvest
        record_id = str(data.get("id") or "")
        self._classify("record_keys", data.keys(), self.map.record_keys, f"{path.name} record {record_id}")
        features = data.get("features") if isinstance(data.get("features"), list) else []
        domains: dict[str, DomainEntry] = {}
        asmodules: list[dict[str, Any]] = []
        protoclusters: dict[int, tuple[int, int]] = {}
        cds_features: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for feature in features:
            if not isinstance(feature, dict):
                continue
            kind = str(feature.get("type") or "")
            qualifiers = feature.get("qualifiers") if isinstance(feature.get("qualifiers"), dict) else {}
            if kind == "CDS":
                cds_features.append((feature, qualifiers))
            elif kind in ("aSDomain", "PFAM_domain", "CDS_motif") and _qualifier_text(qualifiers, "domain_id"):
                entry = _domain_entry(kind, qualifiers)
                domains[entry.domain_id] = entry
            elif kind == "aSModule":
                asmodules.append(_asmodule(qualifiers))
            elif kind == "protocluster":
                number = _int(_qualifier_text(qualifiers, "protocluster_number"))
                parts = _location_parts(str(feature.get("location") or ""))
                if number is not None and parts:
                    protoclusters[number] = (min(p[0] for p in parts), max(p[1] for p in parts))
        for feature, qualifiers in cds_features:  # first every CDS, so that a gene fact finds its CDS
            self._add_cds(record_id, feature, qualifiers)
        areas = data.get("areas") if isinstance(data.get("areas"), list) else []
        spans = [(_int(area.get("start")) or 0, _int(area.get("end")) or 0) for area in areas if isinstance(area, dict)]
        protocluster_region = {
            number: next((i + 1 for i, (a, b) in enumerate(spans) if a <= start and end <= b), 0)
            for number, (start, end) in protoclusters.items()
        }
        region_bgcs: dict[int, list[str]] = {}
        record_bgcs: list[str] = []
        stem = scaffold_version_stem(record_id)
        for bgc in self.bgcs:
            if scaffold_version_stem(bgc.scaffold) != stem:
                continue
            record_bgcs.append(bgc.bgc_id)
            for scaffold, original_id in self.region_links.get(bgc.bgc_id, []):
                match = re.fullmatch(r"region(\d+)", original_id)
                if match and scaffold_version_stem(scaffold) == stem:
                    region_bgcs.setdefault(int(match.group(1)), []).append(bgc.bgc_id)
        core_genes = frozenset(
            name
            for _feature, qualifiers in cds_features
            if _qualifier_text(qualifiers, "gene_kind") == "biosynthetic"
            and (name := _qualifier_text(qualifiers, "locus_tag") or _qualifier_text(qualifiers, "gene") or _qualifier_text(qualifiers, "protein_id"))
        )
        record = _Record(index, record_id, domains, asmodules, protocluster_region, region_bgcs, record_bgcs, core_genes)
        for _feature, qualifiers in cds_features:
            self._gene_kind(qualifiers)
        self._features(path, record, features)

        modules = data.get("modules") if isinstance(data.get("modules"), dict) else {}
        coverage = harvest.keys.setdefault("modules", {})
        readers = self._readers()
        # pfam2go last: it reads the Pfam rows of the two hmmer modules
        for name in sorted(modules, key=lambda module: (module == "antismash.modules.pfam2go", module)):
            entry = self.map.modules.get(name)
            status = (entry or {}).get("status")
            harvested = status in ("harvested", "not_ingested") and name in readers
            seen = coverage.setdefault(
                name,
                {
                    "status": status if harvested else "other",
                    "option": (entry or {}).get("option"),
                    "feature_types": sorted(
                        {part["feature_type"] for part in ((entry or {}).get("parts") or {}).values() if not part["feature_type"].startswith("by ")}
                        | (self._genefunction_feature_types() if name == "antismash.detection.genefunctions" else set())
                    )
                    if harvested
                    else ["antismash_other"],
                    "records": 0,
                    **({"reason": " ".join(str(entry["reason"]).split())} if harvested and status == "not_ingested" else {}),
                },
            )
            seen["records"] += 1
            harvest.count(name)
            module_path = f"{path.name}:records[{index}].modules[{name}]"
            if harvested:
                readers[name](record, modules[name], module_path, module_name=name, table=table, cassis=cassis, modules=modules)
            else:
                why = "a module the harvest map does not know" if entry is None else "a module the harvest has no reader for"
                self.other(record, name, module_path, modules[name], why)
        for name, entry in self.map.modules.items():
            coverage.setdefault(name, {"status": "absent", "option": entry.get("option"), "records": 0})

    def _add_cds(self, record_id: str, feature: dict[str, Any], qualifiers: dict[str, Any]) -> None:
        harvest = self.harvest
        identifiers = tuple(
            dict.fromkeys(text for key in ("locus_tag", "gene", "protein_id") if (text := _qualifier_text(qualifiers, key)))
        )
        coverage = harvest.keys.setdefault("cds_qualifiers", {})
        for qualifier in qualifiers:
            spec = self.map.cds_qualifiers.get(qualifier)
            status = spec.get("status") if spec else self.map.cds_qualifier_default
            coverage.setdefault(qualifier, {"status": status, "cds": 0})["cds"] += 1
        if not identifiers:
            return
        try:
            key: str | None = sequence_key(_qualifier_text(qualifiers, "translation"))
        except NoUsableTranslation:
            key = None
        name = identifiers[0]
        created = bool(_qualifier_text(qualifiers, "tool"))
        harvest.cds[name] = CdsEntry(name, record_id, identifiers, key, tuple(_location_parts(str(feature.get("location") or ""))), created)
        for identifier in identifiers:
            harvest.by_identifier.setdefault(identifier, name)

    def _gene_kind(self, qualifiers: dict[str, Any]) -> None:
        """The ``gene_kind`` qualifier antiSMASH writes on a CDS: a row whose level hint follows the sources of the kind
        (the tools of the ``gene_functions`` lines of the same function, ``gene_kind_sources`` of the map)."""
        kind = _qualifier_text(qualifiers, "gene_kind")
        name = _qualifier_text(qualifiers, "locus_tag") or _qualifier_text(qualifiers, "gene") or _qualifier_text(qualifiers, "protein_id")
        if not kind or not name:
            return
        lines = [str(line) for line in qualifiers.get("gene_functions") or []]
        sources = sorted(
            {m.group("tool") for line in lines if (m := _GENE_FUNCTION_LINE.match(line.strip())) and m.group("function") == kind}
        )
        levels = [self.map.gene_kind_sources.get(source, "E4") for source in sources] or ["E4"]
        spec = self.map.cds_qualifiers["gene_kind"]
        self.add_gene(
            name,
            Fact(spec["feature_type"], kind, min(levels), "cds_qualifiers.gene_kind", feature_label=kind,
                 qualifiers={"sources": sources, "gene_functions": lines}),
        )

    def _features(self, path: Path, record: _Record, features: list[Any]) -> None:
        """The coverage of the record's feature types, and the features antiSMASH made that the map does not know."""
        coverage = self.harvest.keys.setdefault("feature_types", {})
        for number, feature in enumerate(features):
            if not isinstance(feature, dict):
                continue
            kind = str(feature.get("type") or "")
            qualifiers = feature.get("qualifiers") if isinstance(feature.get("qualifiers"), dict) else {}
            created = any(_qualifier_text(qualifiers, key) for key in ("tool", "aStool", "aSTool"))
            spec = self.map.feature_types.get(kind)
            if spec and created and isinstance(spec.get("antismash_created"), dict):
                spec = spec["antismash_created"]
            status = spec.get("status") if spec else ("other" if created else "input")
            label = kind if spec or not created else f"{kind} (made by antiSMASH)"
            coverage.setdefault(label, {"status": status, "count": 0})["count"] += 1
            if status == "other":
                where = f"{path.name}:records[{record.index}].features[{number}] ({kind})"
                locus = _qualifier_text(qualifiers, "locus_tag")
                why = "a feature type antiSMASH made that the harvest map does not know"
                self.other(record, f"feature:{kind}", where, feature, why, gene=locus if locus and self.harvest.resolve(locus) else None)

    # ------------------------------------------------------------------ one reader per module
    def _readers(self) -> dict[str, Callable[..., None]]:
        return {
            "antismash.detection.hmm_detection": self._hmm_detection,
            "antismash.detection.nrps_pks_domains": self._nrps_pks_domains,
            "antismash.modules.nrps_pks": self._nrps_pks,
            "antismash.detection.genefunctions": self._genefunctions,
            "antismash.modules.smcog_trees": self._smcog_trees,
            "antismash.detection.cluster_hmmer": self._pfam,
            "antismash.detection.full_hmmer": self._pfam,
            "antismash.detection.tigrfam": self._tigrfam,
            "antismash.modules.pfam2go": self._pfam2go,
            "antismash.modules.active_site_finder": self._active_site_finder,
            "antismash.modules.terpene": self._terpene,
            "antismash.modules.t2pks": self._t2pks,
            "antismash.modules.rrefinder": self._rrefinder,
            "antismash.modules.lanthipeptides": self._ripp,
            "antismash.modules.lassopeptides": self._ripp,
            "antismash.modules.sactipeptides": self._ripp,
            "antismash.modules.thiopeptides": self._ripp,
            "antismash.modules.tfbs_finder": self._tfbs,
            "antismash.modules.tta": self._tta,
            CASSIS_MODULE: self._cassis,
            "antismash.modules.clusterblast": self._clusterblast,
            "antismash.modules.cluster_compare": self._cluster_compare,
        }

    def _hmm_detection(self, record: _Record, module: Any, path: str, **_: Any) -> None:
        """The rule profiles each CDS hit (``sec_met_domain``) and the core genes: a CDS whose hits define a rule
        (``definition_domains``), antiSMASH's core call (the ``biosynthetic`` gene kind)."""
        name = "antismash.detection.hmm_detection"
        domain_type, domain_level = self.map.part(name, "rule_profile_hit")
        core_type, core_level = self.map.part(name, "core_gene")
        results = (module or {}).get("rule_results") or {}

        def cds_result(result: Any, protocluster: int | None, product: str | None, where: str) -> None:
            if not isinstance(result, dict) or not result.get("cds_name"):
                self.other(record, name, where, result, "a CDS result of an unknown shape")
                return
            cds = str(result["cds_name"])
            pcs = [protocluster] if protocluster is not None else []
            defining = {str(rule): sorted(map(str, names)) for rule, names in (result.get("definition_domains") or {}).items() if names}
            for hit in result.get("domains") or []:
                if not isinstance(hit, list) or len(hit) < 5:
                    self.other(record, name, where, hit, "a rule-profile hit of an unknown shape", gene=cds)
                    continue
                profile, evalue, bitscore, seeds, detection = hit[:5]
                rules = sorted(rule for rule, names in defining.items() if str(profile) in names)
                self.add_gene(
                    cds,
                    Fact(domain_type, str(profile), domain_level, name, feature_label=str(profile), score=_float(bitscore),
                         score_kind="bitscore", evalue=_float(evalue),
                         qualifiers={"protoclusters": pcs, "seeds": _int(seeds), "detection": str(detection), "defines_rules": rules}),
                )
            for rule, names in defining.items():
                self.add_gene(
                    cds,
                    Fact(core_type, f"antiSMASH:{rule}", core_level, name, feature_label=f"antiSMASH {rule} core gene",
                         qualifiers={"miner": "antiSMASH", "rule": rule, "defining_domains": names, "protoclusters": pcs, "product": product}),
                )

        for number, pair in enumerate(results.get("cds_by_protocluster") or []):
            where = f"{path}.rule_results.cds_by_protocluster[{number}]"
            if not isinstance(pair, list) or len(pair) != 2:
                self.other(record, name, where, pair, "a protocluster entry of an unknown shape")
                continue
            qualifiers = (pair[0] or {}).get("qualifiers") or {}
            protocluster = _int(_qualifier_text(qualifiers, "protocluster_number"))
            for result in pair[1] or []:
                cds_result(result, protocluster, _qualifier_text(qualifiers, "product"), where)
        for result in results.get("outside_protoclusters") or []:
            cds_result(result, None, None, f"{path}.rule_results.outside_protoclusters")

    def _nrps_pks_domains(self, record: _Record, module: Any, path: str, **_: Any) -> None:
        """The domains, motifs and modules of ``nrps_pks_domains``, read from the features it made (``aSDomain``,
        ``CDS_motif``, ``aSModule``): they carry the ``domain_id`` the ``nrps_pks`` predictions and the active-site checks
        are keyed by, and the module flags (complete, starter, final, iterative) its ``cds_results`` do not hold."""
        name = "antismash.detection.nrps_pks_domains"
        for domain in record.domains.values():
            if domain.feature == "aSDomain" and domain.domain_id.startswith("nrpspksdomains_"):
                kind, level = self.map.part(name, "domain")
                feature_id, extra = domain.name, ({"subtypes": list(domain.subtypes)} if domain.subtypes else {})
            elif domain.feature == "CDS_motif" and domain.domain_id.startswith("nrpspksmotif_"):
                kind, level = self.map.part(name, "motif")
                feature_id, extra = f"motif:{domain.name}", {}
            else:
                continue
            self.add_gene(
                domain.cds,
                Fact(kind, feature_id, level, name, feature_label=domain.name, q_start=domain.q_start, q_end=domain.q_end,
                     score=domain.score, score_kind="bitscore", evalue=domain.evalue, qualifiers={"domain_id": domain.domain_id, **extra}),
            )
        kind, level = self.map.part(name, "module")
        for module_entry in record.asmodules:
            for locus in module_entry["locus_tags"]:
                spans = [
                    (record.domains[d].q_start, record.domains[d].q_end)
                    for d in module_entry["domains"]
                    if d in record.domains and record.domains[d].cds == locus and record.domains[d].q_start is not None
                ]
                self.add_gene(
                    locus,
                    Fact(kind, f"module:{module_entry['type']}", level, name, feature_label=f"{module_entry['type']} module",
                         q_start=min((s for s, _ in spans), default=None), q_end=max((e for _, e in spans), default=None),  # type: ignore[type-var]
                         qualifiers=dict(module_entry)),
                )

    def _nrps_pks(self, record: _Record, module: Any, path: str, *, table: Any, **_: Any) -> None:
        """antiSMASH's per-domain predictions (A-domain and AT specificity, KR activity and stereochemistry, C-domain
        checks; bacterial-trained, E4, P15) and its NRPS/PKS product prediction per candidate cluster (BGC rows)."""
        name = "antismash.modules.nrps_pks"
        kind, level = self.map.part(name, "domain_prediction")
        predictions = (module or {}).get("domain_predictions") or {}
        consensus = {**{d: ("consensus", v) for d, v in ((module or {}).get("consensus") or {}).items()},
                     **{d: ("consensus_transat", v) for d, v in ((module or {}).get("consensus_transat") or {}).items()}}
        for domain_id in sorted(set(predictions) | set(consensus)):
            domain = record.domains.get(domain_id)
            if domain is None:
                self.harvest.count(name).unlinked += 1
                continue
            where = {"domain_id": domain_id, "domain": domain.name}
            complex_predictions: dict[str, Any] = {}
            for method, prediction in (predictions.get(domain_id) or {}).items():
                if isinstance(prediction, dict) and isinstance(prediction.get("prediction"), (str, int, float, bool)):
                    label = str(prediction["prediction"])
                    self.add_gene(
                        domain.cds,
                        Fact(kind, f"{prediction.get('method') or method}:{label}", level, name, feature_label=label,
                             q_start=domain.q_start, q_end=domain.q_end, qualifiers=dict(where)),
                    )
                else:
                    complex_predictions[method] = snippet(prediction)
            if domain_id in consensus:
                which, value = consensus[domain_id]
                self.add_gene(
                    domain.cds,
                    Fact(kind, f"{which}:{value}", level, name, feature_label=str(value), q_start=domain.q_start, q_end=domain.q_end,
                         qualifiers={**where, "predictions": complex_predictions}),
                )
            elif complex_predictions:
                for method, raw in complex_predictions.items():
                    self.add_gene(
                        domain.cds,
                        Fact(kind, f"{method}", level, name, q_start=domain.q_start, q_end=domain.q_end, qualifiers={**where, **raw}),
                    )
        kind, level = self.map.part(name, "region_prediction")
        for (record_id, region), entries in sorted(table.predictions.items()):
            if record_id != record.record_id:
                continue
            for entry in entries:
                self.add_region(
                    record,
                    region,
                    Fact(
                        kind, f"nrps_pks:candidate_cluster{entry.candidate_cluster}", level, name, feature_label=entry.polymer,
                        qualifiers={"candidate_cluster": entry.candidate_cluster, "polymer": entry.polymer, "smiles": entry.smiles,
                                    "ordering": list(entry.ordering), "docking_used": entry.docking_used},
                    ),
                    name,
                )

    def _genefunctions(self, record: _Record, module: Any, path: str, *, modules: Mapping[str, Any], **_: Any) -> None:
        """The best hit of each genefunctions tool on each CDS: smCOG (with its tree from ``smcog_trees``), Resfams,
        MITE, halogenases and antiSMASH's extra profiles, each at the level its tool has in the map."""
        name = "antismash.detection.genefunctions"
        trees = ((modules.get("antismash.modules.smcog_trees") or {}).get("trees")) or {}
        for tool_key, entry in ((module or {}).get("tools") or {}).items():
            spec = self.map.genefunction_tools.get(tool_key)
            where = f"{path}.tools[{tool_key}]"
            if spec is None or not isinstance(entry, dict):
                for cds, hit in ((entry or {}).get("best_hits") or {}).items() if isinstance(entry, dict) else []:
                    self.other(record, name, f"{where}.best_hits[{cds}]", hit, "a genefunctions tool the harvest map does not know", gene=cds)
                if not isinstance(entry, dict) or not entry.get("best_hits"):
                    self.harvest.notes.append(f"{where}: a genefunctions tool the harvest map does not know, with no hit")
                continue
            database = None
            if spec.get("database"):
                database = self.harvest.database(spec["database"], entry.get("version") if tool_key == "mite" else None)
            functions = entry.get("function_mapping") or {}
            groups = entry.get("group_mapping") or {}
            subfunctions = entry.get("subfunction_mapping") or {}
            for cds, hit in (entry.get("best_hits") or {}).items():
                if not isinstance(hit, dict) or not hit.get("reference_id"):
                    self.other(record, name, f"{where}.best_hits[{cds}]", hit, "a hit of an unknown shape", gene=cds)
                    continue
                q_start, q_end = _protein_span(hit.get("query_start"), hit.get("query_end"))
                identity = _float(hit.get("identity"))
                known = {"query_id", "reference_id", "subfunctions", "description", "bitscore", "evalue", "query_start", "query_end", "identity"}
                qualifiers: dict[str, Any] = {
                    "genefunctions_tool": tool_key,
                    "function": functions.get(cds),
                    "subfunctions": list(hit.get("subfunctions") or subfunctions.get(cds) or []),
                    "ec_groups": list(groups.get(cds) or []),
                }
                rest = {k: v for k, v in hit.items() if k not in known}
                if rest:
                    qualifiers["details"] = snippet(rest)
                if tool_key == "smcogs" and cds in trees:
                    image = self.dir / "smcogs" / f"{cds}.png"
                    qualifiers["tree"] = {
                        "path": f"{path.split(':', 1)[0]}:records[{record.index}].modules[antismash.modules.smcog_trees].trees[{cds}]",
                        "image": self._tree_path(image) if image.is_file() else None,
                    }
                self.add_gene(
                    cds,
                    Fact(spec["feature_type"], str(hit["reference_id"]), spec["level_hint"], name,
                         feature_label=str(hit.get("description") or "") or None, q_start=q_start, q_end=q_end,
                         score=_float(hit.get("bitscore")), score_kind="bitscore", evalue=_float(hit.get("evalue")),
                         identity=identity / 100 if identity is not None and 0 <= identity <= 100 else None,
                         database=database, qualifiers=qualifiers),
                )
                also = spec.get("also")
                if also and tool_key == resfams.TOOL_KEY:
                    # T690 (R1 of T689): the same hit, once more, as what it is. It rests on the JSON's profile name, bitscore, E-value and span; the
                    # accession and GA cut-offs come from the installed Resfams.hmm when the harvest could read it (resfams.row_qualifiers says which)
                    profile = str(hit["reference_id"])
                    self.add_gene(
                        cds,
                        Fact(also["feature_type"], profile, also["level_hint"], name, feature_label=resfams.hit_words(profile),
                             q_start=q_start, q_end=q_end, score=_float(hit.get("bitscore")), score_kind="bitscore", evalue=_float(hit.get("evalue")),
                             database=database, qualifiers=resfams.row_qualifiers(profile, self.resfams)),
                    )

    def _genefunction_feature_types(self) -> set[str]:
        """The feature types the genefunctions module gives rows of: every tool's, and the second row of a tool that has one (T690)."""
        types = {"antismash_smcog"}
        for spec in self.map.genefunction_tools.values():
            types.add(spec["feature_type"])
            if spec.get("also"):
                types.add(spec["also"]["feature_type"])
        return types

    def _smcog_trees(self, record: _Record, module: Any, path: str, *, modules: Mapping[str, Any], **_: Any) -> None:
        """Each tree belongs to the smCOG hit of its CDS (recorded on that row by :meth:`_genefunctions`); a tree with no
        smCOG hit is kept as ``antismash_other``."""
        name = "antismash.modules.smcog_trees"
        smcogs = ((((modules.get("antismash.detection.genefunctions") or {}).get("tools") or {}).get("smcogs") or {}).get("best_hits")) or {}
        for cds, tree in ((module or {}).get("trees") or {}).items():
            if cds not in smcogs:  # every other tree is recorded on its smCOG row
                self.other(record, name, f"{path}.trees[{cds}]", tree, "an smCOG tree with no smCOG hit", gene=cds)

    def _pfam(self, record: _Record, module: Any, path: str, *, module_name: str, **_: Any) -> None:
        """The Pfam hits of ``--clusterhmmer`` (region genes) and ``--fullhmmer`` (every gene): one row per accession and
        position, the two sources merged (same accession, same positions)."""
        name = module_name
        kind, level = self.map.part(name, "pfam_hit")
        database_path = Path(str((module or {}).get("database") or ""))
        version = database_path.parent.name if re.fullmatch(r"\d+(\.\d+)*", database_path.parent.name) else None
        database = self.harvest.database("Pfam-A", version)
        source = str((module or {}).get("tool") or name.rsplit(".", 1)[-1])
        for number, hit in enumerate((module or {}).get("hits") or []):
            if not isinstance(hit, dict) or not hit.get("identifier") or not hit.get("locus_tag"):
                self.other(record, name, f"{path}.hits[{number}]", hit, "a Pfam hit of an unknown shape")
                continue
            q_start, q_end = _protein_span(hit.get("protein_start"), hit.get("protein_end"))
            accession = str(hit["identifier"])
            self.add_gene(
                hit["locus_tag"],
                Fact(kind, accession.split(".")[0], level, name, feature_label=str(hit.get("description") or "") or None,
                     q_start=q_start, q_end=q_end, score=_float(hit.get("score")), score_kind="bitscore", evalue=_float(hit.get("evalue")),
                     database=database, qualifiers={"accession_version": accession, "name": hit.get("domain"), "sources": [source]}),
            )

    def _tigrfam(self, record: _Record, module: Any, path: str, **_: Any) -> None:
        name = "antismash.detection.tigrfam"
        kind, level = self.map.part(name, "tigrfam_hit")
        database = self.harvest.database("TIGRFAMs", None)  # antiSMASH's TIGRFam.hmm records no release
        for number, hit in enumerate((module or {}).get("hits") or []):
            if not isinstance(hit, dict) or not hit.get("identifier") or not hit.get("locus_tag"):
                self.other(record, name, f"{path}.hits[{number}]", hit, "a TIGRFAM hit of an unknown shape")
                continue
            q_start, q_end = _protein_span(hit.get("protein_start"), hit.get("protein_end"))
            self.add_gene(
                hit["locus_tag"],
                Fact(kind, str(hit["identifier"]), level, name, feature_label=str(hit.get("description") or "") or None,
                     q_start=q_start, q_end=q_end, score=_float(hit.get("score")), score_kind="bitscore", evalue=_float(hit.get("evalue")),
                     database=database, qualifiers={"name": hit.get("domain")}),
            )

    def _pfam2go(self, record: _Record, module: Any, path: str, **_: Any) -> None:
        """antiSMASH's Pfam-to-GO mapping applied to each Pfam row of a gene, as its own ``Pfam2GoResults.from_json``
        does: one row per GO term and gene, listing the Pfam accessions that carry it."""
        name = "antismash.modules.pfam2go"
        kind, level = self.map.part(name, "go_term")
        mapping = (module or {}).get("pfams") or {}
        for cds, facts in sorted(self.harvest.gene_facts.items()):
            if self.harvest.cds[cds].record_id != record.record_id:
                continue
            for fact in list(facts.values()):
                if fact.feature_type != "antismash_pfam":
                    continue
                for go_id, description in sorted((mapping.get(fact.feature_id) or {}).items()):
                    self.add_gene(cds, Fact(kind, str(go_id), level, name, feature_label=str(description), qualifiers={"pfam": [fact.feature_id]}))

    def _active_site_finder(self, record: _Record, module: Any, path: str, *, table: Any, **_: Any) -> None:
        """``--asf``: antiSMASH's findings on each checked domain (catalytic residues, scaffold motifs), as written, and (T534) the
        integrity state they give a PKS-type domain, read through ``antismash_asf_messages.yaml``. A sentence the table does not list
        stops the harvest (:class:`~funsuite_bgc_np.bgc_annotate.antismash_asf.UnrecognisedActiveSiteMessage`), for a gene of a
        consolidated BGC or not."""
        name = "antismash.modules.active_site_finder"
        kind, level = self.map.part(name, "checked_domain")
        integrity_kind, integrity_level = self.map.part(name, "integrity")
        messages = asf.load_table()
        for pairing in (module or {}).get("pairings") or []:
            domain_id = str(pairing[0]) if isinstance(pairing, (list, tuple)) and pairing else ""
            findings = table.checks.get(domain_id)
            domain = record.domains.get(domain_id)
            if findings is None or domain is None:
                self.harvest.count(name).unlinked += 1
                continue
            reading = asf.read_domain(
                messages, domain.name, findings, where=f"{path}.pairings[{domain_id}]", antismash_version=self.harvest.version
            )
            self.harvest.asf_readings.append(reading)
            self.add_gene(
                domain.cds,
                Fact(kind, domain.name, level, name, feature_label="; ".join(findings), q_start=domain.q_start, q_end=domain.q_end,
                     qualifiers={"domain_id": domain_id, "findings": list(findings)}),
            )
            if reading.state is not None:
                self.add_gene(
                    domain.cds,
                    Fact(integrity_kind, f"{domain.name}:{reading.state}", integrity_level, name,
                         feature_label=f"antiSMASH active-site finder, {domain.name}: {reading.state}", q_start=domain.q_start, q_end=domain.q_end,
                         qualifiers=asf.integrity_qualifiers(reading, messages, self.harvest.version, domain_id), method_tool=messages.method_name),
                )

    def _terpene(self, record: _Record, module: Any, path: str, **_: Any) -> None:
        name = "antismash.modules.terpene"
        domain_kind, domain_level = self.map.part(name, "terpene_domain")
        product_kind, product_level = self.map.part(name, "product")
        for number, prediction in ((module or {}).get("protocluster_predictions") or {}).items():
            protocluster = _int(number)
            for cds, domains in ((prediction or {}).get("cds_predictions") or {}).items():
                for domain in domains or []:
                    q_start, q_end = _protein_span(domain.get("start"), domain.get("end"))
                    self.add_gene(
                        cds,
                        Fact(domain_kind, str(domain.get("domain_type")), domain_level, name, feature_label=str(domain.get("domain_type")),
                             q_start=q_start, q_end=q_end,
                             qualifiers={"subtypes": list(domain.get("subtypes") or []), "reactions": domain.get("reactions") or [],
                                         "protoclusters": [protocluster]}),
                    )
            for product in (prediction or {}).get("products") or []:
                self.add_region(
                    record, record.protocluster_region.get(protocluster or -1),
                    Fact(product_kind, f"terpene:{product}", product_level, name, feature_label=str(product),
                                                 qualifiers={"protoclusters": [protocluster]}),
                    name,
                )

    def _t2pks(self, record: _Record, module: Any, path: str, **_: Any) -> None:
        name = "antismash.modules.t2pks"
        kind, level = self.map.part(name, "protocluster_prediction")
        for number, prediction in ((module or {}).get("protocluster_predictions") or {}).items():
            protocluster = _int(number)
            self.add_region(
                record, record.protocluster_region.get(protocluster or -1),
                Fact(
                    kind, f"t2pks:protocluster{protocluster}", level, name, qualifiers={"protoclusters": [protocluster], **snippet(prediction)}),
                name,
            )

    def _rrefinder(self, record: _Record, module: Any, path: str, **_: Any) -> None:
        name = "antismash.modules.rrefinder"
        kind, level = self.map.part(name, "rre_hit")
        for cds, hits in ((module or {}).get("hits_by_cds") or {}).items():
            for hit in hits or []:
                hit = hit if isinstance(hit, dict) else {"hit": hit}
                q_start, q_end = _protein_span(hit.get("query_start", hit.get("protein_start")), hit.get("query_end", hit.get("protein_end")))
                self.add_gene(
                    cds,
                    Fact(kind, str(hit.get("hit_id") or hit.get("domain") or "RRE"), level, name, q_start=q_start, q_end=q_end,
                         score=_float(hit.get("bitscore", hit.get("score"))), score_kind="bitscore", evalue=_float(hit.get("evalue")),
                         qualifiers=snippet(hit)),
                )

    def _ripp(self, record: _Record, module: Any, path: str, *, module_name: str, **_: Any) -> None:
        """The precursor peptides a RiPP module predicted (``Prepeptide.to_json``), by the locus that carries them;
        CompaRiPPson hits of their cores are kept as ``antismash_other``."""
        name = module_name
        kind, level = self.map.part(name, "precursor")
        short = name.rsplit(".", 1)[-1]
        motifs = (module or {}).get("motifs")
        items: list[tuple[str, Any]] = []
        if isinstance(motifs, dict):
            items = [(str(locus), motif) for locus, entries in motifs.items() for motif in entries or []]
        elif isinstance(motifs, list):
            items = [(str((motif or {}).get("locus_tag") or ""), motif) for motif in motifs]
        for number, (locus, motif) in enumerate(items):
            motif = motif if isinstance(motif, dict) else {"motif": motif}
            core = str(motif.get("core") or "")
            self.add_gene(
                locus,
                Fact(kind, f"{short}:{core or number}", level, name, feature_label=str(motif.get("peptide_class") or short),
                     score=_float(motif.get("score")), score_kind="precursor_score" if _float(motif.get("score")) is not None else None,
                     qualifiers=snippet(motif)),
            )
        for key in ("comparippson", "comparippson_results"):
            for number, result in enumerate((((module or {}).get(key) or {}).get("db_results")) or []):
                if (result or {}).get("hits"):
                    self.other(record, name, f"{path}.{key}.db_results[{number}]", result, "CompaRiPPson hits of a precursor core")

    def _tfbs(self, record: _Record, module: Any, path: str, **_: Any) -> None:
        """``--tfbs``: read and not ingested (T370, decision 42). Every PWM of antiSMASH 8.0.4's TFBS finder is a bacterial
        regulator's, so a hit on a fungal genome is evidence of nothing: each binding-site hit of every region is counted
        (``not_ingested``, the map's reason beside it in the summary) and none becomes a row."""
        name = "antismash.modules.tfbs_finder"
        by_region = (module or {}).get("hits_by_region")
        if by_region is None:
            return
        if not isinstance(by_region, dict) or not all(isinstance(hits, list) for hits in by_region.values()):
            self.harvest.notes.append(f"{path}.hits_by_region: TFBS hits of an unknown shape; not ingested and not counted")
            return
        self.harvest.count(name).not_ingested += sum(len(hits) for hits in by_region.values())

    def _tta(self, record: _Record, module: Any, path: str, **_: Any) -> None:
        """TTA codons (a bacterial regulation mark; antiSMASH looks for them only when the GC content reaches its
        threshold): a gene row on the CDS whose location holds the codon, E5 (P15)."""
        name = "antismash.modules.tta"
        kind, level = self.map.part(name, "tta_codon")
        cds_of_record = [entry for entry in self.harvest.cds.values() if entry.record_id == record.record_id]
        for codon in (module or {}).get("TTA codons") or []:
            start, strand = _int((codon or {}).get("start")), _int((codon or {}).get("strand"))
            holder = next(
                (entry for entry in cds_of_record if start is not None and any(a <= start and start + 3 <= b for a, b, _ in entry.parts)),
                None,
            )
            if holder is None or start is None:
                self.harvest.count(name).unlinked += 1
                continue
            self.add_gene(
                holder.name,
                Fact(kind, f"TTA:{start + 1}", level, name, feature_label="TTA leucine codon",
                     qualifiers={"genome_start": start + 1, "strand": strand, "policy": "P15: never a role or a level"}),
            )

    def _cassis(self, record: _Record, module: Any, path: str, *, cassis: Any, **_: Any) -> None:
        """The motif and site facts of each CASSIS prediction of the record (``read_antismash_cassis_anchors``), a BGC row
        of every consolidated BGC that holds its anchor gene; the borders themselves are BGC Mining's. The ``promoters`` CASSIS
        searched are counted, not ingested."""
        name = CASSIS_MODULE
        kind, level = self.map.part(name, "prediction")
        holders: dict[str, list[str]] = {}
        for bgc in self.bgcs:
            for tag in bgc.locus_tags:
                holders.setdefault(tag, []).append(bgc.bgc_id)
        for anchor, predictions in sorted(cassis.predictions.items()):
            for prediction in predictions:
                if prediction.record_id != record.record_id:
                    continue
                cds = self.harvest.cds.get(self.harvest.resolve(anchor) or "")
                bgcs = sorted({b for identifier in (cds.identifiers if cds else (anchor,)) for b in holders.get(identifier, [])})
                if not bgcs:
                    self.harvest.count(name).unlinked += 1
                    continue
                meta = prediction.metadata
                for bgc_id in bgcs:
                    self.add_bgc(
                        bgc_id,
                        Fact(kind, f"cassis:{anchor}", level, name, feature_label=str(meta.get("note") or "") or None,
                             q_start=prediction.start, q_end=prediction.end, score=_float(meta.get("motif_score")), score_kind="cassis_motif_score",
                             qualifiers={"coord_system": "genome", "record": record.record_id, "anchor": anchor, "first_gene": prediction.first_gene,
                                         "last_gene": prediction.last_gene, "in_antismash_region": prediction.in_antismash_region,
                                         **{key: meta.get(key) for key in ("motif_left", "motif_right", "motif_score_left", "motif_score_right",
                                                                            "abundance", "abundance_left", "abundance_right", "genes",
                                                                            "promoters", "promoter_left", "promoter_right", "contig_edge",
                                                                            "subregion_number") if key in meta}}),
                    )

    def _clusterblast(self, record: _Record, module: Any, path: str, **_: Any) -> None:
        """KnownClusterBlast (MIBiG, ``mibig_similarity``), ClusterBlast and SubClusterBlast (``antismash_clusterblast``):
        every ranked reference of each region, with its scores and the query genes it pairs."""
        name = "antismash.modules.clusterblast"
        for search in ("knowncluster", "general", "subcluster"):
            block = (module or {}).get(search) or {}
            if not block:
                continue
            part = {"knowncluster": "knownclusterblast", "general": "clusterblast", "subcluster": "subclusterblast"}[search]
            kind, level = self.map.part(name, part)
            if search == "knowncluster":
                # T536: the release the KnownClusterBlast directory says it is (MIBiG 5.0rc1, a pre-release, for the build
                # `funsuite setup --tools kcb_mibig5` installs; antiSMASH's own 4.0 otherwise), never the directory's number.
                from ..kcb_mibig5 import data_version_label

                block = {**block, "data_version": data_version_label(block.get("data_version"))}
                database = self.harvest.database("MIBiG", block.get("data_version"))
            elif search == "general":
                database = self.harvest.database("antiSMASH ClusterBlast", block.get("data_version"))
            else:
                database = None  # antiSMASH's own subcluster data: its version names it
            for result in block.get("results") or []:
                region = _int((result or {}).get("region_number"))
                for rank, pair in enumerate((result or {}).get("ranking") or [], start=1):
                    if not isinstance(pair, list) or len(pair) != 2 or not isinstance(pair[0], dict):
                        self.other(record, name, f"{path}.{search}.results", pair, "a ranking entry of an unknown shape")
                        continue
                    reference, scoring = pair[0], pair[1] if isinstance(pair[1], dict) else {}
                    queries = sorted(
                        {str(entry).split("|")[4] for entry, *_ in scoring.get("pairings") or [] if len(str(entry).split("|")) > 4}
                    )
                    if search == "knowncluster":
                        hit = _kcb_top_hit(reference, scoring, block.get("data_version"))
                        make = Fact(
                            kind, f"knownclusterblast:{hit.get('accession')}", level, name, feature_label=str(hit.get("description") or "") or None,
                            score=_float(hit.get("similarity")), score_kind="kcb_similarity_percent", database=database,
                            qualifiers={"rank": rank, "query_genes": queries, **{k: v for k, v in hit.items() if k not in ("method", "data_version")}})
                    else:
                        make = Fact(
                            kind, f"{part}:{reference.get('accession')}:{reference.get('cluster_label')}", level, name,
                            feature_label=str(reference.get("description") or "") or None, score=_float(scoring.get("similarity")),
                            score_kind="clusterblast_similarity_percent", database=database,
                            qualifiers={"rank": rank, "query_genes": queries, "pairings": len(scoring.get("pairings") or []),
                                        **{k: reference.get(k) for k in ("accession", "cluster_label", "cluster_type", "start", "end")},
                                        **{k: scoring.get(k) for k in ("hits", "core_gene_hits", "blast_score", "synteny_score", "core_bonus")}})
                    self.add_region(record, region, make, name, adjust=self.judge_kcb(record) if search == "knowncluster" else None)

    def _cluster_compare(self, record: _Record, module: Any, path: str, **_: Any) -> None:
        """ClusterCompare against MIBiG (``--cc-mibig``): every scored reference of each region and comparison mode."""
        name = "antismash.modules.cluster_compare"
        kind, level = self.map.part(name, "mibig_comparison")
        for db_name, db in ((module or {}).get("db_results") or {}).items():
            database = self.harvest.database(f"{db_name} (ClusterCompare)", None)
            for region, modes in ((db or {}).get("by_region") or {}).items():
                for mode, result in (modes or {}).items():
                    references = (result or {}).get("reference_regions") or {}
                    hits = (result or {}).get("hits") or {}
                    for reference_id, score in ((result or {}).get("scores_by_region") or {}).items():
                        reference = references.get(reference_id) or {}
                        queries = sorted({str(h.get("query_cds_name")) for h in (hits.get(reference_id) or {}).values() if isinstance(h, dict)})
                        self.add_region(
                            record, _int(region),
                            Fact(
                                kind, f"clustercompare:{mode}:{''.join(str(reference_id).split())}", level, name,
                                feature_label=str(reference.get("description") or "") or None, score=_float(score), score_kind="clustercompare_score",
                                database=database,
                                qualifiers={"mode": mode, "reference": reference_id, "accession": reference.get("accession"),
                                            "organism": reference.get("organism"), "products": reference.get("products"), "query_genes": queries}),
                            name,
                        )


# --------------------------------------------------------------------------- the annotator


def _scope_fingerprint(
    proteins: Mapping[str, ProteinInput], links: Mapping[str, list[tuple[str, str]]], bgcs: Sequence[BgcInput] = ()
) -> str:
    text = json.dumps(
        {
            "proteins": [[key, list(p.locus_tags)] for key, p in sorted(proteins.items())],
            "links": {k: sorted(v) for k, v in sorted(links.items())},
            # the genes of each BGC decide the KnownClusterBlast rows' query coverage and eligibility (T479), and its core extent's
            # the denominator of the coverage floor (T503; None: the consolidated report records no core)
            **({"bgc_genes": [[bgc.bgc_id, list(bgc.locus_tags)] for bgc in sorted(bgcs, key=lambda b: b.bgc_id)]} if bgcs else {}),
            # the strands of the genes (T615: the collinearity's orientation of each block)
            **(
                {"bgc_strands": [[bgc.bgc_id, [(bgc.gene_coordinates.get(t) or (None, None, None))[2] for t in bgc.locus_tags]] for bgc in sorted(bgcs, key=lambda b: b.bgc_id)]}
                if bgcs
                else {}
            ),
            **(
                {
                    "bgc_core_extent": [
                        [bgc.bgc_id, None if bgc.core_extent_locus_tags is None else list(bgc.core_extent_locus_tags)]
                        for bgc in sorted(bgcs, key=lambda b: b.bgc_id)
                    ]
                }
                if bgcs
                else {}
            ),
        },
        separators=(",", ":"),
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def antismash_region_links(consolidated_report: Path) -> tuple[bool, dict[str, list[tuple[str, str]]]]:
    """``(antiSMASH ran, {bgc id: [(scaffold, antiSMASH region id)]})`` from the consolidated report: whether its
    ``metadata.tool_runs`` names antiSMASH's run, and the antiSMASH regions each consolidated BGC merged."""
    report = ConsolidatedSampleReport.model_validate(read_report(consolidated_report))
    ran = ANTISMASH_TOOL_RUN in ((report.metadata or {}).get("tool_runs") or {})
    links = {
        bgc.consolidated_id: [
            (bgc.scaffold, str(evidence.original_id))
            for evidence in bgc.tool_predictions
            if evidence.tool_name == ANTISMASH_TOOL_RUN and evidence.original_id
        ]
        for bgc in report.bgcs
    }
    return ran, links


@register_annotator
class AntismashHarvest(Annotator):
    """``antismash_harvest`` (T267, spec §8): every annotation of the sample's BGC Mining antiSMASH run, as evidence rows.
    Runs no tool: :meth:`describe` reads the JSON once (its sha256 is the cache key), :meth:`annotate` and
    :meth:`annotate_bgcs` hand out the rows."""

    name = ANNOTATOR
    tool = TOOL
    required_tools = ()  # reads BGC Mining's files; nothing to verify at pre-flight beyond them
    reads_bgc_mining_tools = ("antismash",)
    chunk_size = 1_000_000  # a lookup: every protein in one chunk
    cpus_per_chunk = 1
    bgc_rows = True

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._gene_rows: dict[str, list[dict[str, Any]]] = {}
        self._bgc_rows: dict[str, list[dict[str, Any]]] = {}

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        ran, links = antismash_region_links(context.consolidated_report)
        antismash_dir = ResultsLayout(context.sample_dir).locate(ANTISMASH_DIR)
        if not ran and not antismash_dir.is_dir():
            raise AntismashOutputMissing(
                "antiSMASH was not part of this sample's BGC Mining run (the consolidated report records no "
                f"{ANTISMASH_TOOL_RUN} run and {antismash_dir} does not exist): there is nothing to harvest. Run BGC Mining "
                "with antiSMASH, or leave antismash_harvest out of the annotators."
            )
        scope_tags = {tag for protein in context.proteins.values() for tag in protein.locus_tags}
        # the installed Resfams.hmm gives a bacterial_amr_model_hit row its profile's accession and GA cut-offs (T690); not reading it costs those and nothing else
        resfams_database, resfams_reason = resfams.read_database()
        reader = _Reader(antismash_dir, context.sample_dir, scope_tags, context.bgcs, links, resfams_database, resfams_reason)
        harvest = reader.read()
        version_sources = {name: database.version_source for name, database in harvest.databases.items()}

        gene_rows: dict[str, list[dict[str, Any]]] = {}
        mismatched: list[str] = []
        not_in_run: list[str] = []
        for key, protein in context.proteins.items():
            merged: dict[tuple, Fact] = {}
            for tag in protein.locus_tags:
                name = harvest.resolve(tag)
                if name is None:
                    not_in_run.append(tag)
                    continue
                if harvest.cds[name].seq_key != key:
                    mismatched.append(tag)
                    continue
                for fact_key, fact in harvest.gene_facts.get(name, {}).items():
                    if fact_key in merged:
                        merged[fact_key].merge(fact)
                    else:
                        merged[fact_key] = Fact(**{**fact.__dict__, "qualifiers": dict(fact.qualifiers)})
            gene_rows[key] = [fact.row(harvest.version, version_sources) for _, fact in sorted(merged.items(), key=lambda item: str(item[0]))]
        bgc_rows = {
            bgc_id: [fact.row(harvest.version, version_sources) for _, fact in sorted(facts.items(), key=lambda item: str(item[0]))]
            for bgc_id, facts in harvest.bgc_facts.items()
        }
        notes = list(dict.fromkeys(harvest.notes))
        if mismatched:
            notes.append(
                f"{len(mismatched)} gene(s) of the consolidated BGCs have another translation in the antiSMASH JSON than in "
                f"BGC Mining's GenBank, so none of antiSMASH's rows is reported for them: {', '.join(sorted(mismatched)[:20])}"
            )
        if not_in_run:
            notes.append(
                f"{len(not_in_run)} gene(s) of the consolidated BGCs are not CDS of the antiSMASH run: "
                f"{', '.join(sorted(not_in_run)[:20])}"
            )
        with self._lock:
            self._gene_rows, self._bgc_rows = gene_rows, bgc_rows
        summary = self._summary(harvest, gene_rows, bgc_rows, context, mismatched, not_in_run)
        amr_rows = summary["resistance_models"]["gene_rows"]
        if amr_rows and not harvest.resfams.get("read"):
            notes.append(
                f"{amr_rows} {resfams.FEATURE_TYPE} row(s) carry the profile name antiSMASH recorded and no accession, description or GA cut-off "
                f"({harvest.resfams.get('reason')}): profile_metadata is {resfams.METADATA_FILE_NOT_READ}"
            )
        context.log(
            f"{ANNOTATOR}: antiSMASH {harvest.version} ({', '.join(harvest.reports)}): "
            f"{summary['coverage']['module_keys']} module key(s), {summary['coverage']['percent']} % mapped "
            f"({summary['coverage']['antismash_other']} kept as antismash_other); {summary['rows']['gene_rows']} gene row(s) on "
            f"{summary['rows']['genes']} gene(s), {summary['rows']['bgc_rows']} BGC row(s) on {summary['rows']['bgcs']} BGC(s)"
            + "".join(
                f"; {summary['modules'][name]['not_ingested']} {name} entr(ies) read and not ingested"
                for name in summary["coverage"]["modules_not_ingested"]
            )
            + (f"; {amr_rows} bacterial AMR model hit(s) (Resfams, E5, informing no level)" if amr_rows else "")
        )
        reports = [{"file": file, "sha256": harvest.report_sha256[file]} for file in harvest.reports]
        return AnnotatorDescription(
            tool_version=harvest.version,
            version_source="live",
            databases=tuple(sorted(harvest.databases.values(), key=lambda database: database.name)),
            parameters={
                "antismash_reports": reports,
                "harvest_map": {"map_version": harvest_map().map_version, "sha256": harvest_map().sha256},
                "active_site_messages": {"version": asf.load_table().version, "sha256": asf.load_table().sha256},
                # the identity of the installed Resfams.hmm (or why it was not read): it decides the accession of a bacterial_amr_model_hit row (T690)
                "resfams": dict(harvest.resfams),
                "harvest_version": HARVEST_VERSION,
                "scope_sha256": _scope_fingerprint(context.proteins, links, context.bgcs),
            },
            command=(),
            inputs=tuple(harvest.reports),
            notes=tuple(notes),
            summary=summary,
        )

    def _summary(
        self,
        harvest: Harvest,
        gene_rows: Mapping[str, list[dict[str, Any]]],
        bgc_rows: Mapping[str, list[dict[str, Any]]],
        context: AnnotatorContext,
        mismatched: Sequence[str],
        not_in_run: Sequence[str],
    ) -> dict[str, Any]:
        """The run's summary: the coverage of every JSON key, the rows per feature type as the tables hold them (gene rows
        once per locus tag that carries the protein), and what each module gave."""
        by_type: dict[str, dict[str, Any]] = {}
        genes_with: dict[str, set[str]] = {}
        for key, rows in gene_rows.items():
            tags = context.proteins[key].locus_tags
            for row in rows:
                entry = by_type.setdefault(row["feature_type"], {"gene_rows": 0, "genes": 0, "bgc_rows": 0, "bgcs": 0})
                entry["gene_rows"] += len(tags)
                genes_with.setdefault(row["feature_type"], set()).update(tags)
        for feature_type, tags in genes_with.items():
            by_type[feature_type]["genes"] = len(tags)
        for rows in bgc_rows.values():
            for feature_type in {row["feature_type"] for row in rows}:
                by_type.setdefault(feature_type, {"gene_rows": 0, "genes": 0, "bgc_rows": 0, "bgcs": 0})["bgcs"] += 1
            for row in rows:
                by_type[row["feature_type"]]["bgc_rows"] += 1
        modules = harvest.keys.get("modules", {})
        present = {name: entry for name, entry in modules.items() if entry["status"] != "absent"}
        other = sorted(name for name, entry in present.items() if entry["status"] == "other")
        left_out = sorted(name for name, entry in present.items() if entry["status"] == "not_ingested")
        return {
            "antismash_version": harvest.version,
            "reports": list(harvest.reports),
            "harvest_map": {"map_version": harvest_map().map_version, "checked_against": harvest_map().antismash_version},
            "coverage": {
                "module_keys": len(present),
                "harvested": len(present) - len(other) - len(left_out),
                "not_ingested": len(left_out),
                "antismash_other": len(other),
                "modules_kept_as_other": other,
                "modules_not_ingested": left_out,
                "percent": 100.0 if present else 0.0,
            },
            "keys": {
                section: dict(sorted(entries.items()))
                for section, entries in sorted(harvest.keys.items())
            },
            "modules": {name: harvest.counts.get(name, ModuleCount()).as_dict() for name in sorted(harvest.counts)},
            "active_site_finder": asf.summarise(asf.load_table(), harvest.asf_readings),
            "resistance_models": self._resistance_models(harvest, gene_rows, context),
            "rows_by_feature_type": dict(sorted(by_type.items())),
            "rows": {
                "gene_rows": sum(entry["gene_rows"] for entry in by_type.values()),
                "genes": len({tag for tags in genes_with.values() for tag in tags}),
                "bgc_rows": sum(len(rows) for rows in bgc_rows.values()),
                "bgcs": sum(1 for rows in bgc_rows.values() if rows),
            },
            "genes_with_another_translation": sorted(mismatched),
            "genes_not_in_the_run": sorted(not_in_run),
        }

    @staticmethod
    def _resistance_models(harvest: Harvest, gene_rows: Mapping[str, list[dict[str, Any]]], context: AnnotatorContext) -> dict[str, Any]:
        """What the harvest says of antiSMASH's Resfams call (T690): the model set and threshold, the installed file, and the profiles that fired (gene
        rows once per locus tag that carries the protein, like ``rows_by_feature_type``)."""
        fired: dict[str, int] = {}
        for key, rows in gene_rows.items():
            for row in rows:
                if row["feature_type"] == resfams.FEATURE_TYPE:
                    fired[row["feature_id"]] = fired.get(row["feature_id"], 0) + len(context.proteins[key].locus_tags)
        return {
            "feature_type": resfams.FEATURE_TYPE,
            "model_set": resfams.MODEL_SET,
            "threshold_mode": resfams.THRESHOLD_MODE,
            "resfams_hmm": dict(harvest.resfams),
            "gene_rows": sum(fired.values()),
            "profiles_hit": dict(sorted(fired.items())),
        }

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            return {protein.seq_key: list(self._gene_rows.get(protein.seq_key, [])) for protein in proteins}

    def annotate_bgcs(self, bgcs: Sequence[BgcInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            return {bgc.bgc_id: list(self._bgc_rows.get(bgc.bgc_id, [])) for bgc in bgcs}
