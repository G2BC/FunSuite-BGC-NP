"""BGC Annotate (Step 2): CUPP groups of the CAZymes, with the CUPP 2023 release (T339; spec ``docs/bgc_annotate.md``
§3, §4.1, §5, §8, §9 and §24, "The CUPP annotator"; board decision 42, option A).

The annotator ``cupp`` is **opt-in** (decision 38, following decision 15): it runs only when asked for (``funsuite
bgc-annotate --cupp``, ``bgc_annotate.cupp.enabled: true``, a web job's ``cupp`` option) or named in an explicit
annotator list, and a run that leaves it off records it ``not_requested``. It runs CUPP 4.0.0 with its 2023.1 library
(:mod:`funsuite_bgc_np.cupp`: the files ``funsuite setup --tools cupp`` installs) on every protein of the consolidated BGCs
(spec §1; decision 41: the BGC proteins of every BGC Mining tool), one process per chunk (the library is loaded once per
process: about 40 s and 10-11 GB, so a chunk holds 10,000 proteins and every CPU, ``--nproc``).

CUPP (Barrett and Lange 2019) is a peptide-pattern classifier: a library of conserved unique peptide patterns (8-mers
with two ambiguous positions) built from the members of each CAZy family, clustered into CUPP groups that carry the
family, subfamily and EC numbers of their members. Its rows, all ``upstream:cupp@<version>``, evidence class
``sequence_model_match`` and level hint ``E3`` (spec §5: a family from a specialized classifier without a verified
catalytic site is E3, as dbCAN's; E2 needs T277 integrity ``competent`` for the family, and no catalytic rule covers a
CAZy family):

* ``cupp_group``: one row per annotation CUPP marks significant (its table's ``Significant`` empty: the score passes
  ``--cuppconfidence``, 5), ``feature_id`` the CUPP group (``GH16:21.3``), the domain's positions (1-based inclusive, on
  the protein), the score (``score_kind`` ``cupp_score``) and, in the qualifiers, the CAZy family, the CUPP branch, the
  best and full EC numbers and subfamilies as CUPP wrote them, the positions CUPP's peptides cover in the domain and
  the protein's length. An annotation CUPP marks ``!`` (not significant) gives no row: it stays in CUPP's own table
  under ``raw/cupp/<chunk>/`` and is counted in the summary, per family.

No row is a role or a level (§3.3). The class map of reconciliation names no ``cupp_group`` class (decision 45, card
T395): a CUPP row is one vote of the CAZy consensus (spec §6.2 P8), the CAZy family of its ``family`` qualifier, and gives
a gene its CAZy class only when dbCAN or eggNOG-mapper names the same family too; alone it is family evidence at E3 and
gives a gene with no other class the role ``unknown_conserved``. A row of AA1, AA3, AA4 or AA7 carries ``sm_overlap`` as
dbCAN's does (P8). When ``dbcan`` ran in the same step run its families are compared with CUPP's in the summary
(``Annotator.reads_rows``, optional); the rows never depend on them.
"""

from __future__ import annotations

import json
import shutil
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from .. import cupp as cp
from .. import ec_nomenclature as ecn
from ..annotation_contract import vocabulary
from ..consolidation.models import AnnotationDatabase, upstream_method
from .annotator import (
    Annotator,
    AnnotatorContext,
    AnnotatorDescription,
    ProteinInput,
    RowsBySubject,
    register_annotator,
)
from .cazy_families import sm_overlap_qualifiers

#: The annotator's id (spec §8).
ANNOTATOR = "cupp"
FEATURE_TYPE = "cupp_group"
#: The version of the row rules below: in the cache key, so a change annotates every protein again (2: the
#: ``sm_overlap`` qualifier of an AA1, AA3 or AA7 row, T395; 3: AA4 too, T488).
ROWS_VERSION = "3"
LEVEL_HINT = "E3"
DB_NAME = "CUPP library"
SCORE_KIND = "cupp_score"
SIGNIFICANCE_RULE = (
    "a row for each annotation CUPP marks significant (its Significant column empty: the score passes "
    "--cuppconfidence); an annotation it marks '!' is counted, never a row"
)
#: The annotator whose rows the summary compares CUPP's families with, when it ran in the same step run.
DBCAN_ANNOTATOR = "dbcan"
DBCAN_FAMILY = "cazy_family"


