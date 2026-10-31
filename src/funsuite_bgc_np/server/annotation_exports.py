"""BGC Annotate's exports, offered as downloads (T368, board decision 51).

BGC Annotate writes the summaries into the flat formats of the consolidation in ``bgc_annotate/exports/`` (T280, data
dictionary §8.K): ``fungi_bgc_annotated.tsv`` (the BGC table), ``fungi_bgc_annotated.gff3``, ``fungi_bgc_annotated_genes.tsv``,
``fungi_bgc_curated_compounds.tsv`` (T627) and ``clusters/<consolidated id>.gbk`` (one GenBank per BGC). ``consolidated/`` stays as BGC Mining wrote it (it is an input of
Chemical Structure and BGC Annotate), so these annotated copies ARE the TSV, GFF3 and GenBank that carry the summaries. The web
offers them through one endpoint, ``GET /api/results/annotation-exports``:

- ``?sample=<sample>``: the listing, as JSON (``AnnotationExports`` of ``consolidation/models.py``): ``{"sample", "dir",
  "files": [{"name", "kind", "size_bytes"}], "genbank": [{"name", "bgc_id", "size_bytes"}], "archive": "exports.zip"}``,
  from the directory itself (no file is parsed);
- ``?sample=<sample>&file=<name>``: that file as an attachment. ``<name>`` is one of the four flat files, a GenBank of the
  listing (``clusters/<id>.gbk``), or ``exports.zip``: the listed files in one archive (built from the listing, never by
  walking the directory, so a link inside it is no way to add another file).

**What is served** is decided here and nowhere else. The sample is a directory directly under the results root (the handler,
``FunSuiteServerHandler._handle_annotation_exports``); the file is named, never found: its name is matched against the
allow-list (``EXPORT_FLAT_FILES``, ``GENBANK_NAME``), joined to ``bgc_annotate/exports/`` and served only if it is a regular
file whose real path, links followed, is inside that directory (:func:`export_path`; the rule of
``annotation_rows.tree_file``, T248, one directory narrower). A file out of the allow-list is a 400, one that is not there a
404, one that resolves out of the directory a 403 that names why. Nothing is written, no CORS header is sent, and the Host
guard of ``_refuse_foreign_request`` applies like to every route.
"""

from __future__ import annotations

import os
import re
from http import HTTPStatus
from pathlib import Path
from typing import Any

from ..bgc_annotate.export import ANNOTATED_GENES_TSV, ANNOTATED_GFF3, ANNOTATED_TSV, CURATED_COMPOUNDS_TSV
from ..consolidation.genome_io import ANNOTATED_CLUSTERS_DIR
from ..consolidation.models import AnnotationExportFile, AnnotationExportGenbank, AnnotationExports
from ..results_layout import locate
from ..step_reports import BGC_ANNOTATE_EXPORTS_DIR
from .annotation_rows import AnnotationRowsRefused

#: The flat exports: file name -> (kind, content type). The kinds are what the page words ("BGC table", "GFF3", "gene table").
EXPORT_FLAT_FILES: dict[str, tuple[str, str]] = {
    ANNOTATED_TSV: ("bgc_table", "text/tab-separated-values; charset=utf-8"),
    ANNOTATED_GFF3: ("gff3", "text/plain; charset=utf-8"),
    ANNOTATED_GENES_TSV: ("gene_table", "text/tab-separated-values; charset=utf-8"),
    # the curated compounds of an S1-S3 match, one row per BGC, record and compound (T601; on the list since T627)
    CURATED_COMPOUNDS_TSV: ("compound_table", "text/tab-separated-values; charset=utf-8"),
}
#: The archive of the listed files: not a file of the tree, built when asked for.
EXPORTS_ARCHIVE = "exports.zip"
#: A per-BGC GenBank: ``clusters/<consolidated id>.gbk``. The id part is one plain component (no separator, no leading dot), at
#: most 200 characters: it is matched against the directory's own entries, never joined to a path before that.
GENBANK_NAME = re.compile(rf"^{re.escape(ANNOTATED_CLUSTERS_DIR)}/([A-Za-z0-9_][A-Za-z0-9_.+\-]{{0,199}})\.gbk$")
#: The type a GenBank is sent as.
GENBANK_CONTENT_TYPE = "text/plain; charset=utf-8"
ARCHIVE_CONTENT_TYPE = "application/zip"


def exports_dir(sample_dir: Path) -> Path:
    """``<sample>/bgc_annotate/exports``."""
    return locate(sample_dir, BGC_ANNOTATE_EXPORTS_DIR)


def _inside(path: Path, directory: Path) -> bool:
    try:
        return path.resolve().is_relative_to(directory.resolve())
    except (OSError, RuntimeError, ValueError):  # RuntimeError: a link loop (Path.resolve up to 3.12); ValueError: NUL
        return False


