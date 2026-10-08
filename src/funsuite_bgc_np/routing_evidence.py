"""Step 2 routing evidence: the per-core facts the structure routing reads, parsed from files on disk (T227).

Structure routing (``docs/step_02_structure_routing.md``) needs, for every core enzyme of a BGC, what the Step 1
tools already wrote and the repository parsers do not keep. This module only **parses those files**: it runs no
tool, opens no network connection, downloads nothing and decides no route, class or gate.

* the antiSMASH **region GenBank** of the BGC, chosen exactly as RAIChU chooses it
  (:func:`~funsuite_bgc_np.step2_structure_predictor.antismash_region_lookup`) and shifted by its origin
  (:func:`~funsuite_bgc_np.step2_structure_predictor.antismash_region_origin`, T150): per CDS the rule that
  nominated the protein (``gene_functions``: ``biosynthetic (rule-based-clusters) NRPS: Condensation``), the
  ``aSModule`` records, the NRPS/PKS ``aSDomain`` features with their subtypes and the ``region`` qualifier
  ``contig_edge``;
* the antiSMASH **JSON**: the ``active_site_finder`` pairings (PKS, thioesterase and p450 checks only) and the
  ``nrps_pks`` module's ``region_predictions``, antiSMASH's own core structure of the BGC's region, recorded as
  ``hint_smiles`` (T229, :func:`region_hints`; never from the GenBank ``cand_cluster`` qualifier, which Biopython cuts);
* FunBGCeX's per-protein ``<genome>_analysis.csv`` (``results/<genome>_results/CSVs/``): ``core`` and
  ``domain_organization`` (its ``..._analysis_modified.csv`` twin is not read);
* f-BGM's ``putative_core_enzyme`` map, which the consolidated report keeps on the BGC's ``ToolEvidence``.

The result is one :class:`~funsuite_bgc_np.consolidation.models.CoreEvidence` per protein that at least one
routing tool (antiSMASH, FunBGCeX, f-BGM) nominated, keyed by the locus tag: the union rule, in which another
tool's silence is not a conflict. CoreFinder's and BGC-MAC's product classes, icsbgc's and SMIPS's anchors and
CASSIS's boundaries are not read here: they nominate no core.

Absent and unreadable are different things. A file that is not there (a tool that was not run for the sample, an
antiSMASH run that wrote no JSON) leaves its evidence empty and says so in the evidence (``region_file`` ``None``,
a count ``None``); nothing is guessed and nothing is downloaded. A file that is there and cannot be read (cut,
empty, not UTF-8, not the expected layout) is an :class:`EvidenceProblem`, which the Step 2 orchestrator records as
a ``routing-evidence`` entry of ``step2_warnings`` (T115); the BGC is still written and that evidence stays
absent. Coordinates are 1-based inclusive on the scaffold, and a strand nobody recorded is ``0``, never forward.
"""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from Bio import SeqIO

from .consolidation.models import (
    ConsolidatedBGC,
    CoreDomain,
    CoreEvidence,
    CoreIntegrity,
    CoreIntegrityCheck,
    CoreModule,
    CoreModuleCounts,
    CoreSourceLabel,
    HintSmiles,
    ToolEvidence,
    heuristic_method,
    upstream_method,
)
from .consolidation.ontology import standardize_scaffold_name
from .step2_structure_predictor import (
    STRAND_NOT_RECORDED,
    antismash_json_files,
    antismash_region_lookup,
    antismash_region_origin,
    collinear_order,
    error_text,
)
from .structure_completeness import (
    CONSUMER_ADMET_AI,
    CONSUMER_BGC_MAP,
    CONSUMER_CLASSYFIRE,
    CONSUMER_DEEPPK,
    CONSUMER_MOLECULAR_WEIGHT,
    CONSUMER_NPCLASSIFIER,
    TOOLKIT_PIKACHU,
    assess_structure,
)

#: The names the three routing tools carry in :attr:`CoreSourceLabel.tool` and :attr:`CoreDomain.source`.
TOOL_ANTISMASH = "antiSMASH"
TOOL_FUNBGCEX = "FunBGCeX"
TOOL_FBGM = "f-BGM"

#: ``CoreEvidence.method``: what FunSuite reads from the tools' records (module counts, ``has_sat``, ``has_pt``,
#: ``release_domain`` and ``integrity.flag``). The records themselves are parsed unchanged.
CORE_EVIDENCE_METHOD = heuristic_method("core-evidence")

#: The ``aSTool`` of the ``aSDomain`` features that make up an NRPS/PKS architecture (the others are TIGRFam hits).
NRPS_PKS_DOMAINS_TOOL = "nrps_pks_domains"
#: antiSMASH's own sets (``ADENYLATIONS`` and ``CARRIER_PROTEINS`` of ``detection/nrps_pks_domains/module_identification.py``,
#: antiSMASH 8.0.4): an A-T module is an ``nrps`` module with a domain of each. The carrier set is wider than
#: ``PCP`` / ``PP-binding`` / ``ACP``: antiSMASH names the carrier of a reductase-ending NRPS-like enzyme ``PKS_PP``
#: (``AFUA_6G08560``), and ``ACP_beta`` is a carrier too.
ADENYLATION_DOMAINS = frozenset({"AMP-binding", "A-OX"})
CARRIER_PROTEINS = frozenset({"ACP", "ACP_beta", "PCP", "PKS_PP", "PP-binding"})
#: The release domains, as each tool names them: antiSMASH's ``aSDomain`` names and FunBGCeX's domain-order tokens.
RELEASE_DOMAINS = {TOOL_ANTISMASH: frozenset({"Thioesterase", "TD"}), TOOL_FUNBGCEX: frozenset({"TE", "R", "R/DKC", "CT"})}

