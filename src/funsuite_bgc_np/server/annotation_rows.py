"""BGC Annotate's evidence rows, served one BGC at a time (T350 and T352, decision 42).

The dataset ``GET /api/results`` serves carries BGC Annotate's summaries and not their evidence rows: a BGC's own BGC-level
rows (``BgcAnnotationSummary.context_rows``) were 70 % of the NC_007199.1 dataset, and the rows of its genes would be
more. The web asks for the rows of the one BGC it shows, when it shows them, through an endpoint of this family:

- ``GET /api/results/annotation-context?sample=<sample>&bgc=<bgc id>`` (``bgc_context_rows``, T350): the BGC's
  ``context_rows`` read from the sample's ``bgc_annotate/bgc_annotate.json``, as ``{"sample", "bgc_id", "count",
  "context_rows": {evidence id: row}, "source"}``. The rows are the report's own ``AnnotationEvidence`` records,
  validated, in the order and with the ids the report keeps (``BgcContextRows`` of ``consolidation/models.py``).
- ``GET /api/results/annotation-evidence?sample=<sample>&bgc=<bgc id>`` (``gene_evidence_rows``, T352): the rows behind
  the summaries of the BGC's genes, read from the sample's gene evidence tables ``bgc_annotate/evidence/<annotator>.tsv``,
  as ``{"sample", "bgc_id", "count", "gene_rows": {locus tag: {evidence id: row}}, "tables"}`` (``BgcGeneEvidenceRows``).
  A gene's rows are the ones its summary cites (``evidence_ids``: the rows behind every value, its flags and conflicts
  included, spec section 2.2, then the ``predicted_product_evidence_ids`` that ``evidence_ids`` does not hold, T509, then the
  ``virulence.evidence_ids`` of the virulence axis, T686: the rows of a PHI-base hit, a family, a classifier call or a Starship cargo position, which decide no value of the gene, then the ``self_resistance.evidence_ids`` of the resistance track, T694: a candidate, a co-location or a bacterial AMR profile hit, which decide no value of the gene) that the
  tables hold for the gene, in the summary's order, each validated as the contract
  declares it. The annotators' other rows of the gene
  stay in the tables: the page shows the rows a value rests on, so serving the rest was 94 % of the bytes of the largest BGC
  of NC_007199.1 (5.0 MB against 0.3 MB) for rows no view draws. The tables are read line by line and only the lines of the
  wanted ``(locus tag, evidence id)`` pairs are parsed. With ``bgc=outside-bgcs`` (:data:`OUTSIDE_BGCS_KEY`, T614) it answers for the genes no BGC
  lists: every gene summary of the report with empty ``bgc_ids`` and the rows of the tables whose ``bgc_ids`` are empty.

**The pattern** (``ANNOTATION_ROWS_ENDPOINTS`` below, served by ``FunSuiteServerHandler._handle_annotation_rows``): an
endpoint is a path and a *loader*, ``(sample directory, bgc id) -> JSON object``. The handler does everything that is the
same for every endpoint, in this order, and a loader only reads and shapes:

1. ``sample`` must be a ``plain_name`` (400 otherwise) and ``bgc`` a non-empty id of at most ``MAX_BGC_ID_CHARS``
   characters (400), a BGC id being only ever a key, never a path;
2. the sample must be a directory directly under the results root, matched by its exact name (404);
3. a tree written before the five-step layout is refused with the one message every reader gives it (409);
4. the loader runs; it raises :class:`AnnotationRowsRefused` for what it knows (a missing file or BGC: 404; a file it will
   not read or cannot read: 403, 500), and anything else is the server's 500 (``_guarded``).

A file a loader reads goes through :func:`tree_file`: it must be a file of the sample's results tree whose real path,
links followed, is inside that tree (the rule of ``pipeline_runner._svg_inside_tree``, T248). The server is
unauthenticated and serves trees it did not write, so a link that leaves the tree is not followed. No CORS header is sent
and the request is a ``GET``: the Host guard of ``_refuse_foreign_request`` applies to it like to every route.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path
from typing import Any

from ..annotation_contract import GENE_EVIDENCE_COLUMNS
from ..consolidation.models import (
    OUTSIDE_BGCS_KEY,
    AnnotationEvidence,
    BgcAnnotationSummary,
    BgcContextRows,
    BgcGeneEvidenceRows,
    GeneAnnotation,
)
from ..results_layout import locate
from ..step_reports import BGC_ANNOTATE_EVIDENCE_DIR, BGC_ANNOTATE_REPORT

#: The longest BGC id a request may name. An id is a key into the report, never a path; the cap keeps a query string
#: from being a way to make the server compare a megabyte.
MAX_BGC_ID_CHARS = 512


class AnnotationRowsRefused(Exception):
    """A loader's answer that is not rows: ``status`` and a message the web page shows as it is."""

    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.message = message
        self.status = int(status)


