"""BGC Annotate's evidence rows, served one BGC at a time (T350, decision 42; the pattern T352 reuses).

The dataset ``GET /api/results`` serves carries BGC Annotate's summaries and not their evidence rows: a BGC's own BGC-level
rows (``BgcAnnotationSummary.context_rows``) were 70 % of the NC_007199.1 dataset, and the rows of its genes would be
more. The web asks for the rows of the one BGC it shows, when it shows them, through an endpoint of this family:

- ``GET /api/results/annotation-context?sample=<sample>&bgc=<bgc id>`` (this module, ``bgc_context_rows``): the BGC's
  ``context_rows`` read from the sample's ``bgc_annotate/bgc_annotate.json``, as ``{"sample", "bgc_id", "count",
  "context_rows": {evidence id: row}, "source"}``. The rows are the report's own ``AnnotationEvidence`` records,
  validated, in the order and with the ids the report keeps (``BgcContextRows`` of ``consolidation/models.py``).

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

Card T352 adds ``GET /api/results/annotation-evidence`` (a BGC's genes' rows from ``bgc_annotate/evidence/``) as a second
entry of the registry.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path
from typing import Any

from ..consolidation.models import BgcAnnotationSummary, BgcContextRows
from ..step_reports import BGC_ANNOTATE_REPORT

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


def tree_file(sample_dir: Path, relative: Path, what: str) -> Path:
    """``sample_dir / relative`` when it is a file whose real path, links followed, is inside ``sample_dir``.

    ``AnnotationRowsRefused`` 404 when there is no such file (``what`` names it, and that the step has not run), 403 when
    the file is there and resolves outside the sample's results tree (or cannot be resolved: a link loop, a NUL byte).
    """
    path = sample_dir / relative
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


def bgc_context_rows(sample_dir: Path, bgc_id: str) -> dict[str, Any]:
    """The BGC-level evidence rows of ``bgc_id``, from the sample's BGC Annotate report (T350).

    Only the BGC's own summary is validated (against ``BgcAnnotationSummary``, whose check is that every row is the
    BGC's own BGC-level row under its evidence id), not the whole report: ``GET /api/results`` validated the whole report
    when it merged the summaries, and a request for one BGC should not pay for the other 65 of a genome.
    """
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
    entry = next((s for s in summaries if isinstance(s, dict) and s.get("bgc_id") == bgc_id), None)
    if entry is None:
        raise AnnotationRowsRefused(
            f"The BGC Annotate report of sample '{sample_dir.name}' has no summary for BGC '{bgc_id}': it was written for "
            "another BGC Mining result of the sample, or BGC Annotate has not summarised this cluster. Re-run BGC Annotate on this sample.",
            HTTPStatus.NOT_FOUND,
        )
    try:
        summary = BgcAnnotationSummary.model_validate(entry)
    except ValueError as err:  # pydantic's ValidationError
        raise AnnotationRowsRefused(
            f"The summary of BGC '{bgc_id}' in {report} breaks the BGC Annotate contract: {err}. Re-run BGC Annotate on this sample.",
            HTTPStatus.INTERNAL_SERVER_ERROR,
        ) from err
    body = BgcContextRows(
        sample=sample_dir.name,
        bgc_id=bgc_id,
        count=len(summary.context_rows),
        context_rows=summary.context_rows,
        source=BGC_ANNOTATE_REPORT.as_posix(),
    )
    return body.model_dump(mode="json")


#: Every endpoint of the family, by path. A card that adds one (T352: ``/api/results/annotation-evidence``) adds a row
#: here and a loader above; ``FunSuiteServerHandler._route_get`` serves each through ``_handle_annotation_rows``.
ANNOTATION_ROWS_ENDPOINTS: dict[str, AnnotationRowsLoader] = {
    "/api/results/annotation-context": bgc_context_rows,
}