ACTIVE_SITE_FINDER_MODULE = "antismash.modules.active_site_finder"
NRPS_PKS_MODULE = "antismash.modules.nrps_pks"
#: The consumers a ``hint_smiles`` is never offered to (the keys of ``HintSmiles.withheld``, the vocabulary of
#: ``metadata.withheld``) and the reason each one states (decision D15).
HINT_WITHHELD_CONSUMERS = (
    CONSUMER_BGC_MAP,
    CONSUMER_NPCLASSIFIER,
    CONSUMER_CLASSYFIRE,
    CONSUMER_MOLECULAR_WEIGHT,
    CONSUMER_ADMET_AI,
    CONSUMER_DEEPPK,
)
HINT_WITHHELD_REASON = (
    "hint_smiles is antiSMASH's own structure for an assumed collinear module order, not a structure FunSuite predicted "
    "(decision D15): it is recorded and shown as a hint, and no scorer or service is run on it"
)
#: ``<record id>.region<NNN>.gbk``: antiSMASH's name for a region GenBank; the JSON keys ``region_predictions`` by the number.
_REGION_FILE_NAME = re.compile(r"^(?P<record>.+)\.region(?P<number>\d+)\.gbk$")

#: ``results/<genome>_results/CSVs/<genome>_analysis.csv`` below a FunBGCeX output directory; the pattern does not
#: match the ``<genome>_analysis_modified.csv`` twin.
FUNBGCEX_ANALYSIS_PATTERN = "results/*/CSVs/*_analysis.csv"
FUNBGCEX_ANALYSIS_COLUMNS = ("locus_tag", "scaffold", "start", "end", "core", "domain_organization")

#: ``biosynthetic (rule-based-clusters) <rule>: <component>``: the rule that nominated a core protein. The
#: ``biosynthetic-additional`` lines (no colon) are components of a pathway, not nominations.
_RULE_NOMINATION = re.compile(r"^biosynthetic \(rule-based-clusters\) (?P<rule>[^:]+): (?P<component>.+)$")
_REGION_FILE_NUMBER = re.compile(r"\.region(?P<number>\d+)\.gbk$")
#: ``<what>: True`` / ``<what>: False`` among the sentences of an ``active_site_finder`` pairing.
_ACTIVE_SITE_OUTCOME = re.compile(r"^(?P<what>.+): (?P<outcome>True|False)$")


@dataclass(frozen=True)
class EvidenceProblem:
    """A file that is there and could not be read (a missing file is not one): what to tell the reader."""

    message: str
    file: str | None = None


# ---------------------------------------------------------------------------------------------------------------
# antiSMASH region GenBank
# ---------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class RegionCds:
    """A CDS of a region GenBank with the rules (``rule-based-clusters``) that nominated it."""

    locus_tag: str
    start: int
    end: int
    strand: int
    rules: tuple[str, ...]


@dataclass(frozen=True)
class RegionDomain:
    """An NRPS/PKS ``aSDomain`` of a region GenBank, in scaffold coordinates."""

    domain_id: str
    name: str
    locus_tag: str
    start: int
    end: int
    strand: int
    subtype: str | None


@dataclass(frozen=True)
class RegionModule:
    """An ``aSModule`` of a region GenBank, in scaffold coordinates."""

    type: str
    complete: bool | None
    starter: bool
    final: bool
    iterative: bool
    domain_ids: tuple[str, ...]
    locus_tags: tuple[str, ...]
    start: int
    end: int
    strand: int


@dataclass(frozen=True)
class RegionEvidence:
    """What :func:`read_region_evidence` found in one antiSMASH region GenBank."""

    name: str
    region_id: str | None
    contig_edge: bool | None
    cds: dict[str, RegionCds]
    domains: dict[str, RegionDomain]
    modules: tuple[RegionModule, ...]


def _qualifier(qualifiers: dict[str, Any], key: str) -> str:
    values = qualifiers.get(key) or [""]
    return str(values[0])


def _strand_of(location: Any) -> int:
    """``1`` or ``-1``; ``0`` (:data:`STRAND_NOT_RECORDED`) for a location with no single strand."""
    return int(location.strand) if location.strand in (1, -1) else STRAND_NOT_RECORDED


def _domain_name_from_id(domain_id: str, locus_tags: tuple[str, ...]) -> str:
    """The domain name inside an antiSMASH ``domain_id`` (``nrpspksdomains_<locus>_<name>.<n>``), for a module whose
    domain has no ``aSDomain`` feature in the file."""
    text = re.sub(r"\.\d+$", "", domain_id.removeprefix("nrpspksdomains_"))
    for locus_tag in locus_tags:
        if text.startswith(f"{locus_tag}_"):
            return text[len(locus_tag) + 1 :]
    return text