def _evidence_class() -> str:
    return next(e.evidence_class for e in vocabulary().feature_types[FEATURE_TYPE].emitters if e.annotator == ANNOTATOR)


def line_qualifiers(line: cp.CuppLine) -> dict[str, Any]:
    """The qualifiers of a row: CUPP's own values of the line, in its spelling."""
    qualifiers: dict[str, Any] = {
        "family": line.family,
        "branch": line.branch,
        "ec_best": list(line.ec_best),
        "ec_full": list(line.ec_full),
        "subfamily_best": list(line.subfamily_best),
        "subfamily_full": list(line.subfamily_full),
        "covered_positions": line.covered,
        "protein_length": line.length,
        "significance_rule": SIGNIFICANCE_RULE,
    }
    if line.below:
        qualifiers["below_confidence"] = list(line.below)
    return {**qualifiers, **sm_overlap_qualifiers(line.family)}


def protein_rows(lines: Sequence[cp.CuppLine], length: int, version: str, library_version: str) -> list[dict[str, Any]]:
    """The rows of one protein (module docstring), by position then group: one per significant annotation."""
    method = upstream_method(cp.METHOD_TOOL, version)
    rows: list[dict[str, Any]] = []
    for line in sorted(lines, key=lambda item: (item.start, item.end, item.group)):
        if not line.significant:
            continue
        span = line.length or length
        rows.append(
            {
                "tool": cp.TOOL_NAME,
                "tool_version": version,
                "method": method,
                "db_name": DB_NAME,
                "db_version": library_version,
                "feature_type": FEATURE_TYPE,
                "feature_id": line.group,
                "feature_label": None,
                "q_start": line.start,
                "q_end": line.end,
                "score": line.score,
                "score_kind": SCORE_KIND,
                "q_coverage": round((line.end - line.start + 1) / span, 6) if span >= line.end else None,
                "evidence_class": _evidence_class(),
                "level_hint": LEVEL_HINT,
                "qualifiers": line_qualifiers(line),
            }
        )
    return rows


def rows_from_run(run: cp.CuppRun, lengths: Mapping[str, int], version: str) -> dict[str, list[dict[str, Any]]]:
    """The rows of every protein of one run, by query id (a protein with no line has none)."""
    return {
        query: protein_rows(lines, lengths.get(query, 0), version, run.table.library_version)
        for query, lines in sorted(run.by_query.items())
    }


def database_records() -> tuple[AnnotationDatabase, ...]:
    """The library and its meta file of the 2023.1 release, each with its pinned sha256 (both state the release
    ``2023.1`` in every table CUPP writes: ``live``)."""
    return tuple(
        AnnotationDatabase(
            name=f"CUPP {what} ({Path(path).name})",
            version=cp.LIBRARY_VERSION,
            sha256=cp.INSTALLED_FILES[path][2],
            version_source="live",
        )
        for what, path in (("library", cp.LIBRARY_FILE), ("meta file", cp.META_FILE))
    )


