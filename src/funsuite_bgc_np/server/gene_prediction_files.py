"""Gene Prediction's files, offered as downloads (T553): the annotated GenBank, the GFF3, the proteins, the rejected models and the report.

Gene Prediction (opt-in) writes ``<sample>/gene_prediction/<sample>.gbk``, ``<sample>.gff3``, ``<sample>.faa``, ``rejected_models.tsv`` and
``gene_prediction.json`` (``gene_prediction.outputs.output_files``, ``docs/gene_prediction.md`` §6). The web offers them through one endpoint,
``GET /api/results/gene-prediction-files`` (the pattern of BGC Annotate's ``annotation-exports``, T368):

- ``?sample=<sample>``: the listing as JSON (``GenePredictionFiles`` of ``consolidation/models.py``), read from the directory (a file is listed because it is
  there);
- ``?sample=<sample>&file=<role>``: that file as an attachment. ``<role>`` is one of :data:`FILE_ROLES`.

**What is served** is decided here and nowhere else. The sample is a directory directly under the results root (the handler); the file is *named by a role*,
never by a name from the request: the role is matched against the allow-list, the name is the one the step gives that role for the sample the report names
(``<sample id>.gbk`` ...), and the file is served only if it is a regular file whose real path, links followed, is inside ``gene_prediction/`` (the rule of
``annotation_exports.export_path``). A role out of the allow-list is a 400, a file that is not there a 404, one that resolves out of the directory a 403.
Nothing is written, no CORS header is sent, and the Host guard of ``_refuse_foreign_request`` applies like to every route.
"""

from __future__ import annotations

import json
from http import HTTPStatus
from pathlib import Path
from typing import Any

from ..consolidation.models import GenePredictionFile, GenePredictionFiles
from ..gene_prediction.outputs import output_files
from ..gene_prediction.runner import safe_file_name
from ..results_layout import locate
from ..step_reports import GENE_PREDICTION_DIR, GENE_PREDICTION_REPORT
from .annotation_rows import AnnotationRowsRefused

#: The files offered, by role: ``(kind in the words of the page, content type)``, in the order of the listing. The step writes more (the host-model files,
#: ``raw/``, ``candidates/``); the web offers the ones a person reads or loads, and the rest stay in the tree (and in the ZIP of the whole sample).
FILE_ROLES: dict[str, tuple[str, str]] = {
    "genbank": ("Annotated GenBank", "text/plain; charset=utf-8"),
    "gff3": ("GFF3", "text/plain; charset=utf-8"),
    "proteins": ("Protein FASTA", "text/plain; charset=utf-8"),
    "rejected": ("Rejected models", "text/tab-separated-values; charset=utf-8"),
    "report": ("Report (JSON)", "application/json; charset=utf-8"),
}


def gene_prediction_dir(sample_dir: Path) -> Path:
    """``<sample>/gene_prediction``."""
    return locate(sample_dir, GENE_PREDICTION_DIR)


def _inside(path: Path, directory: Path) -> bool:
    try:
        return path.resolve().is_relative_to(directory.resolve())
    except (OSError, RuntimeError, ValueError):  # RuntimeError: a link loop (Path.resolve up to 3.12); ValueError: NUL
        return False


def _sample_id(sample_dir: Path) -> str | None:
    """The sample id Gene Prediction's report names (the stem of its output files), or ``None`` when the report is missing, unreadable or names an id the step would
    not have written as a file name. Only the id is read, so the allow-list never takes a name from a file it has not matched."""
    report = locate(sample_dir, GENE_PREDICTION_REPORT)
    try:
        payload: Any = json.loads(report.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    sample_id = payload.get("sample_id") if isinstance(payload, dict) else None
    return sample_id if isinstance(sample_id, str) and sample_id and safe_file_name(sample_id) == sample_id else None


def _role_paths(sample_dir: Path) -> dict[str, Path]:
    sample_id = _sample_id(sample_dir)
    if sample_id is None:
        return {}
    return output_files(gene_prediction_dir(sample_dir), sample_id)


def file_path(sample_dir: Path, role: str) -> Path:
    """The file of ``role`` in the sample's ``gene_prediction/`` directory, or :class:`AnnotationRowsRefused`: 400 for a role the allow-list does not
    know, 404 when Gene Prediction has not run on the sample (or wrote no such file), 403 when the file resolves outside the directory."""
    if role not in FILE_ROLES:
        raise AnnotationRowsRefused(
            f"'{role}' is not a file Gene Prediction offers: ask for {', '.join(FILE_ROLES)} (the listing, without 'file', names the ones the sample has)",
            HTTPStatus.BAD_REQUEST,
        )
    directory = gene_prediction_dir(sample_dir)
    path = _role_paths(sample_dir).get(role)
    if path is None or not path.is_file():
        raise AnnotationRowsRefused(
            f"Sample '{sample_dir.name}' has no Gene Prediction {role} file ({GENE_PREDICTION_DIR.as_posix()}): Gene Prediction (opt-in) has not run on this sample, "
            "or its last run wrote no gene file",
            HTTPStatus.NOT_FOUND,
        )
    if not _inside(path, directory):
        raise AnnotationRowsRefused(
            f"The Gene Prediction {role} file of sample '{sample_dir.name}' is not served: it resolves outside {GENE_PREDICTION_DIR.as_posix()}, and the server follows "
            "no link out of it",
            HTTPStatus.FORBIDDEN,
        )
    return path


def content_type_of(role: str) -> str:
    return FILE_ROLES[role][1]


def list_files(sample_dir: Path) -> dict[str, Any]:
    """The listing of the sample's Gene Prediction files (see the module docstring); 404 when there is none."""
    directory = gene_prediction_dir(sample_dir)
    listed: list[GenePredictionFile] = []
    for role, path in _role_paths(sample_dir).items():
        if role in FILE_ROLES and path.is_file() and _inside(path, directory):
            listed.append(GenePredictionFile(role=role, name=path.name, kind=FILE_ROLES[role][0], size_bytes=path.stat().st_size))
    if not listed:
        raise AnnotationRowsRefused(
            f"Sample '{sample_dir.name}' has no Gene Prediction files ({GENE_PREDICTION_DIR.as_posix()}): Gene Prediction (opt-in) has not run on this sample, or its "
            "last run wrote no gene file",
            HTTPStatus.NOT_FOUND,
        )
    order = list(FILE_ROLES)
    listed.sort(key=lambda item: order.index(item.role))
    return GenePredictionFiles(sample=sample_dir.name, dir=GENE_PREDICTION_DIR.as_posix(), files=listed).model_dump(mode="json")