def read_region_evidence(path: Path | str) -> RegionEvidence:
    """Parse one antiSMASH region GenBank (``<record>.regionNNN.gbk``) for the routing evidence.

    Coordinates are 1-based inclusive on the scaffold: the region file's own numbers shifted by its
    ``Orig. start`` (:func:`antismash_region_origin`, T150).

    Raises:
        OSError: the file cannot be read.
        ValueError: the file is cut inside its feature table, is not UTF-8, or holds no GenBank record
            (``SeqIO.parse`` yields none, and no error, for an empty file).
    """
    gbk_path = Path(path)
    cds: dict[str, RegionCds] = {}
    domains: dict[str, RegionDomain] = {}
    modules: list[RegionModule] = []
    contig_edge: bool | None = None
    region_number: str | None = None
    records_read = 0
    for record in SeqIO.parse(str(gbk_path), "genbank"):
        records_read += 1
        # A record-level GenBank, or a region file without `Orig. start` (the harvester says so), is read as written.
        origin = antismash_region_origin(record) or 0
        for feature in record.features:
            quals = feature.qualifiers
            start = int(feature.location.start) + 1 + origin
            end = int(feature.location.end) + origin
            if feature.type == "region":
                value = _qualifier(quals, "contig_edge")
                if value in ("True", "False"):
                    contig_edge = value == "True"
                region_number = _qualifier(quals, "region_number") or region_number
            elif feature.type == "CDS":
                locus_tag = _qualifier(quals, "locus_tag")
                if not locus_tag:
                    continue
                rules: list[str] = []
                for line in quals.get("gene_functions", []):
                    match = _RULE_NOMINATION.match(str(line).strip())
                    if match and match.group("rule").strip() not in rules:
                        rules.append(match.group("rule").strip())
                cds[locus_tag] = RegionCds(locus_tag, start, end, _strand_of(feature.location), tuple(rules))
            elif feature.type == "aSDomain" and _qualifier(quals, "aSTool") == NRPS_PKS_DOMAINS_TOOL:
                domain_id = _qualifier(quals, "domain_id")
                if not domain_id:
                    continue
                subtypes = [str(s) for s in quals.get("domain_subtypes", []) if str(s)]
                domains[domain_id] = RegionDomain(
                    domain_id=domain_id,
                    name=_qualifier(quals, "aSDomain"),
                    locus_tag=_qualifier(quals, "locus_tag"),
                    start=start,
                    end=end,
                    strand=_strand_of(feature.location),
                    subtype=", ".join(subtypes) if subtypes else None,
                )
            elif feature.type == "aSModule":
                modules.append(
                    RegionModule(
                        type=_qualifier(quals, "type") or "unknown",
                        complete=True if "complete" in quals else (False if "incomplete" in quals else None),
                        starter="starter_module" in quals,
                        final="final_module" in quals,
                        iterative="iterative" in quals,
                        domain_ids=tuple(str(d) for d in quals.get("domains", [])),
                        locus_tags=tuple(str(t) for t in quals.get("locus_tags", [])),
                        start=start,
                        end=end,
                        strand=_strand_of(feature.location),
                    )
                )
    if not records_read:
        raise ValueError("no GenBank record found (empty or not a GenBank file)")
    if region_number is None:
        by_name = _REGION_FILE_NUMBER.search(gbk_path.name)
        region_number = by_name.group("number") if by_name else None
    return RegionEvidence(
        name=gbk_path.name,
        region_id=f"region{int(region_number):03d}" if region_number and region_number.isdigit() else None,
        contig_edge=contig_edge,
        cds=cds,
        domains=domains,
        modules=tuple(modules),
    )


def module_domain_names(module: RegionModule, region: RegionEvidence) -> list[str]:
    """The domain names of a module in protein order (the ``aSDomain`` name of each ``domain_id`` it lists)."""
    return [
        region.domains[domain_id].name if domain_id in region.domains else _domain_name_from_id(domain_id, module.locus_tags)
        for domain_id in module.domain_ids
    ]


def module_owner(module: RegionModule, region: RegionEvidence) -> str | None:
    """The locus tag of the protein a module belongs to: the one carrying its first domain."""
    for domain_id in module.domain_ids:
        if domain_id in region.domains and region.domains[domain_id].locus_tag:
            return region.domains[domain_id].locus_tag
    return module.locus_tags[0] if module.locus_tags else None


def is_antismash_at_module(module: RegionModule, names: list[str]) -> bool:
    """An A-T module: an ``nrps`` module with an adenylation and a carrier-protein domain (the initiation module counts)."""
    return (
        module.type == "nrps"
        and any(name in ADENYLATION_DOMAINS for name in names)
        and any(name in CARRIER_PROTEINS for name in names)
    )


# ---------------------------------------------------------------------------------------------------------------
# FunBGCeX per-protein analysis
# ---------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class FunbgcexRow:
    """One protein of ``<genome>_analysis.csv``; ``start`` is 1-based inclusive (the file writes a 0-based start)."""

    locus_tag: str
    scaffold: str
    start: int
    end: int
    labels: tuple[str, ...]  # the classes of ``core`` (``ICS,NRPS-like`` is two); empty for ``none``
    domains: tuple[str, ...]  # the tokens of ``domain_organization`` in order; empty for ``none``


@dataclass
class FunbgcexTable:
    """Every protein row of the FunBGCeX analysis files of a sample, and what could not be read."""

    rows: list[FunbgcexRow] = field(default_factory=list)
    by_locus: dict[str, list[FunbgcexRow]] = field(default_factory=dict)
    files: list[str] = field(default_factory=list)
    problems: list[EvidenceProblem] = field(default_factory=list)


