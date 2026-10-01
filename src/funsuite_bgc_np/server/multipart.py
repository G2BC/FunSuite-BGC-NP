"""A streaming reader for ``multipart/form-data`` request bodies, standard library only (T123).

``email.parser`` (what the server used before) builds the whole body in memory, twice: it needs the
bytes of the request and makes its own copy of every part. This module reads the body in bounded
chunks and writes each file part straight to a file, so the memory an upload takes does not depend
on its size. ``cgi``, the old standard-library reader, is deprecated and gone in Python 3.13, and
the server has no web framework (CLAUDE.md), so the framing of RFC 7578 and RFC 2046 section 5.1
is read here:

- the body is a sequence of parts, each opened by a delimiter line ``--<boundary>`` that follows a
  line break (the break belongs to the delimiter, not to the part before it), and closed by
  ``--<boundary>--``; what precedes the first delimiter (the preamble) and follows the closing one
  (the epilogue) is ignored;
- a delimiter may be followed by blanks (transport padding) before its line break;
- a part is a header block, an empty line and the content. Line breaks are CRLF as the RFCs say;
  a bare LF or CR is read as one too, as the parser this replaces did, so a hand-written body
  keeps working.

The part headers go through ``email.parser`` (``get_filename()`` of the default policy, as before),
so the file names a client sends (quoted, escaped, RFC 2231) are read exactly as they were.
``Content-Transfer-Encoding`` is not applied (RFC 7578 section 4.7 forbids it): a file part that
declares an encoding other than the identity ones is refused, never stored encoded.

:class:`MultipartParser` is a push parser (feed it any slice of the body, even one byte); it never
keeps more than the part headers and a few bytes of the boundary in memory. :func:`receive_files`
drives it from a request body and returns the file parts as files on disk.
"""

from __future__ import annotations

import codecs
import email.policy
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from email.message import Message
from email.parser import BytesHeaderParser
from pathlib import Path
from typing import BinaryIO

#: How much of the request body one read takes, hence the most the server holds of an upload.
CHUNK_SIZE = 1024 * 1024
#: The most one part's header block may hold (``Content-Disposition`` and the like are a few hundred bytes).
MAX_PART_HEADER_BYTES = 64 * 1024
#: Blanks accepted between a delimiter and its line break (RFC 2046 "transport padding").
MAX_TRANSPORT_PADDING = 64
#: A header value that names an identity encoding: the bytes are the file as it is.
IDENTITY_ENCODINGS = frozenset({"", "7bit", "8bit", "binary"})

_ANY_BREAK = re.compile(rb"[\r\n]")


class MultipartError(ValueError):
    """The request body is not well-formed ``multipart/form-data``, or it ended early (a 400)."""


