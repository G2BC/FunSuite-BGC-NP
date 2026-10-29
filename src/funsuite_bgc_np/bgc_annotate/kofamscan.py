"""BGC Annotate (Step 2): KEGG orthologs under KO-specific adaptive thresholds with KofamScan (T492; spec
``docs/bgc_annotate.md`` §3, §4.1, §5, §7, §8, §9 and §27, "The KofamScan annotator").

The annotator ``kofamscan`` runs KofamScan 1.3.0 with the KOfam profile HMMs of its pinned release
(:mod:`funsuite_bgc_np.kofamscan`: the helper env ``funsuite-kofamscan``, the files ``funsuite setup --tools kofamscan``
installs) on every protein of the consolidated BGCs (spec §1; decision 41: the BGC proteins of every BGC Mining tool):
``exec_annotation -f detail-tsv`` runs HMMER's ``hmmsearch`` of each of the 28,000 profiles and lists every hit with a score of
at least 0; KofamScan marks ``*`` the hits whose score reaches the KO's **own** threshold, the one KOfam derives for each
profile (``ko_list``). That threshold is what eggNOG-mapper's orthology transfer lacks, and the reason this is a second source of
KEGG orthologs: a KO that only eggNOG gives, with no KofamScan hit near its threshold, is unsupported (card T493). Every hit
becomes a row, ``upstream:kofamscan@<version>``, evidence class ``sequence_model_match`` (a match to a profile HMM):

* ``kegg_ko`` (level hint ``E3``, like eggNOG's KO rows): a hit KofamScan marked ``*``, ``feature_id`` the KO (``K00001``),
  ``feature_label`` its KOfam definition. It is ordinary KO evidence: it informs the level, and P4 reads it as it reads eggNOG's.
* ``kegg_ko_candidate`` (level hint ``E4``, never informs a level, vocabulary 1.8.0): a hit below its KO's threshold, or of a KO
  that has none (KOfam gives none to 1,866 of its 28,453 KOs: too few sequences). Decision 58 keeps every KofamScan row, the
  unassigned ones too, because the KO corroboration of T493 reads their score against the threshold (a score of at least half
  of it is some support, the *R. edulis* audit's F20); a separate feature type is how reconciliation keeps them out of the
  level and of P4 (``never_informs_level``), with no code of its own.

Qualifiers of both: ``assigned``, ``score_type`` (the ``ko_list`` column: the threshold is for the full sequence or its best
domain), ``threshold`` and ``score_ratio`` (``score`` / ``threshold``; ``null`` for a KO with no threshold), ``rank_by_score`` (the
hit's place among the protein's hits, 1 the best), ``ko_definition`` and ``ec_from_definition`` (the EC numbers of the definition's
``[EC:...]``, as KEGG writes them: incomplete numbers such as ``1.1.1.-`` stay). The row's ``score`` is the table's bit score (one
decimal; ``score_kind`` ``bitscore``) and has no position and no E-value: the table has no domain coordinates, and HMMER's E-value
is against the proteins of the run, so it would change with how many a chunk holds (it stays in the kept table). The chunks run
through the runner's per-key cache (2,000 proteins a chunk, each with every CPU: one pass of 28,000 ``hmmsearch`` processes
through GNU parallel); the rows are made from the chunk's kept ``kofamscan.tsv`` and the installed ``ko_list`` alone, so a
change of this module's reading (:func:`reading_parameters`) makes the runner read them again (:meth:`Kofamscan.reread`) and run
KofamScan on nothing.
"""

from __future__ import annotations

import json
import re
import shutil
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from .. import ec_nomenclature as ecn
from .. import kofamscan as kf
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