def split_core_labels(core: str) -> tuple[str, ...]:
    """The classes of a FunBGCeX ``core`` value: split on the commas outside parentheses, ``none`` is no class."""
    labels: list[str] = []
    depth, current = 0, ""
    for char in core:
        if char == "(":
            depth += 1
        elif char == ")":
            depth = max(0, depth - 1)
        if char == "," and depth == 0:
            labels.append(current)
            current = ""
        else:
            current += char
    labels.append(current)
    return tuple(label.strip() for label in labels if label.strip() and label.strip().lower() != "none")


def split_domain_order(order: str) -> tuple[str, ...]:
    """The tokens of a FunBGCeX ``domain_organization`` (``A-T-C-A-T-CT``); ``none`` is no order."""
    order = order.strip()
    if not order or order.lower() == "none":
        return ()
    return tuple(token.strip() for token in order.split("-") if token.strip())


def count_adjacent_at(tokens: tuple[str, ...] | list[str]) -> int:
    """The FunBGCeX A-T module count: the adjacent ``A``, ``T`` tokens of a domain order."""
    return sum(1 for first, second in zip(tokens, tokens[1:], strict=False) if first == "A" and second == "T")


def funbgcex_analysis_files(funbgcex_dir: Path) -> list[Path]:
    """The ``<genome>_analysis.csv`` files below a FunBGCeX output directory (the ``_modified.csv`` twin excluded)."""
    return sorted(funbgcex_dir.glob(FUNBGCEX_ANALYSIS_PATTERN))


def read_funbgcex_table(funbgcex_dir: Path | None) -> FunbgcexTable:
    """Read the FunBGCeX analysis files of a sample; no directory or no file is an empty table, not a problem."""
    table = FunbgcexTable()
    if funbgcex_dir is None or not funbgcex_dir.is_dir():
        return table
    for path in funbgcex_analysis_files(funbgcex_dir):
        table.files.append(path.name)
        try:
            skipped = _read_funbgcex_file(path, table)
        except (OSError, ValueError, csv.Error) as exc:
            table.problems.append(
                EvidenceProblem(
                    f"FunBGCeX analysis file {path.name} could not be read ({error_text(exc)}); the per-protein "
                    "core classes and domain orders it holds are missing",
                    file=path.name,
                )
            )
            continue
        if skipped:
            table.problems.append(
                EvidenceProblem(
                    f"FunBGCeX analysis file {path.name}: {len(skipped)} row(s) were read and not kept ("
                    f"{'; '.join(skipped[:3])}{'; ...' if len(skipped) > 3 else ''}); their proteins carry no "
                    "FunBGCeX evidence",
                    file=path.name,
                )
            )
    return table


def _read_funbgcex_file(path: Path, table: FunbgcexTable) -> list[str]:
    """Append the rows of one analysis file to ``table``; the rows that cannot be kept are returned as sentences."""
    skipped: list[str] = []
    with open(path, encoding="utf-8", newline="") as handle:  # strict UTF-8: bytes that are not text are a problem
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("empty file (no header)")
        missing = [column for column in FUNBGCEX_ANALYSIS_COLUMNS if column not in reader.fieldnames]
        if missing:
            raise ValueError(f"not a FunBGCeX analysis file: the column(s) {', '.join(missing)} are missing")
        for row in reader:
            cut_at = next((column for column in FUNBGCEX_ANALYSIS_COLUMNS if row.get(column) is None), None)
            if cut_at is not None:
                skipped.append(f"line {reader.line_num} ends before its '{cut_at}' column")
                continue
            try:
                start, end = int(row["start"]) + 1, int(row["end"])  # the file writes a 0-based start
            except ValueError:
                skipped.append(f"line {reader.line_num} has a start or end that is not an integer")
                continue
            parsed = FunbgcexRow(
                locus_tag=row["locus_tag"].strip(),
                scaffold=row["scaffold"].strip(),
                start=start,
                end=end,
                labels=split_core_labels(row["core"]),
                domains=split_domain_order(row["domain_organization"]),
            )
            table.rows.append(parsed)
            table.by_locus.setdefault(parsed.locus_tag, []).append(parsed)
    return skipped


# ---------------------------------------------------------------------------------------------------------------
# antiSMASH JSON: active_site_finder and the nrps_pks region predictions
# ---------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class RegionPrediction:
    """One ``region_predictions`` entry of the antiSMASH JSON, as written (``CandidateClusterPrediction.to_json``).

    ``candidate_cluster`` is the JSON's ``sc_number``; ``ordering`` the genes in the order antiSMASH assumed;
    ``antismash_version`` the ``version`` of the JSON file the entry was read from (``None`` if it writes none).
    """

    candidate_cluster: int
    polymer: str
    docking_used: bool
    smiles: str
    ordering: tuple[str, ...]
    antismash_version: str | None


@dataclass
class AntismashJsonTable:
    """What the routing reads from the antiSMASH JSON files of a sample, in one pass over each file.

    ``checks`` is ``{domain_id: [antiSMASH's sentences]}`` of the ``active_site_finder`` module; ``predictions`` is
    ``{(record id, region number): [RegionPrediction]}`` of the ``nrps_pks`` module's ``region_predictions`` (the JSON keys
    them by the region number, and a region GenBank is named ``<record id>.region<NNN>.gbk``).
    """

    checks: dict[str, list[str]] = field(default_factory=dict)
    predictions: dict[tuple[str, int], list[RegionPrediction]] = field(default_factory=dict)
    files: list[str] = field(default_factory=list)
    problems: list[EvidenceProblem] = field(default_factory=list)


