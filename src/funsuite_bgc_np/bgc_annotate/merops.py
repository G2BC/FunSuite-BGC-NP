"""BGC Annotate (Step 2): peptidase families from MEROPS with DIAMOND (T273; spec ``docs/bgc_annotate.md`` §3, §4.1,
§5, §7, §8, §9 and §20, "The MEROPS annotator").

The annotator ``merops`` searches every protein of the consolidated BGCs (spec §1; decision 41: the BGC proteins of every
BGC Mining tool) against the MEROPS peptidase and inhibitor units ``funsuite setup --tools merops`` installs
(:mod:`funsuite_bgc_np.merops_db`: ``meropsscan.lib`` of MEROPS 12.5, the units of the family type examples and
holotypes, with each family's clan from MEROPS's family table) with the card's ``diamond blastp --sensitive --evalue 1e-5
--max-target-seqs 5 --max-hsps 1`` (``TOOL_DEFAULTS["merops"]``), the DIAMOND of ``funsuite-mibig-blast``.

A protein with a hit gets **one** ``peptidase_family`` row, from its best hit (highest bit score, then lowest E-value,
then MERNUM): ``feature_id`` the MEROPS family (``S09``), its identity, coverages, E-value and bit score DIAMOND's own
(``upstream:diamond@<version>``, evidence class ``sequence_similarity``), level hint ``E3`` (spec §5: a MEROPS family
without a verified catalytic site; active sites are the catalytic-integrity annotator's, T277). A best hit that is a
MEROPS **non-peptidase homologue** (identifier ``X.9nn``, :data:`funsuite_bgc_np.merops_db.NON_PEPTIDASE_HOMOLOGUE_ID`:
``S33.971`` an epoxide hydrolase, ``C56.972`` an FGAM synthase, ``S09.979`` an acetylcholinesterase) says the protein is
of that family and not a peptidase (T477): the row's ``feature_label`` is "<family> non-peptidase homologue", its
qualifier ``non_peptidase_homologue`` is ``true`` and its level hint ``E4``; reconciliation gives such a row no peptidase
class and never an E2. Its qualifiers carry the
unit hit (MERNUM, MEROPS identifier, name, organism, unit ranges, source accession), the family's clan, subclan, name and
kind as MEROPS's family table records them, the catalytic type the family's letter names, whether the unit is an
inhibitor unit, the **second-best** target (another family, or the same) and every family among the targets DIAMOND
returned. The chunks run through the runner's per-key cache (500 proteins a chunk, each with every CPU); DIAMOND's own
table is kept in ``raw/merops/<chunk>/``.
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

from .. import merops_db as mdb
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
ANNOTATOR = "merops"
TOOL = "DIAMOND"
PEPTIDASE_FAMILY = "peptidase_family"
#: The version of the row rules below: in the cache key, so a change annotates every protein again.
ROWS_VERSION = "2"  # 2 (T477): a non-peptidase homologue's row is labelled so and hinted E4
LEVEL_HINT = "E3"
LEVEL_RULE = (
    "E3: a MEROPS family from DIAMOND's best hit to a MEROPS peptidase or inhibitor unit, without a verified catalytic "
    "site (spec §5); active sites are the catalytic_integrity annotator's (T277)"
)
#: The level hint of a row whose best hit is a non-peptidase homologue (T477): the protein is placed in the family, but the
#: unit it matches lacks catalytic residues, so the row is support for the family and not evidence of a peptidase.
NON_PEPTIDASE_HOMOLOGUE_LEVEL_HINT = "E4"
NON_PEPTIDASE_HOMOLOGUE_LEVEL_RULE = (
    "E4: DIAMOND's best hit is a MEROPS non-peptidase homologue (" + mdb.NON_PEPTIDASE_HOMOLOGUE_RULE + "): the protein is placed "
    "in the family and is not shown to be a peptidase, so the row gives no peptidase class and is never an E2 source (T477)"
)
BEST_HIT_RULE = "the target with the highest bit score, then the lowest E-value, then the lowest MERNUM"
#: The metadata of a target a row's ``second_best`` repeats.
_TARGET_KEYS: tuple[str, ...] = (
    "mernum",
    "merops_id",
    "name",
    "organism",
    "family",
    "clan",
    "catalytic_type",
    "inhibitor",
    "non_peptidase_homologue",
)


def _evidence_class() -> str:
    return next(e.evidence_class for e in vocabulary().feature_types[PEPTIDASE_FAMILY].emitters if e.annotator == ANNOTATOR)


def options() -> dict[str, Any]:
    """The options of every search (``TOOL_DEFAULTS["merops"]``, a constant of the code), a copy."""
    return dict(TOOL_DEFAULTS["merops"])


def _ordered(hits: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return sorted(hits, key=lambda h: (-float(h["bitscore"]), float(h["evalue"]), str(h["sseqid"])))


def _target(hit: Mapping[str, Any], meta: Mapping[str, Any]) -> dict[str, Any]:
    return {
        **{key: meta.get(key) for key in _TARGET_KEYS},
        "bitscore": float(hit["bitscore"]),
        "evalue": float(hit["evalue"]),
        "identity": round(float(hit["pident"]) / 100.0, 6),
        "q_start": int(hit["qstart"]),
        "q_end": int(hit["qend"]),
        "t_coverage": round(float(hit["scovhsp"]) / 100.0, 6),
    }


def protein_row(
    hits: Sequence[Mapping[str, Any]],
    references: Mapping[str, Mapping[str, Any]],
    version: str,
    release: str,
) -> dict[str, Any] | None:
    """The ``peptidase_family`` row of one protein from its DIAMOND hits (``None`` without a hit): the best hit's family
    (:data:`BEST_HIT_RULE`), the second-best target and every family among the targets in its qualifiers. A target with
    no metadata is a ``ValueError`` (the database and its metadata are one build)."""
    if not hits:
        return None
    ordered = _ordered(hits)
    metas = []
    for hit in ordered:
        meta = references.get(str(hit["sseqid"]))
        if meta is None:
            raise ValueError(f"DIAMOND named the subject {hit['sseqid']!r}, which is not a MEROPS unit of the installed database")
        metas.append(meta)
    best, meta = ordered[0], metas[0]
    homologue = bool(meta.get("non_peptidase_homologue"))
    second = _target(ordered[1], metas[1]) if len(ordered) > 1 else None
    if second is not None:
        second["same_family"] = metas[1].get("family") == meta.get("family")
    families = sorted({str(m.get("family")) for m in metas})
    qualifiers = {
        "database": mdb.DB_NAME,
        "release": release,
        **{key: meta.get(key) for key in mdb.METADATA_KEYS},
        "catalytic_type_rule": mdb.CATALYTIC_TYPE_RULE,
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
        "level_rule": NON_PEPTIDASE_HOMOLOGUE_LEVEL_RULE if homologue else LEVEL_RULE,
    }
    family_name = meta.get("family_name")
    if homologue:
        label = f"{meta.get('family')} non-peptidase homologue"
    else:
        label = f"{meta.get('family')} {family_name}" if family_name else str(meta.get("family"))
    return {
        "tool": TOOL,
        "tool_version": version,
        "method": upstream_method("diamond", version),
        "db_name": mdb.DB_NAME,
        "db_version": release,
        "feature_type": PEPTIDASE_FAMILY,
        "feature_id": str(meta.get("family")),
        "feature_label": label,
        "q_start": int(best["qstart"]),
        "q_end": int(best["qend"]),
        "score": float(best["bitscore"]),
        "score_kind": "bitscore",
        "evalue": float(best["evalue"]),
        "identity": round(float(best["pident"]) / 100.0, 6),
        "q_coverage": round(float(best["qcovhsp"]) / 100.0, 6),
        "t_coverage": round(float(best["scovhsp"]) / 100.0, 6),
        "evidence_class": _evidence_class(),
        "level_hint": NON_PEPTIDASE_HOMOLOGUE_LEVEL_HINT if homologue else LEVEL_HINT,
        "qualifiers": qualifiers,
    }


def search_rows(
    search: mdb.MeropsSearch,
    proteins: Sequence[tuple[str, str]],
    workdir: Path,
    threads: int,
    limit: Any,
    version: str,
) -> tuple[dict[str, list[dict[str, Any]]], int, list[str]]:
    """Search ``proteins`` (``(query id, sequence)``) and build their rows: ``(rows by query, hits, command)``. The query
    FASTA is written outside ``workdir``, which keeps only DIAMOND's table."""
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
    release = search.database().release
    rows: dict[str, list[dict[str, Any]]] = {}
    for name in sorted(by_query):
        row = protein_row(by_query[name], references, version, release)
        if row is not None:
            rows[name] = [row]
    return rows, len(hits), command