#: The annotator's id (spec §8).
ANNOTATOR = "kofamscan"
ASSIGNED = "kegg_ko"
CANDIDATE = "kegg_ko_candidate"
FEATURE_TYPES: tuple[str, ...] = (ASSIGNED, CANDIDATE)
#: The version of the row rules below: in the reading key (:func:`reading_parameters`), not the cache key, so a change makes
#: the runner read every cached chunk's kept table again and run KofamScan on nothing.
ROWS_VERSION = "1"
LEVEL_HINTS: dict[str, str] = {ASSIGNED: "E3", CANDIDATE: "E4"}
SCORE_KIND = "bitscore"
DB_NAME = kf.DATABASE_NAME
THRESHOLD_RULE = (
    "a KOfam profile hit is assigned when its score reaches the KO's own threshold (ko_list: the F-measure-optimal score of the "
    "profile, for the full sequence or its best domain); a KO with no threshold is never assigned (KofamScan's rule, unchanged)"
)
#: The ``[EC:...]`` of a KEGG definition: one or more numbers, space-separated, each possibly incomplete (``1.1.1.-``).
EC_PATTERN = re.compile(r"\[EC:([^\]]+)\]")
#: The score-ratio bands of the summary's account of the unassigned hits: the edge is the floor of the KO support rule of
#: reconciliation (T493, ``ko_support_min_score_ratio``: the *R. edulis* audit's F20, one half), one number in one place.
SUPPORT_BAND = float(TOOL_DEFAULTS["bgc_annotate"]["ko_support_min_score_ratio"])


def ec_from_definition(definition: str) -> list[str]:
    """The EC numbers of a KO definition's ``[EC:...]`` brackets, each once, in order and as KEGG writes them."""
    found: dict[str, None] = {}
    for bracket in EC_PATTERN.findall(definition or ""):
        for token in bracket.split():
            found.setdefault(token, None)
    return list(found)


def _evidence_class(feature_type: str) -> str:
    return next(e.evidence_class for e in vocabulary().feature_types[feature_type].emitters if e.annotator == ANNOTATOR)


def protein_rows(hits: Sequence[kf.KofamHit], kos: Mapping[str, kf.KoInfo], version: str, db_version: str) -> list[dict[str, Any]]:
    """The rows of one protein (module docstring), from its best score down: ``hits`` are already in that order
    (:func:`funsuite_bgc_np.kofamscan.read_detail`), and ``rank_by_score`` is each one's place in it."""
    method = upstream_method(kf.METHOD_TOOL, version)
    rows: list[dict[str, Any]] = []
    for rank, hit in enumerate(hits, start=1):
        info = kos.get(hit.ko)
        if info is None:
            raise kf.KofamscanError(f"KofamScan reported {hit.ko}, which the installed ko_list does not hold")
        feature_type = ASSIGNED if hit.assigned else CANDIDATE
        ratio = round(hit.score / hit.threshold, 4) if hit.threshold else None
        rows.append(
            {
                "tool": kf.TOOL_NAME,
                "tool_version": version,
                "method": method,
                "db_name": DB_NAME,
                "db_version": db_version,
                "feature_type": feature_type,
                "feature_id": hit.ko,
                "feature_label": hit.definition if hit.assigned else None,
                "score": hit.score,
                "score_kind": SCORE_KIND,
                "evidence_class": _evidence_class(feature_type),
                "level_hint": LEVEL_HINTS[feature_type],
                "qualifiers": {
                    "assigned": hit.assigned,
                    "score_type": info.score_type,
                    "threshold": hit.threshold,
                    "score_ratio": ratio,
                    "rank_by_score": rank,
                    "ko_definition": hit.definition,
                    "ec_from_definition": ec_from_definition(hit.definition),
                },
            }
        )
    return rows


def rows_from_run(run: kf.KofamRun, kos: Mapping[str, kf.KoInfo], version: str, db_version: str) -> dict[str, list[dict[str, Any]]]:
    """The rows of every protein of one run, by query id (a protein with no hit has none)."""
    return {query: protein_rows(hits, kos, version, db_version) for query, hits in sorted(run.hits.items())}


def reading_parameters() -> dict[str, Any]:
    """What this annotator's rows depend on besides KofamScan's own table (the runner's reading key, T333): this module's rows
    version and the vocabulary that gives each row its evidence class. A change of either makes the runner read every cached
    chunk's kept table again (:meth:`Kofamscan.reread`) instead of running KofamScan; none decides how the tool runs, which is the
    cache key's (``describe``'s ``parameters``)."""
    return {"rows_version": ROWS_VERSION, "vocabulary_version": vocabulary().version, "support_band": SUPPORT_BAND}