def _parse_region_predictions(record_id: Any, block: Any, version: str | None) -> dict[tuple[str, int], list[RegionPrediction]]:
    """The ``region_predictions`` of one record; raises ``ValueError`` for a layout other than antiSMASH 8's."""
    if not isinstance(block, dict):
        raise ValueError("unexpected region_predictions: not a mapping of region number to predictions")
    if not isinstance(record_id, str) or not record_id:
        raise ValueError("a record with region_predictions has no 'id'")
    found: dict[tuple[str, int], list[RegionPrediction]] = {}
    for key, entries in block.items():
        if not str(key).isdigit() or not isinstance(entries, list):
            raise ValueError(f"unexpected region_predictions entry {str(key)[:40]!r}")
        for entry in entries:
            if (
                not isinstance(entry, dict)
                or not isinstance(entry.get("smiles"), str)
                or not isinstance(entry.get("polymer"), str)
                or not isinstance(entry.get("sc_number"), int)
                or isinstance(entry.get("sc_number"), bool)
                or not isinstance(entry.get("docking_used"), bool)
                or not isinstance(entry.get("ordering") or [], list)
            ):
                raise ValueError(f"unexpected region_predictions entry in region {key}: {str(entry)[:80]!r}")
            found.setdefault((record_id, int(key)), []).append(
                RegionPrediction(
                    candidate_cluster=entry["sc_number"],
                    polymer=entry["polymer"],
                    docking_used=entry["docking_used"],
                    smiles=entry["smiles"],
                    ordering=tuple(str(gene) for gene in entry.get("ordering") or []),
                    antismash_version=version,
                )
            )
    return found


def read_antismash_json_table(antismash_dir: Path | None) -> AntismashJsonTable:
    """Read the ``active_site_finder`` pairings and the ``nrps_pks`` region predictions of the antiSMASH JSON files.

    No directory or no JSON is an empty table. A file that is there and does not have antiSMASH's layout is a problem
    (none of its evidence is used) and the other evidence stays.
    """
    table = AntismashJsonTable()
    if antismash_dir is None or not antismash_dir.is_dir():
        return table
    for path in antismash_json_files(antismash_dir):
        table.files.append(path.name)
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
            if not isinstance(data, dict) or not isinstance(data.get("records"), list):
                raise ValueError("not an antiSMASH result: no top-level 'records' list")
            version = data["version"] if isinstance(data.get("version"), str) and data["version"] else None
            found: dict[str, list[str]] = {}
            predictions: dict[tuple[str, int], list[RegionPrediction]] = {}
            for record in data["records"]:
                if not isinstance(record, dict):
                    raise ValueError("not an antiSMASH result: a record is not an object")
                modules = record.get("modules") or {}
                if not isinstance(modules, dict):
                    raise ValueError("not an antiSMASH result: a record's modules are not an object")
                module = modules.get(ACTIVE_SITE_FINDER_MODULE)
                for pairing in (module.get("pairings") if isinstance(module, dict) else None) or []:
                    if (
                        not isinstance(pairing, (list, tuple))
                        or len(pairing) != 2
                        or not isinstance(pairing[0], str)
                        or not isinstance(pairing[1], list)
                    ):
                        raise ValueError(f"unexpected active_site_finder pairing {str(pairing)[:80]!r}")
                    found[pairing[0]] = [str(line) for line in pairing[1]]
                nrps_pks = modules.get(NRPS_PKS_MODULE)
                block = nrps_pks.get("region_predictions") if isinstance(nrps_pks, dict) else None
                if block:
                    predictions.update(_parse_region_predictions(record.get("id"), block, version))
            table.checks.update(found)
            table.predictions.update(predictions)
        except (OSError, ValueError) as exc:
            table.problems.append(
                EvidenceProblem(
                    f"antiSMASH JSON {path.name} could not be read for its active-site checks and region predictions "
                    f"({error_text(exc)}); the integrity checks and the core structure (hint_smiles) it holds are missing",
                    file=path.name,
                )
            )
    return table


def integrity_flag(checks: list[CoreIntegrityCheck]) -> str:
    """FunSuite's reading of a core's active-site checks: only the ``PKS_*`` domains count (D16).

    ``failed`` when any sentence of theirs ends in ``: False`` (antiSMASH writes ``found active site cysteine: True,
    scaffold matched GSSS: True``); ``passed`` when there is a ``: True`` one and no ``False``; otherwise
    ``not_assessed`` (an NRPS, a protein antiSMASH checked nothing in, or only inconclusive checks).
    """
    outcomes: list[bool] = []
    for check in checks:
        if not (check.domain or "").startswith("PKS_"):
            continue
        for sentence in check.findings:
            for part in sentence.split(", "):
                match = _ACTIVE_SITE_OUTCOME.match(part.strip())
                if match:
                    outcomes.append(match.group("outcome") == "True")
    if not outcomes:
        return "not_assessed"
    return "passed" if all(outcomes) else "failed"


# ---------------------------------------------------------------------------------------------------------------
# The sources of a sample, and the harvest of one BGC
# ---------------------------------------------------------------------------------------------------------------