def database_record(database: mdb.InstalledMerops) -> AnnotationDatabase:
    """The database a run records (spec §3.4): MEROPS, its release (no file states one: ``pinned``) and the sha256 of the
    pinned library."""
    return AnnotationDatabase(name=mdb.DB_NAME, version=database.release, sha256=database.library_sha256, version_source="pinned")


@register_annotator
class Merops(Annotator):
    """``merops`` (T273, spec §8 and §20): DIAMOND against the MEROPS peptidase and inhibitor units."""

    name = ANNOTATOR
    tool = TOOL
    required_tools = (mdb.TOOL,)  # DIAMOND (funsuite-mibig-blast) and the database of funsuite setup --tools merops
    chunk_size = 500
    cpus_per_chunk = None
    #: The search (a test replaces it).
    search_class = mdb.MeropsSearch

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._search: mdb.MeropsSearch | None = None
        self._version = ""
        self._seconds = 0.0
        self._searched = 0
        self._hits = 0

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        search = self.search_class()
        version = search.version(context.limit)
        database = search.database()
        with self._lock:
            self._search, self._version = search, version
            self._seconds, self._searched, self._hits = 0.0, 0, 0
        context.log(f"{ANNOTATOR}: DIAMOND {version} against MEROPS {database.release} ({database.entries} peptidase and inhibitor units)")
        return AnnotatorDescription(
            tool_version=version,
            version_source="live",
            databases=(database_record(database),),
            parameters={
                "diamond_options": list(mdb.search_options()),
                "release": database.release,
                "library_sha256": database.library_sha256,
                "fasta_sha256": database.fasta_sha256,
                "refs_sha256": database.refs_sha256,
                "entries": database.entries,
                "builder_version": search.manifest.get("builder_version"),
                "rows_version": ROWS_VERSION,
            },
            command=tuple(mdb.display_command(context.cpus)),
        )

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            search, version = self._search, self._version
        assert search is not None, "annotate() before describe()"
        if not proteins:
            return {}
        started = time.monotonic()
        rows, hits, _command = search_rows(search, [(p.seq_key, p.translation) for p in proteins], workdir, context.cpus, context.limit, version)
        with self._lock:
            self._seconds += time.monotonic() - started
            self._searched += len(proteins)
            self._hits += hits
        return {protein.seq_key: rows.get(protein.seq_key, []) for protein in proteins}

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        with self._lock:
            seconds, searched, hits, search = self._seconds, self._searched, self._hits, self._search
        assert search is not None, "finish() before describe()"
        summary = summarize(rows, context.proteins)
        summary["diamond"] = {
            "version": description.tool_version,
            "options": list(mdb.search_options()),
            "release": search.database().release,
            "proteins_searched_now": searched,
            "proteins_from_cache": len(context.proteins) - searched,
            "hits_now": hits,
            "wall_time_s": round(seconds, 3),
        }
        context.log(
            f"{ANNOTATOR}: {summary['rows']['gene_rows']} peptidase_family row(s) on {summary['genes_with_row']} of "
            f"{summary['genes']} gene(s); families {summary['genes_by_family']}"
        )
        return replace(description, summary=summary)