def database_records() -> tuple[AnnotationDatabase, ...]:
    """The two files of the pinned KOfam release, each with its pinned sha256 (no file states a release of its own: ``pinned``)."""
    return (
        AnnotationDatabase(
            name=f"{DB_NAME} profile HMMs ({kf.PROFILES_ARCHIVE})",
            version=f"{kf.DATABASE_RELEASE} ({kf.PROFILE_COUNT} profiles)",
            sha256=kf.ARCHIVES[kf.PROFILES_ARCHIVE][1],
            version_source="pinned",
        ),
        AnnotationDatabase(
            name=f"{DB_NAME} KO list with thresholds ({kf.KO_LIST})",
            version=kf.DATABASE_RELEASE,
            sha256=kf.KO_LIST_SHA256,
            version_source="pinned",
        ),
    )


@register_annotator
class Kofamscan(Annotator):
    """``kofamscan`` (T492, spec §8 and §27): KofamScan 1.3.0 with the KOfam profile HMMs of its pinned release."""

    name = ANNOTATOR
    tool = kf.TOOL_NAME
    required_tools = (kf.TOOL, ecn.TOOL)  # the funsuite-kofamscan env and the KOfam files of funsuite setup --tools kofamscan; the ENZYME release that checks its ECs
    ec_fields = {ASSIGNED: ("qualifiers.ec_from_definition",)}  # T489: the EC numbers of a KO's definition, checked against ENZYME by the runner
    reads_rows = ("eggnog_mapper",)  # the summary's comparison of the two sources of KEGG orthologs, when eggnog_mapper ran
    chunk_size = 2000
    cpus_per_chunk = None

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._version = ""
        self._kos: dict[str, kf.KoInfo] = {}
        self._seconds = 0.0
        self._searched = 0

    def describe(self, context: AnnotatorContext) -> AnnotatorDescription:
        problem = kf.env_problem()
        if problem:
            raise kf.KofamscanError(problem)
        bin_dir = kf.kofamscan_env_bin()
        assert bin_dir is not None
        version = kf.kofamscan_version(bin_dir, context.limit)
        if version != kf.KOFAMSCAN_VERSION:
            raise kf.KofamscanError(f"the KofamScan environment holds {version}, not the pinned {kf.KOFAMSCAN_VERSION}. {kf.HELPER_ENV_HINT}.")
        root = kf.kofamscan_root()
        problems = kf.asset_problems(root)
        if problems:
            raise kf.KofamscanError(problems[0])
        hmmer = kf.hmmer_version(bin_dir, context.limit)
        kos = kf.read_ko_list(root / kf.KO_LIST)
        with self._lock:
            self._version = version
            self._kos = kos
            self._seconds, self._searched = 0.0, 0
        context.log(f"{ANNOTATOR}: KofamScan {version} (HMMER {hmmer}) with the KOfam profiles {kf.DATABASE_RELEASE} in {root}")
        return AnnotatorDescription(
            tool_version=version,
            version_source="live",
            databases=database_records(),
            parameters={
                "options": kf.options(),
                "hmmer_version": hmmer,
                "database_release": kf.DATABASE_RELEASE,
                "data_files": {name: digest for name, (_size, digest) in kf.ARCHIVES.items()},
                "ko_list_sha256": kf.KO_LIST_SHA256,
                "profiles_listing_sha256": kf.PROFILES_LISTING_SHA256,
                "commit": kf.KOFAMSCAN_COMMIT,
            },
            # What decides only how KofamScan's table is read into rows: a change re-reads the chunks' kept tables.
            reading_parameters=reading_parameters(),
            command=tuple(kf.display_command(context.cpus)),
        )

    def annotate(self, proteins: Sequence[ProteinInput], workdir: Path, context: AnnotatorContext) -> RowsBySubject:
        with self._lock:
            version, kos = self._version, self._kos
        assert version, "annotate() before describe()"
        if not proteins:
            return {}
        started = time.monotonic()
        run = kf.run_exec_annotation([(p.seq_key, p.translation) for p in proteins], workdir, context.cpus, context.limit)
        rows = rows_from_run(run, kos, version, kf.DATABASE_RELEASE)
        with self._lock:
            self._seconds += time.monotonic() - started
            self._searched += len(proteins)
        return {protein.seq_key: rows.get(protein.seq_key, []) for protein in proteins}

    def reread(self, proteins: Sequence[ProteinInput], raw_dir: Path, context: AnnotatorContext) -> RowsBySubject:
        """The rows of ``proteins`` made again from a cached chunk's own detail table (``raw_dir/kofamscan.tsv``, read and left as
        it is), by the same reading as :meth:`annotate`: the runner calls it when only :func:`reading_parameters` changed, so
        KofamScan does not run. A table that is not there is :class:`kf.KofamscanError`, and the chunk stays as it was."""
        with self._lock:
            version, kos = self._version, self._kos
        assert version, "reread() before describe()"
        run = kf.read_run(raw_dir)
        rows = rows_from_run(run, kos, version, kf.DATABASE_RELEASE)
        return {protein.seq_key: rows.get(protein.seq_key, []) for protein in proteins}

    def finish(
        self, description: AnnotatorDescription, rows: Mapping[str, Sequence[Mapping[str, Any]]], context: AnnotatorContext
    ) -> AnnotatorDescription:
        with self._lock:
            seconds, searched = self._seconds, self._searched
        summary = summarize(rows, context.proteins, context.rows.get("eggnog_mapper"))
        summary["kofamscan"] = {
            "version": description.tool_version,
            "commit": kf.KOFAMSCAN_COMMIT,
            "hmmer_version": description.parameters.get("hmmer_version"),
            "database_release": kf.DATABASE_RELEASE,
            "options": kf.options(),
            "proteins_searched_now": searched,
            "proteins_from_cache": len(context.proteins) - searched,
            "wall_time_s": round(seconds, 3),
        }
        context.log(
            f"{ANNOTATOR}: {summary['rows']['gene_rows']} row(s) on {summary['genes_with_row']} of {summary['genes']} gene(s); "
            f"{summary['genes_with'][ASSIGNED]} with a KO assigned at its own threshold ({summary['distinct_assigned_kos']} distinct), "
            f"{summary['genes_with'][CANDIDATE]} with a hit below its KO's threshold"
            + (
                f"; against eggNOG-mapper's KOs: {summary['eggnog_comparison']['genes_by_agreement']}"
                if summary.get("eggnog_comparison")
                else ""
            )
        )
        return replace(description, summary=summary)