@register_annotator
class Cupp(Annotator):
    """``cupp`` (T339, spec §8 and §24): CUPP 4.0.0 with its 2023.1 library, opt-in."""

    name = ANNOTATOR
    tool = cp.TOOL_NAME
    required_tools = (cp.TOOL, ecn.TOOL)  # the installation of funsuite setup --tools cupp and this platform's binary; the ENZYME release that checks its ECs
    ec_fields = {"cupp_group": ("qualifiers.ec_best", "qualifiers.ec_full")}  # T489: CUPP's EC annotations ("GH28:3.2.1.15"), checked against ENZYME by the runner
    reads_rows = (DBCAN_ANNOTATOR,)  # the summary's comparison only, when dbcan ran in the same step run
    chunk_size = 10000
    cpus_per_chunk = None

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._version = ""
        self._seconds = 0.0
        self._searched = 0

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        root = cp.cupp_root()
        problems = cp.asset_problems(root)
        if problems:
            raise cp.CuppError(problems[0])
        version = cp.cupp_version(cp.cupp_binary(root), context.limit)
        if version != cp.CUPP_VERSION:
            raise cp.CuppError(f"the CUPP binary of {root} states {version}, not the pinned {cp.CUPP_VERSION}. {cp.SETUP_HINT}")
        with self._lock:
            self._version = version
            self._seconds, self._searched = 0.0, 0
        context.log(f"{ANNOTATOR}: CUPP {version} with the library {cp.LIBRARY_VERSION} in {root}")
        return AnnotatorDescription(
            tool_version=version,
            version_source="live",
            databases=database_records(),
            parameters={
                "options": cp.options(),
                "zenodo_record": cp.ZENODO_RECORD,
                "archive_sha256": cp.ARCHIVE[2],
                "binary_sha256": {path: cp.INSTALLED_FILES[path][2] for path in sorted(cp.EXECUTABLES)},
                "rows_version": ROWS_VERSION,
            },
            command=tuple(cp.display_command(context.cpus)),
        )

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            version = self._version
        assert version, "annotate() before describe()"
        if not proteins:
            return {}
        started = time.monotonic()
        run = cp.run_cupp([(p.seq_key, p.translation.rstrip("*")) for p in proteins], workdir, context.cpus, context.limit)
        lengths = {p.seq_key: len(p.translation.rstrip("*")) for p in proteins}
        rows = rows_from_run(run, lengths, version)
        with self._lock:
            self._seconds += time.monotonic() - started
            self._searched += len(proteins)
        return {protein.seq_key: rows.get(protein.seq_key, []) for protein in proteins}

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        lines, missing_raw = read_raw(context.chunk_dirs, set(context.proteins))
        with self._lock:
            seconds, searched = self._seconds, self._searched
        dbcan_rows = context.rows.get(DBCAN_ANNOTATOR)
        summary = summarize(rows, context.proteins, lines, dbcan_rows)
        summary["cupp"] = {
            "version": description.tool_version,
            "library_version": cp.LIBRARY_VERSION,
            "zenodo_record": cp.ZENODO_RECORD,
            "options": cp.options(),
            "proteins_searched_now": searched,
            "proteins_from_cache": len(context.proteins) - searched,
            "wall_time_s": round(seconds, 3),
        }
        notes: tuple[str, ...] = ()
        if missing_raw:
            notes = (
                f"{ANNOTATOR}: the raw tables of {missing_raw} cached chunk(s) are gone, so the summary's counts of the "
                "annotations CUPP marked not significant leave their proteins out (the rows are complete)",
            )
        context.log(
            f"{ANNOTATOR}: {summary['rows']['gene_rows']} row(s) on {summary['genes_with_row']} of {summary['genes']} gene(s); "
            f"{summary['annotations']['not_significant']} annotation(s) CUPP marked not significant (no row)"
        )
        return replace(description, summary=summary, notes=description.notes + notes)


def read_raw(chunk_dirs: Sequence[Path], keys: set[str]) -> tuple[dict[str, list[cp.CuppLine]], int]:
    """CUPP's lines of the scope's proteins from the chunks' own tables, and how many chunk directories are gone."""
    found: dict[str, list[cp.CuppLine]] = {}
    missing = 0
    for directory in chunk_dirs:
        table = directory / cp.TABLE_FILE
        if not table.is_file():
            missing += 1
            continue
        for line in cp.read_table(table).lines:
            if line.query in keys:
                found.setdefault(line.query, []).append(line)
    return found, missing


def _families_of(rows: Sequence[Mapping[str, Any]], feature_type: str, family: Any) -> set[str]:
    return {str(family(row)) for row in rows if row.get("feature_type") == feature_type}