#: ``(sample directory, bgc id) -> JSON object``; raises :class:`AnnotationRowsRefused`.
AnnotationRowsLoader = Callable[[Path, str], dict[str, Any]]


def inside_tree(path: Path, directory: Path, sample_dir: Path) -> bool:
    """Whether ``path`` resolves, links followed, inside ``directory`` AND ``directory`` inside ``sample_dir``: a step folder that is itself a link
    out of the sample's tree serves nothing (T759: a results folder the user opened is read as data, whoever wrote it)."""
    try:
        real = directory.resolve()
        return path.resolve().is_relative_to(real) and real.is_relative_to(sample_dir.resolve())
    except (OSError, RuntimeError, ValueError):  # RuntimeError: a link loop (Path.resolve up to 3.12); ValueError: NUL
        return False


def tree_file(sample_dir: Path, relative: Path, what: str) -> Path:
    """``sample_dir / relative`` when it is a file whose real path, links followed, is inside ``sample_dir``.

    ``AnnotationRowsRefused`` 404 when there is no such file (``what`` names it, and that the step has not run), 403 when
    the file is there and resolves outside the sample's results tree (or cannot be resolved: a link loop, a NUL byte).
    """
    path = locate(sample_dir, relative)
    if not path.is_file():
        raise AnnotationRowsRefused(
            f"Sample '{sample_dir.name}' has no {what} ({relative.as_posix()}): the step that writes it has not run on this sample",
            HTTPStatus.NOT_FOUND,
        )
    try:
        inside = path.resolve().is_relative_to(sample_dir.resolve())
    except (OSError, RuntimeError, ValueError):  # RuntimeError: a link loop (Path.resolve up to 3.12); ValueError: NUL
        inside = False
    if not inside:
        raise AnnotationRowsRefused(
            f"The {what} of sample '{sample_dir.name}' ({relative.as_posix()}) is not read: it resolves outside the "
            "sample's results tree, and the server follows no link out of it",
            HTTPStatus.FORBIDDEN,
        )
    return path