def agreement_class(kofamscan: set[str], eggnog: set[str]) -> str:
    """How two sets of KOs on one protein relate: ``identical``, ``overlap`` (some KO in common), ``conflict`` (both name KOs and
    none in common), ``kofamscan_only``, ``eggnog_only`` or ``neither``."""
    if kofamscan and eggnog:
        if kofamscan == eggnog:
            return "identical"
        return "overlap" if kofamscan & eggnog else "conflict"
    if kofamscan:
        return "kofamscan_only"
    if eggnog:
        return "eggnog_only"
    return "neither"


def compare_with_eggnog(
    rows: Mapping[str, Sequence[Mapping[str, Any]]],
    proteins: Mapping[str, ProteinInput],
    eggnog_rows: Mapping[str, Sequence[Mapping[str, Any]]],
) -> dict[str, Any]:
    """The two sources of KEGG orthologs side by side, on the proteins both searched: per gene, how the set of KOs KofamScan
    assigns relates to the set of ``kegg_ko`` rows eggNOG-mapper gave (:func:`agreement_class`), and, for each eggNOG KO, what
    KofamScan has for the same protein and KO (``assigned``; a hit below its threshold, at least half of it or less; no hit
    at all: the support the KO corroboration of T493 reads)."""

    def tags(key: str) -> int:
        return len(proteins[key].locus_tags) if key in proteins else 0

    by_agreement: dict[str, int] = {}
    support: dict[str, int] = {"assigned": 0, "below_threshold_half_or_more": 0, "below_threshold_under_half": 0, "no_threshold": 0, "no_hit": 0}
    compared_genes = 0
    for key in sorted(set(rows) & set(eggnog_rows) & set(proteins)):
        own = rows[key]
        n = tags(key)
        assigned = {str(r["feature_id"]) for r in own if r["feature_type"] == ASSIGNED}
        egg = {str(r["feature_id"]) for r in eggnog_rows[key] if r.get("feature_type") == "kegg_ko"}
        label = agreement_class(assigned, egg)
        by_agreement[label] = by_agreement.get(label, 0) + n
        compared_genes += n
        by_ko = {str(r["feature_id"]): r for r in own}
        for ko in sorted(egg):
            hit = by_ko.get(ko)
            if hit is None:
                state = "no_hit"
            elif hit["feature_type"] == ASSIGNED:
                state = "assigned"
            else:
                ratio = (hit.get("qualifiers") or {}).get("score_ratio")
                if ratio is None:
                    state = "no_threshold"
                else:
                    state = "below_threshold_half_or_more" if ratio >= SUPPORT_BAND else "below_threshold_under_half"
            support[state] += n
    return {
        "genes_compared": compared_genes,
        "genes_by_agreement": dict(sorted(by_agreement.items())),
        "eggnog_kos_by_kofamscan_support": support,
        "agreement_rule": "per gene: identical = the same KOs; overlap = some in common; conflict = both give KOs and none in common",
    }