def summarize(
    rows: Mapping[str, Sequence[Mapping[str, Any]]],
    proteins: Mapping[str, ProteinInput],
    lines: Mapping[str, Sequence[cp.CuppLine]],
    dbcan_rows: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
) -> dict[str, Any]:
    """``metadata.annotator_summaries.cupp``: the genes with a row, per family and group; CUPP's annotations, significant
    and not (per family); and, when ``dbcan`` ran in the same step run, its CAZy families against CUPP's, gene by
    gene."""

    def tags(key: str) -> tuple[str, ...]:
        return proteins[key].locus_tags if key in proteins else ()

    gene_rows = 0
    genes_with_row: set[str] = set()
    families: dict[str, set[str]] = {}
    groups: dict[str, set[str]] = {}
    subfamilies: dict[str, set[str]] = {}
    for key, protein_rows_ in rows.items():
        for row in protein_rows_:
            gene_rows += len(tags(key))
            genes_with_row.update(tags(key))
            qualifiers = row.get("qualifiers") or {}
            families.setdefault(str(qualifiers.get("family")), set()).update(tags(key))
            groups.setdefault(str(row["feature_id"]), set()).update(tags(key))
            for subfamily in qualifiers.get("subfamily_best") or []:
                subfamilies.setdefault(str(subfamily), set()).update(tags(key))
    significant = not_significant = 0
    left_out: dict[str, set[str]] = {}
    for key in proteins:
        for line in lines.get(key, []):
            if line.significant:
                significant += len(tags(key))
            else:
                not_significant += len(tags(key))
                left_out.setdefault(line.family, set()).update(tags(key))
    summary: dict[str, Any] = {
        "genes": len({tag for protein in proteins.values() for tag in protein.locus_tags}),
        "genes_with_row": len(genes_with_row),
        "rows_by_feature_type": {FEATURE_TYPE: gene_rows},
        "families": {f: len(genes) for f, genes in sorted(families.items())},
        "groups": {g: len(genes) for g, genes in sorted(groups.items())},
        "subfamilies": {s: len(genes) for s, genes in sorted(subfamilies.items())},
        "annotations": {"significant": significant, "not_significant": not_significant},
        "not_significant_by_family": {f: len(genes) for f, genes in sorted(left_out.items())},
        "significance_rule": SIGNIFICANCE_RULE,
        "level_hint": LEVEL_HINT,
        "rows": {"gene_rows": gene_rows, "genes": len(genes_with_row)},
    }
    summary["dbcan_comparison"] = (
        compare_with_dbcan(rows, proteins, dbcan_rows)
        if dbcan_rows is not None
        else {"status": "not_compared", "reason": "dbcan did not finish in this BGC Annotate run"}
    )
    return summary


def compare_with_dbcan(
    rows: Mapping[str, Sequence[Mapping[str, Any]]],
    proteins: Mapping[str, ProteinInput],
    dbcan_rows: Mapping[str, Sequence[Mapping[str, Any]]],
) -> dict[str, Any]:
    """CUPP's families (the ``family`` of its rows) against dbCAN's (its ``cazy_family`` rows), protein by protein: the
    genes where both name the same family set, where both name a family but the sets differ, and where only one names
    one (with the locus tags and the families of each)."""
    same: set[str] = set()
    differ: dict[str, dict[str, list[str]]] = {}
    cupp_only: dict[str, list[str]] = {}
    dbcan_only: dict[str, list[str]] = {}
    for key, protein in proteins.items():
        mine = _families_of(rows.get(key, []), FEATURE_TYPE, lambda row: (row.get("qualifiers") or {}).get("family"))
        theirs = _families_of(dbcan_rows.get(key, []), DBCAN_FAMILY, lambda row: row["feature_id"])
        for tag in protein.locus_tags:
            if mine and theirs:
                if mine == theirs:
                    same.add(tag)
                else:
                    differ[tag] = {"cupp": sorted(mine), "dbcan": sorted(theirs)}
            elif mine:
                cupp_only[tag] = sorted(mine)
            elif theirs:
                dbcan_only[tag] = sorted(theirs)
    return {
        "status": "compared",
        "genes_same_families": len(same),
        "genes_different_families": dict(sorted(differ.items())),
        "genes_cupp_only": dict(sorted(cupp_only.items())),
        "genes_dbcan_only": dict(sorted(dbcan_only.items())),
    }