def summarize(rows: Mapping[str, Sequence[Mapping[str, Any]]], proteins: Mapping[str, ProteinInput]) -> dict[str, Any]:
    """``metadata.annotator_summaries.merops``: the genes in scope and with a row, the genes per family, clan, catalytic
    type and kind (peptidase or inhibitor unit), the genes whose best hit is a non-peptidase homologue (T477) and the
    genes whose targets name more than one family."""
    genes: set[str] = set()
    by_family: dict[str, set[str]] = {}
    by_clan: dict[str, set[str]] = {}
    by_type: dict[str, set[str]] = {}
    inhibitor: set[str] = set()
    homologues: set[str] = set()
    several: set[str] = set()
    gene_rows = 0
    for key, protein_rows in rows.items():
        tags = proteins[key].locus_tags if key in proteins else ()
        for row in protein_rows:
            qualifiers = row.get("qualifiers") or {}
            gene_rows += len(tags)
            genes.update(tags)
            by_family.setdefault(str(row["feature_id"]), set()).update(tags)
            by_clan.setdefault(str(qualifiers.get("clan")), set()).update(tags)
            kind = qualifiers.get("catalytic_type") or ("inhibitor" if qualifiers.get("inhibitor") else "none")
            by_type.setdefault(str(kind), set()).update(tags)
            if qualifiers.get("inhibitor"):
                inhibitor.update(tags)
            if qualifiers.get("non_peptidase_homologue"):
                homologues.update(tags)
            if qualifiers.get("other_family_hit"):
                several.update(tags)
    return {
        "genes": len({tag for protein in proteins.values() for tag in protein.locus_tags}),
        "genes_with_row": len(genes),
        "genes_by_family": {key: len(value) for key, value in sorted(by_family.items())},
        "genes_by_clan": {key: len(value) for key, value in sorted(by_clan.items())},
        "genes_by_catalytic_type": {key: len(value) for key, value in sorted(by_type.items())},
        "genes_with_inhibitor_unit": len(inhibitor),
        "genes_with_non_peptidase_homologue_hit": sorted(homologues),
        "genes_with_another_family_among_targets": sorted(several),
        "level_hint": LEVEL_HINT,
        "rows": {"gene_rows": gene_rows, "genes": len(genes)},
    }