def summarize(
    rows: Mapping[str, Sequence[Mapping[str, Any]]],
    proteins: Mapping[str, ProteinInput],
    eggnog_rows: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
) -> dict[str, Any]:
    """``metadata.annotator_summaries.kofamscan``: the genes with a hit, with an assigned KO and with only unassigned hits, the
    rows per feature type, the KOs assigned (distinct, per gene) and the unassigned hits by how near they come to their
    threshold; against eggNOG-mapper's KEGG orthologs when it ran in the same step run (``eggnog_comparison``)."""

    def tags(key: str) -> tuple[str, ...]:
        return proteins[key].locus_tags if key in proteins else ()

    per_type: dict[str, dict[str, Any]] = {ft: {"gene_rows": 0, "genes": set()} for ft in FEATURE_TYPES}
    genes_with_row: set[str] = set()
    assigned_kos: dict[str, set[str]] = {}
    assigned_per_gene: dict[str, set[str]] = {}
    bands = {"below_threshold_half_or_more": 0, "below_threshold_under_half": 0, "no_threshold": 0}
    gene_rows = 0
    for key, protein_rows_ in rows.items():
        for row in protein_rows_:
            n = tags(key)
            entry = per_type[row["feature_type"]]
            entry["gene_rows"] += len(n)
            entry["genes"].update(n)
            gene_rows += len(n)
            genes_with_row.update(n)
            if row["feature_type"] == ASSIGNED:
                assigned_kos.setdefault(row["feature_id"], set()).update(n)
                for tag in n:
                    assigned_per_gene.setdefault(tag, set()).add(row["feature_id"])
            else:
                ratio = (row.get("qualifiers") or {}).get("score_ratio")
                band = "no_threshold" if ratio is None else ("below_threshold_half_or_more" if ratio >= SUPPORT_BAND else "below_threshold_under_half")
                bands[band] += len(n)
    genes = {tag for protein in proteins.values() for tag in protein.locus_tags}
    per_gene_counts: dict[str, int] = {"0": 0, "1": 0, "2": 0, "3_or_more": 0}
    for tag in genes:
        count = len(assigned_per_gene.get(tag, ()))
        per_gene_counts["3_or_more" if count >= 3 else str(count)] += 1
    summary: dict[str, Any] = {
        "genes": len(genes),
        "genes_with_row": len(genes_with_row),
        "rows_by_feature_type": {ft: per_type[ft]["gene_rows"] for ft in FEATURE_TYPES},
        "genes_with": {ft: len(per_type[ft]["genes"]) for ft in FEATURE_TYPES},
        "genes_with_only_unassigned_hits": len(per_type[CANDIDATE]["genes"] - per_type[ASSIGNED]["genes"]),
        "distinct_assigned_kos": len(assigned_kos),
        "genes_by_assigned_ko_count": per_gene_counts,
        "genes_per_assigned_ko": {ko: len(found) for ko, found in sorted(assigned_kos.items())},
        "unassigned_hits_by_score_ratio": bands,
        "threshold_rule": THRESHOLD_RULE,
        "support_band": SUPPORT_BAND,
        "level_hints": dict(LEVEL_HINTS),
        "rows": {"gene_rows": gene_rows, "genes": len(genes_with_row)},
    }
    if eggnog_rows is not None:
        summary["eggnog_comparison"] = compare_with_eggnog(rows, proteins, eggnog_rows)
    return summary


# --------------------------------------------------------------------------------------------------------------------
# The standalone command (`funsuite kofamscan`)