class RoutingEvidenceSources:
    """The directories of one sample's Step 1 files, with what is read from them kept for the whole sample.

    The region GenBank files, the FunBGCeX analysis table and the antiSMASH JSON (its ``active_site_finder`` pairings
    and ``nrps_pks`` region predictions) are each read once, when the first BGC that needs them asks (the antiSMASH
    JSON of a whole genome is large).
    ``antismash_dir`` and ``funbgcex_dir`` may be ``None`` or not exist: that evidence is then absent.
    """

    def __init__(self, antismash_dir: Path | str | None = None, funbgcex_dir: Path | str | None = None) -> None:
        self.antismash_dir = Path(antismash_dir).expanduser().resolve() if antismash_dir else None
        self.funbgcex_dir = Path(funbgcex_dir).expanduser().resolve() if funbgcex_dir else None
        self._regions: dict[Path, tuple[RegionEvidence | None, EvidenceProblem | None]] = {}
        self._funbgcex: FunbgcexTable | None = None
        self._antismash_json: AntismashJsonTable | None = None

    def region(self, path: Path) -> tuple[RegionEvidence | None, EvidenceProblem | None]:
        """The evidence of one region GenBank, or why it could not be read (cached per file)."""
        if path not in self._regions:
            try:
                self._regions[path] = (read_region_evidence(path), None)
            except (OSError, ValueError) as exc:
                self._regions[path] = (
                    None,
                    EvidenceProblem(
                        f"antiSMASH region GenBank {path.name} could not be read for the routing evidence "
                        f"({error_text(exc)}); the rule nominations, modules, domains and contig_edge it holds "
                        "are missing",
                        file=path.name,
                    ),
                )
        return self._regions[path]

    def funbgcex(self) -> FunbgcexTable:
        """The FunBGCeX analysis table of the sample (read on first use)."""
        if self._funbgcex is None:
            self._funbgcex = read_funbgcex_table(self.funbgcex_dir)
        return self._funbgcex

    def antismash_json(self) -> AntismashJsonTable:
        """The ``active_site_finder`` checks and the ``nrps_pks`` region predictions of the sample's antiSMASH JSON (read on first use)."""
        if self._antismash_json is None:
            self._antismash_json = read_antismash_json_table(self.antismash_dir)
        return self._antismash_json


@dataclass
class CoreHarvest:
    """The result of :func:`harvest_core_evidence` for one BGC.

    ``hints`` are the ``hint_smiles`` of the BGC's antiSMASH region (T229, :func:`region_hints`). ``problems`` concern
    this BGC alone (its region GenBank); ``shared`` are problems of a file the whole sample depends on (the FunBGCeX
    table, the antiSMASH JSON), which the caller lists once for the sample and copies to each BGC that used the file.
    """

    cores: list[CoreEvidence] = field(default_factory=list)
    hints: list[HintSmiles] = field(default_factory=list)
    problems: list[EvidenceProblem] = field(default_factory=list)
    shared: list[EvidenceProblem] = field(default_factory=list)


def routing_tool(evidence: ToolEvidence) -> str | None:
    """The canonical routing tool (:data:`TOOL_ANTISMASH`, :data:`TOOL_FUNBGCEX`, :data:`TOOL_FBGM`) of a ``ToolEvidence``."""
    folded = re.sub(r"[^a-z0-9]", "", evidence.tool_name.lower())
    if folded.startswith("antismash"):
        return TOOL_ANTISMASH
    if folded == "funbgcex":
        return TOOL_FUNBGCEX
    if folded == "fbgm":
        return TOOL_FBGM
    return None


def _same_scaffold(row_scaffold: str, scaffold: str) -> bool:
    """FunBGCeX writes the GenBank LOCUS name (``NC_007198``) where the consolidation has the record id (``NC_007198.1``)."""
    return standardize_scaffold_name(row_scaffold, {scaffold}) == scaffold


def _funbgcex_cluster_of(row: FunbgcexRow, clusters: list[ToolEvidence]) -> ToolEvidence | None:
    """The FunBGCeX cluster of the BGC that holds this protein: by its span or by the cluster's end locus tags.

    A core protein outside every cluster ``allBGCs.csv`` delimits for the BGC (FunBGCeX drops a cluster that is a
    single ``PPPS`` or ``RiPP PP`` gene, so its protein can sit in the antiSMASH region of a BGC without having been
    nominated there) is not a FunBGCeX nomination of this BGC.
    """
    for cluster in clusters:
        ends = cluster.metadata.get("all_genes") or []
        if (cluster.start <= row.start and row.end <= cluster.end) or row.locus_tag in ends:
            return cluster
    return None


def _add(nominations: dict[str, list[CoreSourceLabel]], locus_tag: str, label: CoreSourceLabel) -> None:
    labels = nominations.setdefault(locus_tag, [])
    if label not in labels:
        labels.append(label)