# --------------------------------------------------------------------------------------------------------------------
# The standalone command (`funsuite merops`)

#: The table `funsuite merops` writes: one line per protein with a family, the query first.
STANDALONE_TABLE = "merops.tsv"
STANDALONE_RECORD = "merops.json"
STANDALONE_COLUMNS: tuple[str, ...] = (
    "query",
    "locus_tags",
    "bgc_ids",
    "family",
    "subfamily",
    "family_name",
    "clan",
    "catalytic_type",
    "inhibitor",
    "non_peptidase_homologue",
    "merops_id",
    "mernum",
    "name",
    "organism",
    "identity",
    "q_coverage",
    "t_coverage",
    "evalue",
    "bitscore",
    "q_start",
    "q_end",
    "second_best_family",
    "second_best_merops_id",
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


def run_merops(
    proteins: Sequence[tuple[str, str]],
    out_dir: Path,
    threads: int,
    limit: Any,
    identities: Mapping[str, tuple[Sequence[str], Sequence[str]]] | None = None,
    search: mdb.MeropsSearch | None = None,
) -> dict[str, Any]:
    """``funsuite merops``: search ``proteins`` against the MEROPS units and write :data:`STANDALONE_TABLE`,
    :data:`STANDALONE_RECORD` and DIAMOND's table (``raw/``) in ``out_dir``. The values are the annotator's rows.
    ``identities`` maps a query (a sequence key) to its locus tags and BGC ids, for a sample's BGC proteins. Returns the
    record."""
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / "raw"
    if raw.exists():
        shutil.rmtree(raw)
    raw.mkdir()
    search = search or mdb.MeropsSearch()
    version = search.version(limit)
    database = search.database()
    started = time.monotonic()
    rows, hits, command = search_rows(search, list(proteins), raw, threads, limit, version)
    seconds = round(time.monotonic() - started, 3)
    lines = ["\t".join(STANDALONE_COLUMNS)]
    families: dict[str, int] = {}
    for query, _sequence in proteins:
        tags, bgcs = (identities or {}).get(query, ((), ()))
        for row in rows.get(query, []):
            qualifiers = row["qualifiers"]
            second = qualifiers.get("second_best") or {}
            families[row["feature_id"]] = families.get(row["feature_id"], 0) + 1
            values = {
                "query": query,
                "locus_tags": list(tags),
                "bgc_ids": list(bgcs),
                "family": row["feature_id"],
                "subfamily": qualifiers.get("subfamily"),
                "family_name": qualifiers.get("family_name"),
                "clan": qualifiers.get("clan"),
                "catalytic_type": qualifiers.get("catalytic_type"),
                "inhibitor": qualifiers.get("inhibitor"),
                "non_peptidase_homologue": qualifiers.get("non_peptidase_homologue"),
                "merops_id": qualifiers.get("merops_id"),
                "mernum": qualifiers.get("mernum"),
                "name": qualifiers.get("name"),
                "organism": qualifiers.get("organism"),
                "identity": row["identity"],
                "q_coverage": row["q_coverage"],
                "t_coverage": row["t_coverage"],
                "evalue": row["evalue"],
                "bitscore": row["score"],
                "q_start": row["q_start"],
                "q_end": row["q_end"],
                "second_best_family": second.get("family"),
                "second_best_merops_id": second.get("merops_id"),
                "families_hit": qualifiers.get("families_hit"),
            }
            lines.append("\t".join(_cell(values[column]) for column in STANDALONE_COLUMNS))
    (out_dir / STANDALONE_TABLE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    record = {
        "tool": TOOL,
        "tool_version": version,
        "method": upstream_method("diamond", version),
        "database": mdb.DB_NAME,
        "release": database.release,
        "library": {"name": mdb.LIBRARY.name, "url": mdb.LIBRARY.url, "sha256": database.library_sha256},
        "entries": database.entries,
        "options": list(mdb.search_options()),
        "command": command,
        "queries": len(proteins),
        "queries_with_family": sum(1 for query, _ in proteins if rows.get(query)),
        "hits": hits,
        "families": dict(sorted(families.items())),
        "level_hint": LEVEL_HINT,
        "wall_time_s": seconds,
        "table": STANDALONE_TABLE,
    }
    (out_dir / STANDALONE_RECORD).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record