#: The table `funsuite kofamscan` writes: one line per protein, the query first.
STANDALONE_TABLE = "kofamscan.tsv"
STANDALONE_RECORD = "kofamscan.json"
STANDALONE_COLUMNS: tuple[str, ...] = (
    "query",
    "locus_tags",
    "bgc_ids",
    "assigned_kos",
    "assigned_definitions",
    "ec_from_definition",
    "best_unassigned",
    "hits",
)


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return ";".join(str(item) for item in value)
    return str(value).replace("\t", " ").replace("\n", " ")


def run_kofamscan(
    proteins: Sequence[tuple[str, str]],
    out_dir: Path,
    threads: int,
    limit: Any,
    identities: Mapping[str, tuple[Sequence[str], Sequence[str]]] | None = None,
) -> dict[str, Any]:
    """``funsuite kofamscan``: run KofamScan on ``proteins`` and write :data:`STANDALONE_TABLE`, :data:`STANDALONE_RECORD` and
    KofamScan's own detail table (``raw/``) in ``out_dir``. The values are the annotator's rows. ``identities`` maps a query (a
    sequence key) to its locus tags and BGC ids, for a sample's BGC proteins. Returns the record."""
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / "raw"
    if raw.exists():
        shutil.rmtree(raw)
    problem = kf.env_problem()
    if problem:
        raise kf.KofamscanError(problem)
    bin_dir = kf.kofamscan_env_bin()
    assert bin_dir is not None
    version = kf.kofamscan_version(bin_dir, limit)
    hmmer = kf.hmmer_version(bin_dir, limit)
    root = kf.kofamscan_root()
    problems = kf.asset_problems(root)
    if problems:
        raise kf.KofamscanError(problems[0])
    kos = kf.read_ko_list(root / kf.KO_LIST)
    started = time.monotonic()
    run = kf.run_exec_annotation(list(proteins), raw, threads, limit, root)
    seconds = round(time.monotonic() - started, 3)
    rows = rows_from_run(run, kos, version, kf.DATABASE_RELEASE)
    lines = ["\t".join(STANDALONE_COLUMNS)]
    counts = {ft: 0 for ft in FEATURE_TYPES}
    with_ko = 0
    for query, _sequence in proteins:
        tags, bgcs = (identities or {}).get(query, ((), ()))
        query_rows = rows.get(query, [])
        for row in query_rows:
            counts[row["feature_type"]] += 1
        assigned = [r for r in query_rows if r["feature_type"] == ASSIGNED]
        unassigned = [r for r in query_rows if r["feature_type"] == CANDIDATE]
        with_ko += bool(assigned)
        best = unassigned[0] if unassigned else None
        values = {
            "query": query,
            "locus_tags": list(tags),
            "bgc_ids": list(bgcs),
            "assigned_kos": [r["feature_id"] for r in assigned],
            "assigned_definitions": [r["qualifiers"]["ko_definition"] for r in assigned],
            "ec_from_definition": sorted({ec for r in assigned for ec in r["qualifiers"]["ec_from_definition"]}),
            "best_unassigned": "" if best is None else f"{best['feature_id']}:{best['score']}/{best['qualifiers']['threshold']}",
            "hits": len(query_rows),
        }
        lines.append("\t".join(_cell(values[column]) for column in STANDALONE_COLUMNS))
    (out_dir / STANDALONE_TABLE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    record = {
        "tool": kf.TOOL_NAME,
        "tool_version": version,
        "method": upstream_method(kf.METHOD_TOOL, version),
        "commit": kf.KOFAMSCAN_COMMIT,
        "hmmer_version": hmmer,
        "database_release": kf.DATABASE_RELEASE,
        "databases": {name: {"size": size, "sha256": digest} for name, (size, digest) in kf.ARCHIVES.items()},
        "options": kf.options(),
        "threshold_rule": THRESHOLD_RULE,
        "command": run.command,
        "queries": len(proteins),
        "queries_with_hit": sum(1 for query, _ in proteins if query in run.hits),
        "queries_with_assigned_ko": with_ko,
        "values_by_feature_type": counts,
        "wall_time_s": seconds,
        "table": STANDALONE_TABLE,
    }
    (out_dir / STANDALONE_RECORD).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record
