"""The features and rules document the web app shows at ``#/rules``.

``GET /api/docs/features-and-rules`` answers the text of ``docs/features_and_rules.md`` of the checkout this server runs from, so the
page always matches the code that made the results and works offline. It takes no parameter: the request never names a file, the one
path is built here from the package's own location, and the file must be a regular file whose real path (links followed) is inside the
checkout's ``docs/`` directory. An installation without the docs (an installed copy) answers 404 with one sentence.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

#: The endpoint. A fixed path with no query: nothing in a request selects the file.
RULES_DOCUMENT_ENDPOINT = "/api/docs/features-and-rules"

#: The one file served, relative to the documentation directory.
RULES_DOCUMENT_NAME = "features_and_rules.md"

#: The most bytes read. The document is about 150 KB; a file over the cap is refused, never served cut.
MAX_DOCUMENT_BYTES = 2 * 1024**2

#: The content type of the answer.
RULES_DOCUMENT_CONTENT_TYPE = "text/markdown; charset=utf-8"

#: What the page says when the document is not there (the web shows the server's own sentence).
RULES_DOCUMENT_MISSING = (
    f"The features and rules document (docs/{RULES_DOCUMENT_NAME}) is not part of this installation: "
    "this copy of FunSuite-BGC-NP has no docs directory. Read it in the project repository."
)


def package_docs_dir() -> Path:
    """``docs/`` of the checkout the package runs from (``<checkout>/src/funsuite_bgc_np/server/`` is three levels below it).

    Nothing needs the directory to exist: an installed copy has none. Like the web build the server serves
    (``web/dist`` beside it), it is found from this file's own location and never from a request.
    """
    return Path(__file__).resolve().parents[3] / "docs"


class RulesDocumentUnavailable(Exception):
    """The document cannot be served: ``status`` is the HTTP status (404 not there, 500 present but unusable) and the message says why."""

    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class RulesDocument:
    """The document's bytes, already checked to be UTF-8 text of at most :data:`MAX_DOCUMENT_BYTES`."""

    body: bytes


def read_rules_document(docs_dir: Path) -> RulesDocument:
    """The bytes of ``docs_dir / features_and_rules.md``.

    Raises :class:`RulesDocumentUnavailable`: 404 when the file is not there, is not a regular file, or resolves outside ``docs_dir`` (a link
    to elsewhere is not this installation's document); 500 when it is over :data:`MAX_DOCUMENT_BYTES` or is not UTF-8 text.
    """
    candidate = docs_dir / RULES_DOCUMENT_NAME
    try:
        real = candidate.resolve(strict=True)
        root = docs_dir.resolve(strict=True)
    except OSError as err:
        raise RulesDocumentUnavailable(RULES_DOCUMENT_MISSING, 404) from err
    if not real.is_file() or not real.is_relative_to(root):
        raise RulesDocumentUnavailable(RULES_DOCUMENT_MISSING, 404)
    try:
        with real.open("rb") as handle:
            body = handle.read(MAX_DOCUMENT_BYTES + 1)
    except OSError as err:
        raise RulesDocumentUnavailable(RULES_DOCUMENT_MISSING, 404) from err
    if len(body) > MAX_DOCUMENT_BYTES:
        raise RulesDocumentUnavailable(
            f"docs/{RULES_DOCUMENT_NAME} is larger than the {MAX_DOCUMENT_BYTES // 1024**2} MiB this server serves.", 500
        )
    try:
        body.decode("utf-8")
    except UnicodeDecodeError as err:
        raise RulesDocumentUnavailable(f"docs/{RULES_DOCUMENT_NAME} is not UTF-8 text: {err.reason} at byte {err.start}.", 500) from err
    return RulesDocument(body)