def region_hints(region_file: str, sources: RoutingEvidenceSources, harvest: CoreHarvest) -> list[HintSmiles]:
    """The ``hint_smiles`` of one antiSMASH region: its ``nrps_pks`` ``region_predictions`` (T229, decision D15).

    ``region_file`` is the region GenBank the BGC reads (``<record id>.region<NNN>.gbk``); the predictions of that record
    and region number are read from the antiSMASH JSON, one hint per candidate cluster antiSMASH predicted for it. A
    region the JSON has no prediction for, a missing JSON and a prediction antiSMASH left empty (``""``) give nothing:
    absent is not a problem. An unreadable JSON is one (listed in ``harvest.shared``, once). The wildcard atoms are
    counted on the structure PIKAChU parses (never by looking for ``*``, T113); a structure it cannot parse, or a
    missing PIKAChU (also a problem of the sample), leaves ``structure_completeness`` ``None``. Nothing here scores,
    classifies or sends the structure anywhere: ``withheld`` says so per consumer.
    """
    match = _REGION_FILE_NAME.match(region_file)
    if match is None:
        return []
    table = sources.antismash_json()
    for problem in table.problems:
        if problem not in harvest.shared:
            harvest.shared.append(problem)
    number = int(match.group("number"))
    hints: list[HintSmiles] = []
    for prediction in table.predictions.get((match.group("record"), number), []):
        if not prediction.smiles.strip():
            continue
        completeness = None
        try:
            completeness = assess_structure(prediction.smiles, toolkit=TOOLKIT_PIKACHU)
        except RuntimeError as exc:  # PIKAChU is not importable: the hint is kept, its completeness unknown
            problem = EvidenceProblem(
                f"the hint_smiles of {region_file} could not be checked for wildcard atoms ({error_text(exc)}); "
                "their structure_completeness is null"
            )
            if problem not in harvest.shared:
                harvest.shared.append(problem)
        hints.append(
            HintSmiles(
                smiles=prediction.smiles,
                polymer=prediction.polymer,
                region=f"region{number:03d}",
                candidate_cluster=prediction.candidate_cluster,
                ordering=list(prediction.ordering),
                docking_used=prediction.docking_used,
                structure_completeness=completeness,
                withheld=dict.fromkeys(HINT_WITHHELD_CONSUMERS, HINT_WITHHELD_REASON),
                method=upstream_method("antiSMASH", prediction.antismash_version or "unknown"),
            )
        )
    return hints


def harvest_core_evidence(bgc: ConsolidatedBGC, sources: RoutingEvidenceSources) -> CoreHarvest:
    """The routing evidence of every core protein of ``bgc``, read from the sample's Step 1 files (T227).

    A protein is a core when antiSMASH (a rule nominated it in the region GenBank), FunBGCeX (a class in ``core``,
    inside one of the BGC's FunBGCeX clusters) or f-BGM (a family in ``putative_core_enzyme``) names it. The
    antiSMASH region is the one :func:`antismash_region_lookup` chooses (the one RAIChU reads); a BGC with none has
    ``region_file`` and ``contig_edge`` ``None``. Nothing here changes a route or a record that exists.
    """
    harvest = CoreHarvest()
    evidence_by_tool: dict[str, list[ToolEvidence]] = {TOOL_ANTISMASH: [], TOOL_FUNBGCEX: [], TOOL_FBGM: []}
    for evidence in bgc.tool_predictions:
        tool = routing_tool(evidence)
        if tool is not None:
            evidence_by_tool[tool].append(evidence)

    # 1. The antiSMASH region of the BGC, chosen as RAIChU chooses it.
    region: RegionEvidence | None = None
    region_name: str | None = None
    region_path, why = antismash_region_lookup(bgc, sources.antismash_dir)
    if region_path is not None:
        region_name = region_path.name
        region, problem = sources.region(region_path)
        if problem is not None:
            harvest.problems.append(problem)
        antismash_ids = [e.original_id for e in evidence_by_tool[TOOL_ANTISMASH]]
        if region is not None and len(antismash_ids) > 1:
            harvest.problems.append(
                EvidenceProblem(
                    f"{bgc.consolidated_id} merges {len(antismash_ids)} antiSMASH regions ({', '.join(antismash_ids)}); "
                    f"only {region.name}, the one RAIChU reads, was read for the routing evidence",
                    file=region.name,
                )
            )
        harvest.hints = region_hints(region_path.name, sources, harvest)
    elif evidence_by_tool[TOOL_ANTISMASH] and sources.antismash_dir is not None and sources.antismash_dir.is_dir():
        # The BGC's own evidence says antiSMASH ran for it, and its directory has no region file for it.
        harvest.problems.append(EvidenceProblem(f"no antiSMASH region file was found for {bgc.consolidated_id}: {why}"))

    # 2. Who nominated which protein (the union of the three routing tools).
    nominations: dict[str, list[CoreSourceLabel]] = {}
    if region is not None:
        for cds in region.cds.values():
            for rule in cds.rules:
                _add(nominations, cds.locus_tag, CoreSourceLabel(tool=TOOL_ANTISMASH, label=rule, original_id=region.region_id))

    funbgcex_clusters = evidence_by_tool[TOOL_FUNBGCEX]
    table: FunbgcexTable | None = None
    if sources.funbgcex_dir is not None and (funbgcex_clusters or nominations):
        table = sources.funbgcex()
        harvest.shared.extend(table.problems)
        for row in table.rows:
            if not row.labels or not _same_scaffold(row.scaffold, bgc.scaffold):
                continue
            cluster = _funbgcex_cluster_of(row, funbgcex_clusters)
            if cluster is None:
                continue
            for label in row.labels:
                _add(nominations, row.locus_tag, CoreSourceLabel(tool=TOOL_FUNBGCEX, label=label, original_id=cluster.original_id))

    for evidence in evidence_by_tool[TOOL_FBGM]:
        mapping = evidence.metadata.get("putative_core_enzyme")
        if not isinstance(mapping, dict):
            continue
        for locus_tag, labels in mapping.items():
            for label in labels if isinstance(labels, list) else [labels]:
                text = str(label).strip()
                if text and text.lower() != "other":  # f-BGM's `Other` says no core enzyme classifier passed
                    _add(nominations, str(locus_tag), CoreSourceLabel(tool=TOOL_FBGM, label=text, original_id=evidence.original_id))

    # 3. One CoreEvidence per nominated protein.
    genes = {gene.locus_tag: gene for gene in bgc.genes}
    for locus_tag, labels in nominations.items():
        row = None
        if table is not None:
            row = next((r for r in table.by_locus.get(locus_tag, []) if _same_scaffold(r.scaffold, bgc.scaffold)), None)
        harvest.cores.append(_build_core(locus_tag, labels, genes.get(locus_tag), region, region_name, row, sources, harvest))
    harvest.cores.sort(key=lambda core: (core.start == 0, core.start, core.end, core.locus_tag))
    return harvest