# --------------------------------------------------------------------------------------------------------------------
# The standalone command (`funsuite cupp`)

#: The table `funsuite cupp` writes: one line per protein, the query first.
STANDALONE_TABLE = "cupp.tsv"
STANDALONE_RECORD = "cupp.json"
STANDALONE_COLUMNS: tuple[str, ...] = (
    "query",
    "locus_tags",
    "bgc_ids",
    "cupp_groups",
    "families",
    "subfamilies",
    "ec_best",
    "positions",
    "not_significant",
)


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return ";".join(str(item) for item in value)
    return str(value).replace("\t", " ").replace("\n", " ")


def run_cupp_groups(
    proteins: Sequence[tuple[str, str]],
    out_dir: Path,
    threads: int,
    limit: Any,
    identities: Mapping[str, tuple[Sequence[str], Sequence[str]]] | None = None,
) -> dict[str, Any]:
    """``funsuite cupp``: run CUPP on ``proteins`` and write :data:`STANDALONE_TABLE`, :data:`STANDALONE_RECORD` and
    CUPP's own table and log (``raw/``) in ``out_dir``. The values are the annotator's rows. ``identities`` maps a query
    (a sequence key) to its locus tags and BGC ids, for a sample's BGC proteins. Returns the record."""
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / "raw"
    if raw.exists():
        shutil.rmtree(raw)
    root = cp.cupp_root()
    problems = cp.asset_problems(root)
    if problems:
        raise cp.CuppError(problems[0])
    version = cp.cupp_version(cp.cupp_binary(root), limit)
    started = time.monotonic()
    queries = [(name, sequence.rstrip("*")) for name, sequence in proteins]
    run = cp.run_cupp(queries, raw, threads, limit, root)
    seconds = round(time.monotonic() - started, 3)
    lengths = {name: len(sequence) for name, sequence in queries}
    rows = rows_from_run(run, lengths, version)
    lines = ["\t".join(STANDALONE_COLUMNS)]
    with_row = 0
    for query, _sequence in queries:
        tags, bgcs = (identities or {}).get(query, ((), ()))
        query_rows = rows.get(query, [])
        with_row += bool(query_rows)
        values = {
            "query": query,
            "locus_tags": list(tags),
            "bgc_ids": list(bgcs),
            "cupp_groups": [r["feature_id"] for r in query_rows],
            "families": sorted({r["qualifiers"]["family"] for r in query_rows}),
            "subfamilies": sorted({s for r in query_rows for s in r["qualifiers"]["subfamily_best"]}),
            "ec_best": sorted({e for r in query_rows for e in r["qualifiers"]["ec_best"]}),
            "positions": [f"{r['feature_id']}({r['q_start']}-{r['q_end']})" for r in query_rows],
            "not_significant": [f"{line.group}({line.start}-{line.end})" for line in run.by_query.get(query, []) if not line.significant],
        }
        lines.append("\t".join(_cell(values[column]) for column in STANDALONE_COLUMNS))
    (out_dir / STANDALONE_TABLE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    record = {
        "tool": cp.TOOL_NAME,
        "tool_version": version,
        "method": upstream_method(cp.METHOD_TOOL, version),
        "library_version": run.table.library_version,
        "zenodo_record": cp.ZENODO_RECORD,
        "files": {path: {"size": size, "sha256": digest} for path, (_member, size, digest) in cp.INSTALLED_FILES.items()},
        "options": cp.options(),
        "significance_rule": SIGNIFICANCE_RULE,
        "command": run.command,
        "queries": len(queries),
        "queries_with_annotation": len(run.by_query),
        "queries_with_row": with_row,
        "rows": sum(len(found) for found in rows.values()),
        "not_significant": sum(1 for line in run.table.lines if not line.significant),
        "wall_time_s": seconds,
        "table": STANDALONE_TABLE,
    }
    (out_dir / STANDALONE_RECORD).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record