def export_path(sample_dir: Path, name: str) -> Path:
    """The file ``name`` of the sample's exports, or :class:`AnnotationRowsRefused`.

    ``name`` must be on the allow-list (400 otherwise: the four flat files and ``clusters/<id>.gbk``; the archive is
    :func:`export_archive_files`'s), the file must exist (404: BGC Annotate has not run on the sample, wrote no summary, or
    wrote no GenBank for this BGC) and be a regular file whose real path, links followed, is inside ``bgc_annotate/exports``
    (403: the server follows no link out of it).
    """
    if name not in EXPORT_FLAT_FILES and GENBANK_NAME.match(name) is None:
        raise AnnotationRowsRefused(
            f"'{name}' is not an export BGC Annotate writes: ask for {', '.join(EXPORT_FLAT_FILES)}, "
            f"{ANNOTATED_CLUSTERS_DIR}/<BGC id>.gbk or {EXPORTS_ARCHIVE} (the listing, without 'file', names them)",
            HTTPStatus.BAD_REQUEST,
        )
    directory = exports_dir(sample_dir)
    path = directory / name
    if not path.is_file():
        raise AnnotationRowsRefused(
            f"Sample '{sample_dir.name}' has no export '{name}' ({(BGC_ANNOTATE_EXPORTS_DIR / name).as_posix()}): "
            "BGC Annotate has not run on this sample, or its last run had no summary to export (the exports are removed then)",
            HTTPStatus.NOT_FOUND,
        )
    if not _inside(path, directory):
        raise AnnotationRowsRefused(
            f"The export '{name}' of sample '{sample_dir.name}' is not served: it resolves outside "
            f"{BGC_ANNOTATE_EXPORTS_DIR.as_posix()}, and the server follows no link out of it",
            HTTPStatus.FORBIDDEN,
        )
    return path


def content_type_of(name: str) -> str:
    """The type ``export_path``'s ``name`` is sent as."""
    return EXPORT_FLAT_FILES[name][1] if name in EXPORT_FLAT_FILES else GENBANK_CONTENT_TYPE


def _listed(sample_dir: Path) -> tuple[list[tuple[str, str, Path]], list[tuple[str, str, Path]]]:
    """``(flat, genbank)``: ``(name, kind or BGC id, path)`` of each allow-listed file the exports directory holds, in
    a fixed order (the flat files as ``EXPORT_FLAT_FILES`` has them, the GenBanks sorted by name). A name the allow-list
    does not know is not listed, and neither is a link that leaves the directory."""
    directory = exports_dir(sample_dir)
    flat: list[tuple[str, str, Path]] = []
    for name, (kind, _) in EXPORT_FLAT_FILES.items():
        path = directory / name
        if path.is_file() and _inside(path, directory):
            flat.append((name, kind, path))
    genbank: list[tuple[str, str, Path]] = []
    clusters = directory / ANNOTATED_CLUSTERS_DIR
    if clusters.is_dir() and _inside(clusters, directory):
        with os.scandir(clusters) as entries:
            for entry in sorted(entries, key=lambda e: e.name):
                relative = f"{ANNOTATED_CLUSTERS_DIR}/{entry.name}"
                match = GENBANK_NAME.match(relative)
                path = clusters / entry.name
                if match and path.is_file() and _inside(path, directory):
                    genbank.append((relative, match.group(1), path))
    return flat, genbank


def export_archive_files(sample_dir: Path) -> list[tuple[str, Path]]:
    """``(name in the archive, path)`` of every listed file: what ``exports.zip`` holds. ``AnnotationRowsRefused`` 404 when
    there is none."""
    flat, genbank = _listed(sample_dir)
    files = [(name, path) for name, _, path in [*flat, *genbank]]
    if not files:
        raise AnnotationRowsRefused(
            f"Sample '{sample_dir.name}' has no exports ({BGC_ANNOTATE_EXPORTS_DIR.as_posix()}): BGC Annotate has not run on "
            "this sample, or its last run had no summary to export (the exports are removed then)",
            HTTPStatus.NOT_FOUND,
        )
    return files


def list_exports(sample_dir: Path) -> dict[str, Any]:
    """The listing of the sample's exports (see the module docstring); 404 when there are none."""
    export_archive_files(sample_dir)  # the 404 when nothing is there
    flat, genbank = _listed(sample_dir)
    return AnnotationExports(
        sample=sample_dir.name,
        dir=BGC_ANNOTATE_EXPORTS_DIR.as_posix(),
        files=[AnnotationExportFile(name=name, kind=kind, size_bytes=path.stat().st_size) for name, kind, path in flat],
        genbank=[AnnotationExportGenbank(name=name, bgc_id=bgc_id, size_bytes=path.stat().st_size) for name, bgc_id, path in genbank],
        archive=EXPORTS_ARCHIVE,
    ).model_dump(mode="json")