def _release_domain(architecture: list[CoreDomain]) -> str | None:
    """The last release domain of the protein as antiSMASH names it, else as FunBGCeX's order does (TE, R, R/DKC, CT)."""
    for source in (TOOL_ANTISMASH, TOOL_FUNBGCEX):
        found = [d.name for d in architecture if d.source == source and d.name in RELEASE_DOMAINS[source]]
        if found:
            return found[-1]
    return None


def _build_core(
    locus_tag: str,
    labels: list[CoreSourceLabel],
    gene: Any,
    region: RegionEvidence | None,
    region_name: str | None,
    row: FunbgcexRow | None,
    sources: RoutingEvidenceSources,
    harvest: CoreHarvest,
) -> CoreEvidence:
    cds = region.cds.get(locus_tag) if region is not None else None
    if gene is not None:
        start, end, strand = gene.start, gene.end, (gene.strand if gene.strand in (1, -1) else STRAND_NOT_RECORDED)
    elif cds is not None:
        start, end, strand = cds.start, cds.end, cds.strand
    elif row is not None:
        start, end, strand = row.start, row.end, STRAND_NOT_RECORDED  # the analysis file records no strand
    else:
        start, end, strand = 0, 0, STRAND_NOT_RECORDED

    # The architecture, in the order the protein reads: antiSMASH's domains (strand-aware), then FunBGCeX's order.
    region_domains = (
        collinear_order(
            [d for d in region.domains.values() if d.locus_tag == locus_tag],
            locus=lambda d: d.locus_tag,
            start=lambda d: d.start,
            strand=lambda d: d.strand,
        )
        if region is not None
        else []
    )
    architecture = [
        CoreDomain(
            source=TOOL_ANTISMASH, name=d.name, start=d.start, end=d.end, strand=d.strand, subtype=d.subtype, domain_id=d.domain_id
        )
        for d in region_domains
    ]
    funbgcex_order = row.domains if row is not None else ()
    architecture.extend(CoreDomain(source=TOOL_FUNBGCEX, name=token) for token in funbgcex_order)

    # The A-T modules of the protein by the two sources.
    modules: list[CoreModule] = []
    at_modules = 0
    if region is not None:
        for module in region.modules:
            if module_owner(module, region) != locus_tag:
                continue
            names = module_domain_names(module, region)
            at_modules += is_antismash_at_module(module, names)
            modules.append(
                CoreModule(
                    type=module.type,
                    complete=module.complete,
                    starter=module.starter,
                    final=module.final,
                    iterative=module.iterative,
                    domains=names,
                    locus_tags=list(module.locus_tags),
                    start=module.start,
                    end=module.end,
                    strand=module.strand,
                )
            )
    antismash_count = at_modules if cds is not None else None  # None: antiSMASH never saw this protein
    funbgcex_count = count_adjacent_at(funbgcex_order) if funbgcex_order else None
    counts = CoreModuleCounts(
        antismash=antismash_count,
        funbgcex=funbgcex_count,
        agree=None if antismash_count is None or funbgcex_count is None else antismash_count == funbgcex_count,
    )

    ks_subtypes = list(dict.fromkeys(d.subtype for d in region_domains if d.name == "PKS_KS" and d.subtype))
    names = [d.name for d in architecture]

    checks: list[CoreIntegrityCheck] = []
    if region_domains:
        table = sources.antismash_json()
        for problem in table.problems:
            if problem not in harvest.shared:
                harvest.shared.append(problem)
        checks = [
            CoreIntegrityCheck(domain_id=d.domain_id, domain=d.name, findings=list(table.checks[d.domain_id]))
            for d in region_domains
            if d.domain_id in table.checks
        ]

    return CoreEvidence(
        locus_tag=locus_tag,
        start=start,
        end=end,
        strand=strand,
        source_labels=labels,
        domain_architecture=architecture,
        modules=modules,
        module_counts=counts,
        ks_subtype=", ".join(ks_subtypes) if ks_subtypes else None,
        has_sat=("SAT" in names) if architecture else None,
        has_pt=("PT" in names) if architecture else None,
        release_domain=_release_domain(architecture),
        integrity=CoreIntegrity(flag=integrity_flag(checks), checks=checks),
        contig_edge=region.contig_edge if region is not None else None,
        region_file=region_name,
        method=CORE_EVIDENCE_METHOD,
    )