class UploadRefused(Exception):
    """A part the server will not take, with the status and message its client is answered with."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


@dataclass(frozen=True)
class PartStart:
    """A part opened: its parsed headers, and the ones the server reads."""

    headers: Message
    filename: str | None
    transfer_encoding: str


@dataclass(frozen=True)
class PartData:
    data: bytes


@dataclass(frozen=True)
class PartEnd:
    pass


Event = PartStart | PartData | PartEnd

_BODY, _HEADERS, _DONE = "body", "headers", "done"


def boundary_of(content_type: str) -> bytes:
    """The boundary of a ``multipart/*`` ``Content-Type``, read as ``email.parser`` reads it."""
    parsed = BytesHeaderParser(policy=email.policy.default).parsebytes(
        b"Content-Type: " + content_type.encode("utf-8") + b"\r\n\r\n"
    )
    boundary = parsed.get_boundary()
    if not boundary:
        raise MultipartError("the Content-Type has no boundary parameter (multipart/form-data; boundary=...)")
    return boundary.encode("utf-8", "surrogateescape")


class MultipartParser:
    """Incremental ``multipart/form-data`` parser. ``feed(data)`` returns the events of that slice;
    ``finish()`` raises :class:`MultipartError` unless the closing delimiter was seen.

    The state is a buffer of at most the part headers plus the length of a delimiter: bytes that
    cannot belong to a delimiter are handed out as :class:`PartData` at once. ``max_parts`` bounds
    the number of parts (:class:`MultipartError` beyond it).
    """

    def __init__(
        self,
        boundary: bytes,
        *,
        max_parts: int | None = None,
        max_header_bytes: int = MAX_PART_HEADER_BYTES,
    ) -> None:
        if not boundary:
            raise MultipartError("the multipart boundary is empty")
        self._dash_boundary = b"--" + boundary
        self._candidates = tuple(eol + self._dash_boundary for eol in (b"\r\n", b"\n", b"\r"))
        self._max_parts = max_parts
        self._max_header_bytes = max_header_bytes
        # The first delimiter has no line break before it unless the body has a preamble: a break
        # in front lets one search find it either way. The preamble is the content of a pseudo part
        # that is never reported.
        self._buf = bytearray(b"\r\n")
        self._state = _BODY
        self._in_part = False
        self._parts = 0
        self._delimiters = 0

    @property
    def done(self) -> bool:
        return self._state == _DONE

    def feed(self, data: bytes) -> list[Event]:
        events: list[Event] = []
        if self._state == _DONE or not data:
            return events
        self._buf += data
        while self._state != _DONE:
            progressed = self._step_body(events) if self._state == _BODY else self._step_headers(events)
            if not progressed:
                break
        if self._state == _DONE:
            self._buf.clear()  # the epilogue
        return events

    def finish(self) -> None:
        if self._state == _DONE:
            return
        if self._delimiters == 0:
            raise MultipartError(
                f"the body holds no multipart boundary ('{self._dash_boundary.decode('utf-8', 'replace')}')"
            )
        raise MultipartError(
            "the body ends without the closing boundary "
            f"('{self._dash_boundary.decode('utf-8', 'replace')}--'): the request was cut short"
        )

    # -- body of a part (or the preamble) -----------------------------------------------------
    def _emit(self, chunk: bytes | bytearray, events: list[Event]) -> None:
        if self._in_part and chunk:
            events.append(PartData(bytes(chunk)))

    def _after_boundary(self, after: int) -> tuple[str, int]:
        """What follows ``--<boundary>`` at ``after`` in the buffer: ``("close", end)`` for ``--``,
        ``("part", end)`` for blanks and a line break (``end`` is past the break), ``("more", 0)``
        when more bytes are needed to tell, ``("none", 0)`` when it is not a delimiter."""
        rest = bytes(self._buf[after : after + MAX_TRANSPORT_PADDING + 3])
        if rest[:2] == b"--":
            return "close", after + 2
        if rest == b"-":
            return "more", 0
        pad = len(rest) - len(rest.lstrip(b" \t"))
        if pad > MAX_TRANSPORT_PADDING:
            return "none", 0
        if pad == len(rest):
            return "more", 0
        if rest[pad : pad + 2] == b"\r\n":
            return "part", after + pad + 2
        if rest[pad : pad + 1] == b"\n":
            return "part", after + pad + 1
        if rest[pad : pad + 1] == b"\r":
            # a CR at the very end may be the first half of CRLF
            return ("more", 0) if pad + 1 == len(rest) else ("part", after + pad + 1)
        return "none", 0

    def _holdback(self) -> int:
        """How many bytes at the end of the buffer might still become the start of a delimiter."""
        buf = self._buf
        longest = len(self._candidates[0])
        for keep in range(min(len(buf), longest - 1), 0, -1):
            tail = bytes(buf[-keep:])
            if any(candidate.startswith(tail) for candidate in self._candidates):
                return keep
        return 0

    def _step_body(self, events: list[Event]) -> bool:
        """Hand out the content that cannot be part of a delimiter; ``True`` when a delimiter was
        consumed (the state changed), ``False`` when more data is needed."""
        buf = self._buf
        search_from = 0
        while True:
            at = buf.find(self._dash_boundary, search_from)
            if at < 0:
                cut = len(buf) - self._holdback()
                self._emit(buf[:cut], events)
                del buf[:cut]
                return False
            if at >= 2 and buf[at - 2 : at] == b"\r\n":
                start = at - 2
            elif at >= 1 and buf[at - 1] in b"\r\n":
                start = at - 1
            else:  # `--<boundary>` inside a line: content
                search_from = at + 1
                continue
            kind, end = self._after_boundary(at + len(self._dash_boundary))
            if kind == "none":
                search_from = at + 1
                continue
            self._emit(buf[:start], events)
            if kind == "more":
                del buf[:start]
                return False
            del buf[:end]
            self._delimiters += 1
            if self._in_part:
                events.append(PartEnd())
                self._in_part = False
            self._state = _DONE if kind == "close" else _HEADERS
            return True

    # -- header block of a part -----------------------------------------------------------------
    def _step_headers(self, events: list[Event]) -> bool:
        """Read the header block up to the first empty line, then open the part."""
        buf = self._buf
        pos = 0  # the start of the line being looked at
        while True:
            found = _ANY_BREAK.search(buf, pos)
            if found is None or (buf[found.start()] == 13 and found.start() + 1 == len(buf)):
                # no line end yet, or a CR that may be the first half of CRLF: wait for more
                if len(buf) > self._max_header_bytes:
                    raise self._headers_too_long()
                return False
            at = found.start()
            eol = 2 if buf[at] == 13 and buf[at + 1] == 10 else 1
            if at == pos:  # the empty line: the headers are done
                break
            pos = at + eol
            if pos > self._max_header_bytes:
                raise self._headers_too_long()
        block = bytes(buf[:pos])
        del buf[: at + eol]
        headers = BytesHeaderParser(policy=email.policy.default).parsebytes(block + b"\r\n")
        self._parts += 1
        if self._max_parts is not None and self._parts > self._max_parts:
            raise MultipartError(f"the request holds more than {self._max_parts} parts")
        encoding = str(headers.get("Content-Transfer-Encoding", "")).strip().lower()
        events.append(PartStart(headers, headers.get_filename(), encoding))
        self._in_part = True
        self._state = _BODY
        return True

    def _headers_too_long(self) -> MultipartError:
        return MultipartError(f"a part's headers are longer than {self._max_header_bytes // 1024} KiB")


class BodyReader:
    """The first ``length`` bytes of a request body, read in chunks of at most ``chunk_size``. An
    early end of the stream (the client closed the connection) is not an error here: ``read()``
    returns ``b""`` and ``remaining`` says how much never arrived."""

    def __init__(self, stream: BinaryIO, length: int, chunk_size: int = CHUNK_SIZE) -> None:
        self._stream = stream
        self.length = length
        self.remaining = length
        self._chunk_size = chunk_size

    def read(self) -> bytes:
        if self.remaining <= 0:
            return b""
        data = self._stream.read(min(self._chunk_size, self.remaining))
        self.remaining -= len(data)
        return data

    def drain(self) -> None:
        """Read and drop what is left, so a client that is still sending gets its answer."""
        try:
            while self.read():
                pass
        except OSError:
            pass  # a stalled or closed client: the answer goes out anyway


@dataclass(frozen=True)
class ReceivedFile:
    """A file part, stored: the name the client gave it, where its bytes are, and their count."""

    filename: str
    path: Path
    size: int


class _FileParts:
    """Writes the file parts of a body to ``incoming``, one open file at a time."""

    def __init__(
        self,
        incoming: Path,
        check_file: Callable[[str], None],
        max_part_bytes: int,
        too_large: Callable[[str, int], str],
    ) -> None:
        self.files: list[ReceivedFile] = []
        self._incoming = incoming
        self._check_file = check_file
        self._max_part_bytes = max_part_bytes
        self._too_large = too_large
        self._name: str | None = None
        self._encoding = ""
        self._sink: BinaryIO | None = None
        self._path: Path | None = None
        self._size = 0

    def handle(self, event: Event) -> None:
        if isinstance(event, PartStart):
            self.end_part()
            self._name, self._encoding = event.filename or None, event.transfer_encoding
        elif isinstance(event, PartData):
            if self._name is not None:
                self._write(event.data)
        else:
            self.end_part()

    def _write(self, data: bytes) -> None:
        name = self._name
        if self._sink is None:  # the first byte of a file part: it is checked before it is kept
            assert name is not None
            self._check_file(name)
            if self._encoding not in IDENTITY_ENCODINGS:
                raise UploadRefused(
                    f"File '{name}' is sent with Content-Transfer-Encoding '{self._encoding}', which this server "
                    "does not decode (RFC 7578 section 4.7 forbids it): send the file's bytes as they are"
                )
            self._path = self._incoming / f"{len(self.files) + 1}.part"
            self._sink = self._path.open("xb")
        self._size += len(data)
        if self._size > self._max_part_bytes:
            raise UploadRefused(self._too_large(name or "", self._max_part_bytes), status=413)
        self._sink.write(data)

    def end_part(self) -> None:
        if self._sink is not None:
            self._sink.close()
            assert self._path is not None and self._name is not None
            self.files.append(ReceivedFile(self._name, self._path, self._size))
        self._name, self._sink, self._path, self._size = None, None, None, 0

    def abort(self) -> None:
        if self._sink is not None:
            self._sink.close()
            self._sink = None


def receive_files(
    body: BodyReader,
    boundary: bytes,
    incoming: Path,
    *,
    check_file: Callable[[str], None],
    max_part_bytes: int,
    max_parts: int,
    too_large: Callable[[str, int], str],
) -> list[ReceivedFile]:
    """Write every non-empty file part of ``body`` to ``incoming`` and return them in order.

    A part is a file when it has a file name; the others (form fields) are read and dropped, and
    so is a file part with no content. ``check_file(filename)`` runs when the first byte of a
    file part arrives, before anything of it is stored, and raises :class:`UploadRefused` for a
    part the server will not take. A part over ``max_part_bytes`` raises it with status 413
    (``too_large(filename, limit)`` is the message). :class:`MultipartError` is raised for a body
    that is not multipart, has more than ``max_parts`` parts, or ended before its closing
    boundary. Whatever was stored stays in ``incoming`` for the caller to remove.
    """
    parser = MultipartParser(boundary, max_parts=max_parts)
    parts = _FileParts(incoming, check_file, max_part_bytes, too_large)
    try:
        while chunk := body.read():
            for event in parser.feed(chunk):
                parts.handle(event)
        if body.remaining:
            raise MultipartError(
                f"the request was cut short: {body.length - body.remaining} of {body.length} bytes arrived "
                "before the connection closed"
            )
        parser.finish()
    finally:
        parts.abort()
    return parts.files


def iter_text_lines(path: Path, *, max_line_chars: int, chunk_size: int = CHUNK_SIZE) -> Iterator[str]:
    """The lines of a UTF-8 file (undecodable bytes replaced) exactly as
    ``path.read_bytes().decode("utf-8", errors="replace").splitlines()`` gives them, one chunk at
    a time. A line over ``max_line_chars`` raises ``ValueError("line N ...")``."""
    boundaries = "\n\r\x0b\x0c\x1c\x1d\x1e\x85  "
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    carry = ""
    number = 0
    with path.open("rb") as handle:
        while True:
            raw = handle.read(chunk_size)
            text = carry + decoder.decode(raw, final=not raw)
            lines = text.splitlines()
            carry = ""
            if raw and text:
                if text[-1] not in boundaries:
                    carry = lines.pop()  # the last line may go on in the next chunk
                elif text[-1] == "\r":
                    carry = lines.pop() + "\r"  # and a CR may be the first half of CRLF
            if len(carry) > max_line_chars:
                raise ValueError(f"line {number + len(lines) + 1} is longer than {max_line_chars:,} characters")
            for line in lines:
                number += 1
                yield line
            if not raw:
                return
