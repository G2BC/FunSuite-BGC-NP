"""BGC Annotate (Step 2): transporter classes from TCDB with DIAMOND (T274; spec ``docs/bgc_annotate.md`` §3, §4.1, §5,
§7, §8, §9 and §21, "The TCDB annotator").

The annotator ``tcdb`` searches every protein of the consolidated BGCs (spec §1; decision 41: the BGC proteins of every
BGC Mining tool) against the TCDB proteins ``funsuite setup --tools tcdb`` installs (:mod:`funsuite_bgc_np.tcdb_db`: every
protein of TCDB with its TC number, each family's name, each system's substrates and the names of the classes and
subclasses, as TCDB served them on the pinned date) with the card's ``diamond blastp --more-sensitive --evalue 1e-5
--max-target-seqs 10 --max-hsps 1`` (``TOOL_DEFAULTS["tcdb"]``), the DIAMOND of ``funsuite-mibig-blast``.

A protein's **best hit** (highest bit score, then lowest E-value, then TCDB id) transfers what its identity and coverages
allow, each level with its own thresholds (``TOOL_DEFAULTS["bgc_annotate"]``, the annotation pack's card A06): the TC **family**
(``2.A.1``) at identity >= 0.20 with query coverage >= 0.40 and target coverage >= 0.40 (the three floors calibrated by T538 on held-out
fungal proteins, ``resources/tcdb/floor_calibration.json``; T485 added the subject-coverage floor, so a hit to a piece of a long TCDB
entry is no family), or, at an identity of at least 0.35, whatever its coverages (T539, the user's decision of 2026-10-29: the identity
waiver of the coverage floors, ``resources/tcdb/transport_call_calibration.json``; a row that rests on it says ``family_floors_waived``),
the **subfamily** (``2.A.1.2``)
at identity >= 0.40 with query and target coverage >= 0.70 (two ``transporter_tc`` rows, level hint ``E3``: spec §5 makes
a TCDB family or subfamily E3 without a verified site), and the system's **substrates** (one ``transporter_substrate``
row per ChEBI id TCDB gives the system, level hint ``E4``: TCDB's substrates rarely name a fungal metabolite) at identity
>= 0.60 with both coverages >= 0.80. A protein whose best hit misses the family thresholds gets no row. Every value is
DIAMOND's or TCDB's (``upstream:diamond@<version>``, evidence class ``sequence_similarity``); the class, subclass and family
names come from TCDB's own tables, never typed here. The chunks run through the runner's per-key cache (500 proteins a
chunk, each with every CPU); DIAMOND's own table is kept in ``raw/tcdb/<chunk>/``. Benchmark mode (spec §5 rule 5, T282
drives it) searches the copy without the gold set's leakage proteins and their neighbours.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from .. import tcdb_db as tdb
from ..annotation_contract import vocabulary
from ..consolidation.models import AnnotationDatabase, upstream_method
from ..defaults import TOOL_DEFAULTS
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    ProteinInput,
    RowsBySubject,
    register_annotator,
)

#: The annotator's id (spec §8) and the tool it runs.
ANNOTATOR = "tcdb"
TOOL = "DIAMOND"
TRANSPORTER_TC = "transporter_tc"
TRANSPORTER_SUBSTRATE = "transporter_substrate"
#: The version of the row rules below: in the cache key, so a change annotates every protein again. "2" (T485): a TC family
#: needs the target (subject) coverage floor ``tcdb_family_min_t_coverage`` as well. "3" (T539): a best hit at an identity of at least
#: ``tcdb_family_coverage_waiver_min_identity`` gets its TC family whatever its coverages, and the rows say so (``family_floors_waived``).
ROWS_VERSION = "3"
#: Spec §5: a TCDB family or subfamily without a verified catalytic site is E3; a transferred substrate is weak evidence.
TC_LEVEL_HINT = "E3"
SUBSTRATE_LEVEL_HINT = "E4"
BEST_HIT_RULE = "the target with the highest bit score, then the lowest E-value, then the lowest TCDB id (<TC number>|<accession>)"
#: The metadata of a target a row's ``second_best`` repeats.
_TARGET_KEYS: tuple[str, ...] = ("ref_id", "accession", "tc_id", "tc_family", "tc_subfamily", "name", "organism")


def _evidence_class(feature_type: str) -> str:
    return next(e.evidence_class for e in vocabulary().feature_types[feature_type].emitters if e.annotator == ANNOTATOR)


def options() -> dict[str, Any]:
    """The options of every search (``TOOL_DEFAULTS["tcdb"]``, a constant of the code), a copy."""
    return dict(TOOL_DEFAULTS["tcdb"])


def thresholds() -> dict[str, float | None]:
    """The identity and coverages each TC level needs (``TOOL_DEFAULTS["bgc_annotate"]``: the family's three floors calibrated by T538
    and the identity at which T539 waives its two coverage floors (``None``: no waiver), the subfamily's and the substrates' the annotation
    pack's)."""
    section = TOOL_DEFAULTS["bgc_annotate"]
    waiver = section["tcdb_family_coverage_waiver_min_identity"] if section["tcdb_family_coverage_waiver"] else None
    return {
        "family_min_identity": float(section["tcdb_family_min_identity"]),
        "family_min_q_coverage": float(section["tcdb_family_min_q_coverage"]),
        "family_min_t_coverage": float(section["tcdb_family_min_t_coverage"]),
        "family_coverage_waiver_min_identity": None if waiver is None else float(waiver),
        "subfamily_min_identity": float(section["tcdb_subfamily_min_identity"]),
        "subfamily_min_coverage": float(section["tcdb_subfamily_min_coverage"]),
        "substrate_min_identity": float(section["tcdb_substrate_min_identity"]),
        "substrate_min_coverage": float(section["tcdb_substrate_min_coverage"]),
    }


def level_rules(limits: Mapping[str, float | None]) -> dict[str, str]:
    waiver = limits.get("family_coverage_waiver_min_identity")
    return {
        "family": (
            f"E3: the TC family of DIAMOND's best hit at identity >= {limits['family_min_identity']:g}, query coverage >= "
            f"{limits['family_min_q_coverage']:g} and target coverage >= {limits['family_min_t_coverage']:g}"
            + ("" if waiver is None else f", or at identity >= {waiver:g} whatever its coverages (T539)")
            + " (spec §5: a TCDB family without a verified site)"
        ),
        "subfamily": (
            f"E3: the TC subfamily of DIAMOND's best hit at identity >= {limits['subfamily_min_identity']:g} and query and "
            f"target coverage >= {limits['subfamily_min_coverage']:g} (spec §5: E2 only with a verified site, reconciliation's)"
        ),
        "substrate": (
            f"E4: a substrate TCDB gives the best hit's system, at identity >= {limits['substrate_min_identity']:g} and query "
            f"and target coverage >= {limits['substrate_min_coverage']:g} (TCDB's substrates rarely name a fungal metabolite)"
        ),
    }


def family_floors_waived(identity: float, q_coverage: float, t_coverage: float, limits: Mapping[str, float | None]) -> bool:
    """Whether a hit gets its TC family only because the identity waiver (T539) lifts its coverage floors: its coverages are under
    them and its identity reaches the family's own floor and the waiver's."""
    waiver = limits.get("family_coverage_waiver_min_identity")
    return (
        waiver is not None
        and identity >= limits["family_min_identity"]  # type: ignore[operator]
        and identity >= waiver
        and (q_coverage < limits["family_min_q_coverage"] or t_coverage < limits["family_min_t_coverage"])  # type: ignore[operator]
    )


def levels_reached(identity: float, q_coverage: float, t_coverage: float, limits: Mapping[str, float | None]) -> list[str]:
    """The TC levels a hit transfers: ``family``, ``subfamily``, ``substrate``, each with its own thresholds (a level
    needs the ones before it). The family needs the identity floor and both coverage floors, or, at an identity of at least the
    waiver's (T539), the identity floor alone."""
    reached: list[str] = []
    if (
        identity >= limits["family_min_identity"]  # type: ignore[operator]
        and q_coverage >= limits["family_min_q_coverage"]  # type: ignore[operator]
        and t_coverage >= limits["family_min_t_coverage"]  # type: ignore[operator]
    ) or family_floors_waived(identity, q_coverage, t_coverage, limits):
        reached.append("family")
        if identity >= limits["subfamily_min_identity"] and min(q_coverage, t_coverage) >= limits["subfamily_min_coverage"]:  # type: ignore[operator]
            reached.append("subfamily")
            if identity >= limits["substrate_min_identity"] and min(q_coverage, t_coverage) >= limits["substrate_min_coverage"]:  # type: ignore[operator]
                reached.append("substrate")
    return reached


def _ordered(hits: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return sorted(hits, key=lambda h: (-float(h["bitscore"]), float(h["evalue"]), str(h["sseqid"])))


def _target(hit: Mapping[str, Any], meta: Mapping[str, Any]) -> dict[str, Any]:
    return {
        **{key: meta.get(key) for key in _TARGET_KEYS},
        "bitscore": float(hit["bitscore"]),
        "evalue": float(hit["evalue"]),
        "identity": round(float(hit["pident"]) / 100.0, 6),
        "q_coverage": round(float(hit["qcovhsp"]) / 100.0, 6),
        "t_coverage": round(float(hit["scovhsp"]) / 100.0, 6),
    }


def protein_rows(
    hits: Sequence[Mapping[str, Any]],
    references: Mapping[str, Mapping[str, Any]],
    version: str,
    snapshot: str,
    limits: Mapping[str, float | None] | None = None,
) -> list[dict[str, Any]]:
    """The rows of one protein from its DIAMOND hits (``[]`` without a hit, or when the best hit misses the family
    thresholds): the TC family, the subfamily and the substrates its best hit (:data:`BEST_HIT_RULE`) reaches
    (:func:`levels_reached`). A target with no metadata is a ``ValueError`` (the database and its metadata are one
    build)."""
    if not hits:
        return []
    limits = dict(limits or thresholds())
    ordered = _ordered(hits)
    metas = []
    for hit in ordered:
        meta = references.get(str(hit["sseqid"]))
        if meta is None:
            raise ValueError(f"DIAMOND named the subject {hit['sseqid']!r}, which is not a TCDB protein of the installed database")
        metas.append(meta)
    best, meta = ordered[0], metas[0]
    identity = round(float(best["pident"]) / 100.0, 6)
    q_coverage = round(float(best["qcovhsp"]) / 100.0, 6)
    t_coverage = round(float(best["scovhsp"]) / 100.0, 6)
    reached = levels_reached(identity, q_coverage, t_coverage, limits)
    if not reached:
        return []
    second = _target(ordered[1], metas[1]) if len(ordered) > 1 else None
    if second is not None:
        second["same_family"] = metas[1].get("tc_family") == meta.get("tc_family")
        second["same_subfamily"] = metas[1].get("tc_subfamily") == meta.get("tc_subfamily")
    families = sorted({str(m.get("tc_family")) for m in metas})
    rules = level_rules(limits)
    shared = {
        "database": tdb.DB_NAME,
        "snapshot_date": snapshot,
        # the best hit's metadata (its TC system is `tc_id`); the substrates TCDB gives that system are named apart, so a
        # family row never reads as a substrate transfer (that is the substrate rows', at their own thresholds)
        **{key: meta.get(key) for key in tdb.METADATA_KEYS if key != "substrates"},
        "hit_system_substrates": list(meta.get("substrates") or ()),
        "tc_number_rule": tdb.TC_NUMBER_RULE,
        "levels_reached": reached,
        # T539: true when the family is transferred only because the identity waiver lifted the coverage floors the hit is under
        "family_floors_waived": family_floors_waived(identity, q_coverage, t_coverage, limits),
        "thresholds": limits,
        "rank": 1,
        "best_hit_rule": BEST_HIT_RULE,
        "s_start": int(best["sstart"]),
        "s_end": int(best["send"]),
        "q_length": int(best["qlen"]),
        "s_length": int(best["slen"]),
        "alignment_length": int(best["length"]),
        "targets": len(ordered),
        "families_hit": families,
        "other_family_hit": len(families) > 1,
        "second_best": second,
    }
    common = {
        "tool": TOOL,
        "tool_version": version,
        "method": upstream_method("diamond", version),
        "db_name": tdb.DB_NAME,
        "db_version": snapshot,
        "q_start": int(best["qstart"]),
        "q_end": int(best["qend"]),
        "score": float(best["bitscore"]),
        "score_kind": "bitscore",
        "evalue": float(best["evalue"]),
        "identity": identity,
        "q_coverage": q_coverage,
        "t_coverage": t_coverage,
    }
    family_name = meta.get("tc_family_name")
    rows = [
        {
            **common,
            "feature_type": TRANSPORTER_TC,
            "feature_id": str(meta["tc_family"]),
            "feature_label": f"{meta['tc_family']} {family_name}" if family_name else str(meta["tc_family"]),
            "evidence_class": _evidence_class(TRANSPORTER_TC),
            "level_hint": TC_LEVEL_HINT,
            "qualifiers": {**shared, "tc_level": "family", "level_rule": rules["family"]},
        }
    ]
    if "subfamily" in reached:
        rows.append(
            {
                **common,
                "feature_type": TRANSPORTER_TC,
                "feature_id": str(meta["tc_subfamily"]),
                # TCDB's tables name no subfamily: the label says which family it belongs to, nothing more
                "feature_label": f"{meta['tc_subfamily']}, a subfamily of {meta['tc_family']}" + (f" {family_name}" if family_name else ""),
                "evidence_class": _evidence_class(TRANSPORTER_TC),
                "level_hint": TC_LEVEL_HINT,
                "qualifiers": {**shared, "tc_level": "subfamily", "level_rule": rules["subfamily"]},
            }
        )
    if "substrate" in reached:
        for substrate in meta.get("substrates") or ():
            rows.append(
                {
                    **common,
                    "feature_type": TRANSPORTER_SUBSTRATE,
                    "feature_id": str(substrate["chebi_id"]),
                    "feature_label": str(substrate["name"]),
                    "evidence_class": _evidence_class(TRANSPORTER_SUBSTRATE),
                    "level_hint": SUBSTRATE_LEVEL_HINT,
                    "qualifiers": {**shared, "tc_level": "substrate", "transferred_from": meta.get("tc_id"), "level_rule": rules["substrate"]},
                }
            )
    return rows


def search_rows(
    search: tdb.TcdbSearch,
    proteins: Sequence[tuple[str, str]],
    workdir: Path,
    threads: int,
    limit: Any,
    version: str,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[Mapping[str, Any]]], list[str]]:
    """Search ``proteins`` (``(query id, sequence)``) and build their rows: ``(rows by query, hits by query, command)``.
    The query FASTA is written outside ``workdir``, which keeps only DIAMOND's table."""
    with tempfile.TemporaryDirectory() as tmp:
        query = Path(tmp) / "query.faa"
        query.write_text("".join(f">{name}\n{sequence}\n" for name, sequence in proteins), encoding="utf-8")
        hits, command = search.search(query, workdir, threads, limit)
    wanted = {name for name, _ in proteins}
    by_query: dict[str, list[Mapping[str, Any]]] = {}
    for hit in hits:
        name = str(hit["qseqid"])
        if name not in wanted:
            raise ValueError(f"DIAMOND named the query {name!r}, which this search did not ask about")
        by_query.setdefault(name, []).append(hit)
    references = search.references({str(hit["sseqid"]) for hit in hits})
    snapshot = search.database().snapshot
    limits = thresholds()
    rows: dict[str, list[dict[str, Any]]] = {}
    for name in sorted(by_query):
        found = protein_rows(by_query[name], references, version, snapshot, limits)
        if found:
            rows[name] = found
    return rows, by_query, command


def database_record(database: tdb.InstalledTcdb) -> AnnotationDatabase:
    """The database a run records (spec §3.4): TCDB (``TCDB_benchmark`` in benchmark mode), the date of its pinned
    snapshot (TCDB has no release: ``pinned``) and the sha256 of the pinned FASTA."""
    name = f"{tdb.DB_NAME}{tdb.BENCHMARK_SUFFIX}" if database.benchmark else tdb.DB_NAME
    return AnnotationDatabase(name=name, version=database.snapshot, sha256=database.fasta_pin_sha256, version_source="pinned")


@register_annotator
class Tcdb(Annotator):
    """``tcdb`` (T274, spec §8 and §21): DIAMOND against the TCDB proteins."""

    name = ANNOTATOR
    tool = TOOL
    required_tools = (tdb.TOOL,)  # DIAMOND (funsuite-mibig-blast) and the database of funsuite setup --tools tcdb
    chunk_size = 500
    cpus_per_chunk = None
    #: The search (a test replaces it) and whether it reads the benchmark copy (benchmark mode, spec §5 rule 5; T282
    #: drives it, the step itself never sets it).
    search_class = tdb.TcdbSearch
    benchmark = False

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._search: tdb.TcdbSearch | None = None
        self._version = ""
        self._seconds = 0.0
        self._searched = 0
        self._hits = 0
        self._with_hits = 0
        self._below = 0

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        search = self.search_class(benchmark=self.benchmark)
        version = search.version(context.limit)
        database = search.database()
        with self._lock:
            self._search, self._version = search, version
            self._seconds, self._searched, self._hits, self._with_hits, self._below = 0.0, 0, 0, 0, 0
        context.log(
            f"{ANNOTATOR}: DIAMOND {version} against TCDB as of {database.snapshot} ({database.entries} proteins)"
            + (" [benchmark copy]" if self.benchmark else "")
        )
        return AnnotatorDescription(
            tool_version=version,
            version_source="live",
            databases=(database_record(database),),
            parameters={
                "diamond_options": list(tdb.search_options()),
                "snapshot_date": database.snapshot,
                "pins": [pin.record() for pin in tdb.PINNED_FILES],
                "fasta_sha256": database.fasta_sha256,
                "refs_sha256": database.refs_sha256,
                "entries": database.entries,
                "benchmark": self.benchmark,
                "builder_version": search.manifest.get("builder_version"),
                "thresholds": thresholds(),
                "rows_version": ROWS_VERSION,
            },
            command=tuple(tdb.display_command(context.cpus, self.benchmark)),
        )

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            search, version = self._search, self._version
        assert search is not None, "annotate() before describe()"
        if not proteins:
            return {}
        started = time.monotonic()
        rows, by_query, _command = search_rows(search, [(p.seq_key, p.translation) for p in proteins], workdir, context.cpus, context.limit, version)
        with self._lock:
            self._seconds += time.monotonic() - started
            self._searched += len(proteins)
            self._hits += sum(len(hits) for hits in by_query.values())
            self._with_hits += len(by_query)
            self._below += sum(1 for key in by_query if key not in rows)
        return {protein.seq_key: rows.get(protein.seq_key, []) for protein in proteins}

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        with self._lock:
            seconds, searched, hits, with_hits, below, search = (
                self._seconds,
                self._searched,
                self._hits,
                self._with_hits,
                self._below,
                self._search,
            )
        assert search is not None, "finish() before describe()"
        summary = summarize(rows, context.proteins)
        summary["diamond"] = {
            "version": description.tool_version,
            "options": list(tdb.search_options()),
            "snapshot_date": search.database().snapshot,
            "benchmark": self.benchmark,
            "proteins_searched_now": searched,
            "proteins_from_cache": len(context.proteins) - searched,
            "hits_now": hits,
            "proteins_with_hits_now": with_hits,
            "proteins_with_hits_below_the_family_thresholds_now": below,
            "wall_time_s": round(seconds, 3),
        }
        context.log(
            f"{ANNOTATOR}: {summary['rows']['gene_rows']} row(s) on {summary['genes_with_row']} of {summary['genes']} gene(s); "
            f"families {summary['genes_by_family']}"
        )
        return replace(description, summary=summary)


def summarize(rows: Mapping[str, Sequence[Mapping[str, Any]]], proteins: Mapping[str, ProteinInput]) -> dict[str, Any]:
    """``metadata.annotator_summaries.tcdb``: the genes in scope and with a row, the genes per TC class, subclass,
    family and subfamily, the genes with a substrate row and the substrates transferred, the genes whose targets name
    more than one family, the genes whose family rests on the identity waiver of the coverage floors (T539) and the rows per feature type."""
    genes: set[str] = set()
    by_class: dict[str, set[str]] = {}
    by_subclass: dict[str, set[str]] = {}
    by_family: dict[str, set[str]] = {}
    by_subfamily: dict[str, set[str]] = {}
    family_names: dict[str, str | None] = {}
    by_substrate: dict[str, set[str]] = {}
    with_substrate: set[str] = set()
    waived: set[str] = set()
    several: set[str] = set()
    per_type: dict[str, int] = {}
    gene_rows = 0
    for key, protein_rows in rows.items():
        tags = proteins[key].locus_tags if key in proteins else ()
        for row in protein_rows:
            qualifiers = row.get("qualifiers") or {}
            gene_rows += len(tags)
            genes.update(tags)
            per_type[str(row["feature_type"])] = per_type.get(str(row["feature_type"]), 0) + len(tags)
            level = qualifiers.get("tc_level")
            if level == "family":
                by_class.setdefault(f"{qualifiers.get('tc_class')} {qualifiers.get('tc_class_name')}", set()).update(tags)
                by_subclass.setdefault(f"{qualifiers.get('tc_subclass')} {qualifiers.get('tc_subclass_name')}", set()).update(tags)
                by_family.setdefault(str(row["feature_id"]), set()).update(tags)
                family_names[str(row["feature_id"])] = qualifiers.get("tc_family_name")
                if qualifiers.get("family_floors_waived"):
                    waived.update(tags)
                if qualifiers.get("other_family_hit"):
                    several.update(tags)
            elif level == "subfamily":
                by_subfamily.setdefault(str(row["feature_id"]), set()).update(tags)
            elif level == "substrate":
                with_substrate.update(tags)
                by_substrate.setdefault(f"{row['feature_id']} {row.get('feature_label')}", set()).update(tags)
    return {
        "genes": len({tag for protein in proteins.values() for tag in protein.locus_tags}),
        "genes_with_row": len(genes),
        "genes_by_class": {key: len(value) for key, value in sorted(by_class.items())},
        "genes_by_subclass": {key: len(value) for key, value in sorted(by_subclass.items())},
        "genes_by_family": {key: len(value) for key, value in sorted(by_family.items())},
        "family_names": dict(sorted(family_names.items())),
        "genes_by_subfamily": {key: len(value) for key, value in sorted(by_subfamily.items())},
        "genes_with_substrate_row": len(with_substrate),
        "genes_by_substrate": {key: len(value) for key, value in sorted(by_substrate.items())},
        "genes_with_another_family_among_targets": sorted(several),
        "genes_with_family_floors_waived": sorted(waived),
        "level_hints": {TRANSPORTER_TC: TC_LEVEL_HINT, TRANSPORTER_SUBSTRATE: SUBSTRATE_LEVEL_HINT},
        "thresholds": thresholds(),
        "rows": {"gene_rows": gene_rows, "genes": len(genes), "by_feature_type": dict(sorted(per_type.items()))},
    }


# --------------------------------------------------------------------------------------------------------------------
# The standalone command (`funsuite tcdb`)

#: The table `funsuite tcdb` writes: one line per protein with a TC family, the query first.
STANDALONE_TABLE = "tcdb.tsv"
STANDALONE_RECORD = "tcdb.json"
STANDALONE_COLUMNS: tuple[str, ...] = (
    "query",
    "locus_tags",
    "bgc_ids",
    "tc_class",
    "tc_class_name",
    "tc_subclass",
    "tc_subclass_name",
    "tc_family",
    "tc_family_name",
    "tc_subfamily",
    "tc_id",
    "levels_reached",
    "substrates",
    "accession",
    "name",
    "organism",
    "identity",
    "q_coverage",
    "t_coverage",
    "evalue",
    "bitscore",
    "q_start",
    "q_end",
    "second_best_tc_id",
    "families_hit",
)


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return ";".join(str(item) for item in value)
    return str(value).replace("\t", " ").replace("\n", " ")


def run_tcdb(
    proteins: Sequence[tuple[str, str]],
    out_dir: Path,
    threads: int,
    limit: Any,
    identities: Mapping[str, tuple[Sequence[str], Sequence[str]]] | None = None,
    search: tdb.TcdbSearch | None = None,
    benchmark: bool = False,
) -> dict[str, Any]:
    """``funsuite tcdb``: search ``proteins`` against the TCDB proteins (``benchmark``: the copy without the leakage
    proteins) and write :data:`STANDALONE_TABLE`, :data:`STANDALONE_RECORD` and DIAMOND's table (``raw/``) in
    ``out_dir``. The values are the annotator's rows. ``identities`` maps a query (a sequence key) to its locus tags and
    BGC ids, for a sample's BGC proteins. Returns the record."""
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / "raw"
    if raw.exists():
        shutil.rmtree(raw)
    raw.mkdir()
    search = search or tdb.TcdbSearch(benchmark=benchmark)
    version = search.version(limit)
    database = search.database()
    started = time.monotonic()
    rows, by_query, command = search_rows(search, list(proteins), raw, threads, limit, version)
    seconds = round(time.monotonic() - started, 3)
    lines = ["\t".join(STANDALONE_COLUMNS)]
    families: dict[str, int] = {}
    for query, _sequence in proteins:
        found = rows.get(query, [])
        if not found:
            continue
        tags, bgcs = (identities or {}).get(query, ((), ()))
        family = found[0]
        qualifiers = family["qualifiers"]
        second = qualifiers.get("second_best") or {}
        families[family["feature_id"]] = families.get(family["feature_id"], 0) + 1
        values = {
            "query": query,
            "locus_tags": list(tags),
            "bgc_ids": list(bgcs),
            "tc_class": qualifiers.get("tc_class"),
            "tc_class_name": qualifiers.get("tc_class_name"),
            "tc_subclass": qualifiers.get("tc_subclass"),
            "tc_subclass_name": qualifiers.get("tc_subclass_name"),
            "tc_family": qualifiers.get("tc_family"),
            "tc_family_name": qualifiers.get("tc_family_name"),
            "tc_subfamily": qualifiers.get("tc_subfamily") if "subfamily" in qualifiers.get("levels_reached", ()) else None,
            "tc_id": qualifiers.get("tc_id"),
            "levels_reached": qualifiers.get("levels_reached"),
            "substrates": [f"{r['feature_id']} {r['feature_label']}" for r in found if r["feature_type"] == TRANSPORTER_SUBSTRATE],
            "accession": qualifiers.get("accession"),
            "name": qualifiers.get("name"),
            "organism": qualifiers.get("organism"),
            "identity": family["identity"],
            "q_coverage": family["q_coverage"],
            "t_coverage": family["t_coverage"],
            "evalue": family["evalue"],
            "bitscore": family["score"],
            "q_start": family["q_start"],
            "q_end": family["q_end"],
            "second_best_tc_id": second.get("tc_id"),
            "families_hit": qualifiers.get("families_hit"),
        }
        lines.append("\t".join(_cell(values[column]) for column in STANDALONE_COLUMNS))
    (out_dir / STANDALONE_TABLE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    record = {
        "tool": TOOL,
        "tool_version": version,
        "method": upstream_method("diamond", version),
        "database": f"{tdb.DB_NAME}{tdb.BENCHMARK_SUFFIX}" if database.benchmark else tdb.DB_NAME,
        "snapshot_date": database.snapshot,
        "fasta": {"name": tdb.FASTA.name, "url": tdb.FASTA.url, "sha256": database.fasta_pin_sha256},
        "entries": database.entries,
        "benchmark": database.benchmark,
        "options": list(tdb.search_options()),
        "thresholds": thresholds(),
        "command": command,
        "queries": len(proteins),
        "queries_with_hit": len(by_query),
        "queries_with_family": sum(1 for query, _ in proteins if rows.get(query)),
        "queries_with_subfamily": sum(1 for query, _ in proteins if any(r["qualifiers"]["tc_level"] == "subfamily" for r in rows.get(query, []))),
        "queries_with_substrate": sum(1 for query, _ in proteins if any(r["feature_type"] == TRANSPORTER_SUBSTRATE for r in rows.get(query, []))),
        "hits": sum(len(hits) for hits in by_query.values()),
        "families": dict(sorted(families.items())),
        "level_hints": {TRANSPORTER_TC: TC_LEVEL_HINT, TRANSPORTER_SUBSTRATE: SUBSTRATE_LEVEL_HINT},
        "wall_time_s": seconds,
        "table": STANDALONE_TABLE,
    }
    (out_dir / STANDALONE_RECORD).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record