def _read_report(sample_dir: Path) -> tuple[Path, dict[str, Any], list[Any]]:
    """The sample's BGC Annotate report: its path, its JSON object and its ``bgcs`` list (``AnnotationRowsRefused`` when the
    report is missing, outside the tree, unreadable or not a report)."""
    report = tree_file(sample_dir, BGC_ANNOTATE_REPORT, "BGC Annotate report")
    try:
        payload = json.loads(report.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:  # ValueError: JSONDecodeError and UnicodeDecodeError
        raise AnnotationRowsRefused(
            f"The BGC Annotate report {report} cannot be read: {err}. Re-run BGC Annotate on this sample.",
            HTTPStatus.INTERNAL_SERVER_ERROR,
        ) from err
    summaries = payload.get("bgcs") if isinstance(payload, dict) else None
    if not isinstance(summaries, list):
        raise AnnotationRowsRefused(
            f"The BGC Annotate report {report} is not a report: expected a JSON object with a 'bgcs' list. Re-run BGC Annotate on this sample.",
            HTTPStatus.INTERNAL_SERVER_ERROR,
        )
    return report, payload, summaries


def _bgc_summary(sample_dir: Path, report: Path, summaries: list[Any], bgc_id: str) -> BgcAnnotationSummary:
    """The report's summary of ``bgc_id``, validated against ``BgcAnnotationSummary`` (404 when the report has none, 500 when it
    breaks the contract). Only this BGC's summary is validated, not the whole report: ``GET /api/results`` validated the whole
    report when it merged the summaries, and a request for one BGC should not pay for the other 65 of a genome."""
    entry = next((s for s in summaries if isinstance(s, dict) and s.get("bgc_id") == bgc_id), None)
    if entry is None:
        raise AnnotationRowsRefused(
            f"The BGC Annotate report of sample '{sample_dir.name}' has no summary for BGC '{bgc_id}': it was written for "
            "another BGC Mining result of the sample, or BGC Annotate has not summarised this cluster. Re-run BGC Annotate on this sample.",
            HTTPStatus.NOT_FOUND,
        )
    try:
        return BgcAnnotationSummary.model_validate(entry)
    except ValueError as err:  # pydantic's ValidationError
        raise AnnotationRowsRefused(
            f"The summary of BGC '{bgc_id}' in {report} breaks the BGC Annotate contract: {err}. Re-run BGC Annotate on this sample.",
            HTTPStatus.INTERNAL_SERVER_ERROR,
        ) from err


def bgc_context_rows(sample_dir: Path, bgc_id: str) -> dict[str, Any]:
    """The BGC-level evidence rows of ``bgc_id``, from the sample's BGC Annotate report (T350).

    The summary is validated against ``BgcAnnotationSummary``, whose check is that every row is the BGC's own BGC-level row
    under its evidence id.
    """
    report, _, summaries = _read_report(sample_dir)
    summary = _bgc_summary(sample_dir, report, summaries, bgc_id)
    body = BgcContextRows(
        sample=sample_dir.name,
        bgc_id=bgc_id,
        count=len(summary.context_rows),
        context_rows=summary.context_rows,
        source=BGC_ANNOTATE_REPORT.as_posix(),
    )
    return body.model_dump(mode="json")


#: The header of a gene-evidence table (spec §3.1): what makes a ``.tsv`` of the evidence directory a table of rows.
_GENE_TABLE_HEADER = "\t".join(GENE_EVIDENCE_COLUMNS)
#: ``locus_tag`` and ``evidence_id``, the cells a line is matched on, are the first and the fourth of a gene-evidence line.
_EVIDENCE_ID_CELL = GENE_EVIDENCE_COLUMNS.index("evidence_id")


def _gene_tables(sample_dir: Path) -> list[Path]:
    """The gene-evidence tables of the sample, relative to its results tree and sorted: ``bgc_annotate/evidence/<annotator>.tsv``
    (not the ``<annotator>.bgc.tsv`` BGC tables). Each goes through :func:`tree_file` when it is read."""
    directory = locate(sample_dir, BGC_ANNOTATE_EVIDENCE_DIR)
    if not directory.is_dir():
        raise AnnotationRowsRefused(
            f"Sample '{sample_dir.name}' has no evidence tables ({BGC_ANNOTATE_EVIDENCE_DIR.as_posix()}): the step that writes "
            "them has not run on this sample",
            HTTPStatus.NOT_FOUND,
        )
    try:
        names = sorted(e.name for e in directory.iterdir() if e.name.endswith(".tsv") and not e.name.endswith(".bgc.tsv"))
    except OSError as err:
        raise AnnotationRowsRefused(
            f"The evidence tables {directory} cannot be listed: {err}. Re-run BGC Annotate on this sample.",
            HTTPStatus.INTERNAL_SERVER_ERROR,
        ) from err
    if not names:
        raise AnnotationRowsRefused(
            f"Sample '{sample_dir.name}' has no gene evidence table in {BGC_ANNOTATE_EVIDENCE_DIR.as_posix()}: no annotator "
            "wrote rows, or the step has not run on this sample",
            HTTPStatus.NOT_FOUND,
        )
    return [BGC_ANNOTATE_EVIDENCE_DIR / name for name in names]


def _read_gene_rows(
    sample_dir: Path, relative: Path, bgc_id: str, wanted: dict[tuple[str, str], None], found: dict[tuple[str, str], AnnotationEvidence]
) -> None:
    """Read one gene-evidence table line by line and add to ``found`` the rows whose ``(locus_tag, evidence_id)`` is in ``wanted``
    and whose ``bgc_ids`` hold ``bgc_id`` (a row of a table written for another BGC Mining result is not this BGC's).

    Only a wanted line is split whole and validated (``AnnotationEvidence.from_tsv_values``); the others are matched on their
    first four cells. A table with another header, a line that is not a line of a table or a wanted row that breaks the
    contract is a 500 naming the table and the line. The first row of a pair is kept (the id hashes the annotator, so a
    pair is one row of one table).
    """
    path = tree_file(sample_dir, relative, "evidence table")
    where = relative.as_posix()
    try:
        with path.open(encoding="utf-8", newline="\n") as handle:
            header = handle.readline(len(_GENE_TABLE_HEADER) + 2).rstrip("\n")  # bounded: a longer first line is no header
            if header != _GENE_TABLE_HEADER:
                raise AnnotationRowsRefused(
                    f"The evidence table {where} is not a gene-evidence table of this contract: its header is not the columns "
                    "of spec section 3.1. Re-run BGC Annotate on this sample.",
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                )
            for number, line in enumerate(handle, start=2):
                head = line.split("\t", _EVIDENCE_ID_CELL + 1)
                if len(head) <= _EVIDENCE_ID_CELL:
                    if line.strip() == "":
                        continue
                    raise AnnotationRowsRefused(
                        f"Line {number} of the evidence table {where} is not a row of it (fewer than {_EVIDENCE_ID_CELL + 1} cells). "
                        "Re-run BGC Annotate on this sample.",
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                    )
                pair = (head[0], head[_EVIDENCE_ID_CELL])
                if pair not in wanted or pair in found:
                    continue
                try:
                    row = AnnotationEvidence.from_tsv_values(line.rstrip("\n").split("\t"))
                except ValueError as err:  # pydantic's ValidationError, a JSON error in the qualifiers, a wrong cell count
                    raise AnnotationRowsRefused(
                        f"Line {number} of the evidence table {where} breaks the BGC Annotate contract: {err}. "
                        "Re-run BGC Annotate on this sample.",
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                    ) from err
                if (not row.bgc_ids) if bgc_id == OUTSIDE_BGCS_KEY else (bgc_id in row.bgc_ids):
                    found[pair] = row
    except (OSError, UnicodeDecodeError) as err:
        raise AnnotationRowsRefused(
            f"The evidence table {path} cannot be read: {err}. Re-run BGC Annotate on this sample.", HTTPStatus.INTERNAL_SERVER_ERROR
        ) from err


def gene_evidence_rows(sample_dir: Path, bgc_id: str) -> dict[str, Any]:
    """The gene evidence rows behind the summaries of the genes of ``bgc_id`` (T352; the body is ``BgcGeneEvidenceRows``).

    The BGC's summary and its genes' summaries come from the sample's BGC Annotate report (validated against the contract:
    the BGC's, then each gene it lists); the ids each gene's summary lists in ``evidence_ids`` and in
    ``predicted_product_evidence_ids`` decide which lines of the gene-evidence tables are parsed. A BGC whose genes cite no row
    (a run with no annotator) needs no table and gets an empty answer. A cited id with no row in the tables is left out of the
    answer, which is how the page learns the tables and the report differ.
    """
    report, payload, summaries = _read_report(sample_dir)
    reported = payload.get("genes")
    by_tag = {g.get("locus_tag"): g for g in reported if isinstance(g, dict)} if isinstance(reported, list) else {}
    if bgc_id == OUTSIDE_BGCS_KEY:
        # the genes no BGC lists (T614): every gene summary of the report with no BGC, in the report's order
        tags = [tag for tag, raw in by_tag.items() if isinstance(tag, str) and not raw.get("bgc_ids")]
    else:
        tags = list(_bgc_summary(sample_dir, report, summaries, bgc_id).locus_tags)
    cited: dict[str, list[str]] = {}
    for tag in tags:
        raw = by_tag.get(tag)
        try:
            if raw is None:
                raise ValueError("the report holds no summary of this gene")
            gene = GeneAnnotation.model_validate(raw)
        except ValueError as err:
            raise AnnotationRowsRefused(
                f"The summary of gene '{tag}' of BGC '{bgc_id}' in {report} breaks the BGC Annotate contract: {err}. "
                "Re-run BGC Annotate on this sample.",
                HTTPStatus.INTERNAL_SERVER_ERROR,
            ) from err
        if (not gene.bgc_ids) if bgc_id == OUTSIDE_BGCS_KEY else (bgc_id in gene.bgc_ids):
            # the rows behind the gene's values, then the rows only its predicted product rests on (P18, T509): a predicted name's
            # evidence is not a value of the gene (no role, class or level reads a name), so reconciliation does not list it in
            # ``evidence_ids`` (294 of the 745 genes with a predicted name on Af293 cite a row outside it)
            # and the rows behind the virulence axis (T686, P19): a PHI-base hit, a family, a classifier call or a Starship cargo row decides no value of the gene (it is in
            # ``never_informs_level``), so it is in no ``evidence_ids`` either; the block cites its rows itself
            # and the rows behind the resistance track (T694, P6): an R2 row (a candidate or a co-location) or an R1 bacterial AMR profile hit is in never_informs_level too, so no gene cites it either
            ids = list(
                dict.fromkeys(
                    [
                        *gene.evidence_ids,
                        *gene.predicted_product_evidence_ids,
                        *(gene.virulence.evidence_ids if gene.virulence is not None else ()),
                        *(gene.self_resistance.evidence_ids if gene.self_resistance is not None else ()),
                    ]
                )
            )
            if ids:
                cited[tag] = ids
    found: dict[tuple[str, str], AnnotationEvidence] = {}
    tables: list[Path] = []
    if cited:
        wanted = dict.fromkeys((tag, evidence_id) for tag, ids in cited.items() for evidence_id in ids)
        tables = _gene_tables(sample_dir)
        for relative in tables:
            _read_gene_rows(sample_dir, relative, bgc_id, wanted, found)
    gene_rows = {
        tag: rows
        for tag, ids in cited.items()
        if (rows := {evidence_id: found[(tag, evidence_id)] for evidence_id in ids if (tag, evidence_id) in found})
    }
    body = BgcGeneEvidenceRows(
        sample=sample_dir.name,
        bgc_id=bgc_id,
        count=sum(len(rows) for rows in gene_rows.values()),
        gene_rows=gene_rows,
        tables=[relative.as_posix() for relative in tables],
    )
    return body.model_dump(mode="json")


#: Every endpoint of the family, by path. A card that adds one adds a row here and a loader above (T352 did, for
#: ``/api/results/annotation-evidence``); ``FunSuiteServerHandler._route_get`` serves each through
#: ``_handle_annotation_rows``.
ANNOTATION_ROWS_ENDPOINTS: dict[str, AnnotationRowsLoader] = {
    "/api/results/annotation-context": bgc_context_rows,
    "/api/results/annotation-evidence": gene_evidence_rows,
}
