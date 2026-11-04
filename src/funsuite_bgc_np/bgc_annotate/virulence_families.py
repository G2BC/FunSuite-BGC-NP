"""BGC Annotate (Step 2): the ``virulence_families`` annotator (T680, board decision 79; spec ``docs/bgc_annotate.md`` §32.7).

It runs no tool, searches no protein and downloads nothing. It reads the rows other annotators wrote in the same step run (the ``domain`` rows of
``interproscan_ingest``, the ``peptidase_family`` rows of ``merops``, the ``cazy_family`` rows of ``dbcan``: ``Annotator.reads_rows``) against the
curated families of ``resources/virulence/virulence_families.yaml`` and writes one ``virulence_family`` row for each family a protein carries. The
table, the matching and the level rule are :mod:`~funsuite_bgc_np.bgc_annotate.virulence_family_table` (pure, so reconciliation and the web read them
without importing an annotator).

**What a row says.** The protein carries a domain or belongs to a peptidase family that the curated table lists as effector-specific, virulence-associated
or context-only, with the host track it belongs to and the references for the association; it does not say the protein is an effector or a virulence
factor, and it sets no role, class, EC or level (``virulence_family`` is in ``never_informs_level``, decision 79 D1). The row's ``qualifiers`` name the
source rows' evidence ids (``source_evidence_ids``), so the chain from the InterProScan or MEROPS row to the family row is explicit.

**The host context (T677 D2).** An entry of the plant track is evaluated only under ``host_context`` ``plant`` or ``both``, an entry of the animal track
only under ``animal`` or ``both``, an entry of the ``both`` track always. A track not evaluated is a tool run of the annotator recorded ``not_requested``
with the reason of :func:`~funsuite_bgc_np.host_context.host_gate_reason` (under the default ``unknown``: "host context undeclared"), and the host
context is in the cache key.

**The secretion class** is a reconciliation output (T481) that no annotator can read: each row's ``level_hint`` is the level without it and the row
carries ``level_if_classically_secreted`` as data for P19 (T686). The annotator never invents a secretion call.

**The sources.** ``interproscan_ingest`` is required (a run that lacks its rows fails here with the reason, not silently with no row); ``merops`` and
``dbcan`` are read when they ran in the same step run, and a table part whose source did not run is a tool run recorded ``not_requested``, never "no
hit". The cache key holds the table's sha256, the host context, the rule and a digest of the source rows the entries match, so a new InterProScan or
MEROPS run, a new table or another host context makes the rows again (a lookup: a few milliseconds).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from .. import __version__ as FUNSUITE_VERSION
from ..consolidation.models import AnnotationDatabase
from ..host_context import host_context_of
from ..defaults import TOOL_DEFAULTS
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    ProteinInput,
    RowsBySubject,
    ToolRunDescription,
    register_annotator,
)
from .gpi_proxy import load_calibration
from .virulence_family_table import (
    ANNOTATOR,
    DB_NAME,
    LEVEL_RULE,
    RULE_VERSION,
    SECRETION_NOT_READ_NOTE,
    SOURCES,
    TOOL,
    Family,
    FamilyTable,
    FamilyIndex,
    GpiContext,
    facts_sha256,
    family_row,
    hit_facts,
    load_table,
    merops_floor,
    protein_hits,
    track_gate_reason,
)

#: The run the annotator's main source, interproscan_ingest, makes (``Annotator.provides_run``): naming it makes every path refuse a list without the maker.
INTERPROSCAN_RUN = "interproscan"
#: The source the annotator cannot do without: the domain rows of the InterProScan run (the entries of the table are mostly Pfam domains).
REQUIRED_SOURCE = SOURCES["domain"]


class SourceRowsMissing(RuntimeError):
    """The rows the annotator reads were not made in this step run."""


def _gpi_context() -> GpiContext:
    """The GPI proxy's calibration and PPV floor, as reconciliation reads them for the secretion class (T681 item 4): the package's calibration record
    (``None``: never measured) and ``TOOL_DEFAULTS["bgc_annotate"]["gpi_proxy_min_ppv"]``."""
    return GpiContext(load_calibration(), float(TOOL_DEFAULTS["bgc_annotate"]["gpi_proxy_min_ppv"]))


def _evaluated(table: FamilyTable, host_context: str, rows: Mapping[str, Any]) -> list[Family]:
    """The entries read in this run: those of a track the host context allows whose source annotator finished in the same step run."""
    return [family for family in table.families if track_gate_reason(family.track, host_context) is None and family.annotator in rows]


def _not_evaluated(table: FamilyTable, host_context: str, rows: Mapping[str, Any]) -> dict[str, str]:
    """The parts of the table this run did not read, by the name of their tool run, with the reason: the host tracks the host context does not
    allow, and the source annotators that did not finish in this step run."""
    parts: dict[str, str] = {}
    for track in table.tracks():
        reason = track_gate_reason(track, host_context)
        if reason is not None:
            parts[f"{TOOL} ({track} track)"] = reason
    for family in table.families:
        if family.annotator not in rows:
            parts.setdefault(
                f"{TOOL} ({family.source} rows)",
                f"{family.annotator} did not finish in this BGC Annotate run, so its {family.source} rows were not read",
            )
    return parts


@register_annotator
class VirulenceFamilies(Annotator):
    """``virulence_families`` (T680, spec §32.7): the curated effector- and virulence-associated families a protein carries, from the rows of
    ``interproscan_ingest``, ``merops`` and ``dbcan`` of the same step run."""

    name = ANNOTATOR
    tool = TOOL
    required_tools = ()  # no tool, no download: the curated table is package data
    reads_runs = (INTERPROSCAN_RUN,)  # its domain rows come from interproscan_ingest: a list without it is refused (resolve_annotators, the Snakemake parse)
    reads_rows = tuple(SOURCES.values())
    chunk_size = 1_000_000  # a lookup: every protein in one chunk
    cpus_per_chunk = 1

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        host = host_context_of(context.options)
        table = load_table()
        if REQUIRED_SOURCE not in context.rows:
            raise SourceRowsMissing(
                f"{ANNOTATOR} reads the domain rows of {REQUIRED_SOURCE}, which did not finish in this BGC Annotate run: list {REQUIRED_SOURCE} too "
                "(or see its own failure); a family is never reported absent for a source that did not run"
            )
        index = FamilyIndex.of(_evaluated(table, host, context.rows))
        gpi = _gpi_context()
        facts: dict[str, Any] = {}
        for key in context.proteins:
            found = [hit_facts(hit, key) for hit in protein_hits(index, context.rows, key, gpi)]
            if found:
                facts[key] = found
        database = AnnotationDatabase(name=DB_NAME, version=table.version, sha256=table.sha256, version_source="pinned")
        not_read = _not_evaluated(table, host, context.rows)
        context.log(
            f"{ANNOTATOR}: table {table.version} ({len(table.families)} entries, {table.curation_status}); host context {host}; "
            f"{len(facts)} of {len(context.proteins)} protein(s) carry a listed family"
            + (f"; not read: {', '.join(sorted(not_read))}" if not_read else "")
        )
        return AnnotatorDescription(
            tool_version=FUNSUITE_VERSION,
            version_source="live",
            databases=(database,),
            parameters={
                "table_version": table.version,
                "table_sha256": table.sha256,
                "rule_version": RULE_VERSION,
                "host_context": host,
                "merops_min_unit_coverage": merops_floor(),
                # T681: the proxy's calibration decides whether the gpi_proxy entry is written (the gate of the secretion class), so a new measurement makes the rows again
                "gpi_proxy": {"calibration_sha256": gpi.calibration.sha256 if gpi.calibration is not None else None, "minimum_ppv": gpi.min_ppv},
                "sources_read": {annotator: annotator in context.rows for annotator in table.sources()},
                "source_rows_sha256": facts_sha256(facts),
                "funsuite_version": FUNSUITE_VERSION,
            },
            tool_runs=(
                ToolRunDescription(tool=TOOL, tool_version=FUNSUITE_VERSION, version_source="live", databases=(database,)),
                *(ToolRunDescription(tool=name, not_run_reason=reason) for name, reason in sorted(not_read.items())),
            ),
        )

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        host = host_context_of(context.options)
        table = load_table()
        index = FamilyIndex.of(_evaluated(table, host, context.rows))
        gpi = _gpi_context()
        return {
            protein.seq_key: [
                family_row(hit, protein.seq_key, tool_version=FUNSUITE_VERSION, db_version=table.version, host_context=host)
                for hit in protein_hits(index, context.rows, protein.seq_key, gpi)
            ]
            for protein in proteins
        }

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        host = host_context_of(context.options)
        table = load_table()
        not_read = _not_evaluated(table, host, context.rows)
        by_family: dict[str, int] = {}
        by_class: dict[str, int] = {}
        by_level: dict[str, int] = {}
        proteins = genes = 0
        for key, found in rows.items():
            if not found:
                continue
            proteins += 1
            genes += len(context.proteins[key].locus_tags) if key in context.proteins else 1
            for row in found:
                by_family[row["feature_id"]] = by_family.get(row["feature_id"], 0) + 1
                by_class[row["qualifiers"]["family_class"]] = by_class.get(row["qualifiers"]["family_class"], 0) + 1
                by_level[row["level_hint"]] = by_level.get(row["level_hint"], 0) + 1
        summary: dict[str, Any] = {
            "table": {"version": table.version, "sha256": table.sha256, "entries": len(table.families), "curation_status": table.curation_status},
            "host_context": host,
            "tracks": {track: track_gate_reason(track, host) or "evaluated" for track in table.tracks()},
            "sources": {
                annotator: {"read": annotator in context.rows, "feature_type": next(f.source for f in table.families if f.annotator == annotator)}
                for annotator in table.sources()
            },
            "not_read": not_read,
            "rows": sum(by_family.values()),
            "proteins_with_family": proteins,
            "genes_with_family": genes,
            "families": dict(sorted(by_family.items())),
            "by_class": dict(sorted(by_class.items())),
            "by_level_hint": dict(sorted(by_level.items())),
            "level_rule": LEVEL_RULE,
            "rule_version": RULE_VERSION,
            "secretion": SECRETION_NOT_READ_NOTE,
        }
        return replace(description, summary=summary)
