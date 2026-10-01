"""The streaming multipart reader of the web server (T123): framing, chunk edges, limits, memory."""

from __future__ import annotations

import email.policy
import io
import random
import tracemalloc
from email.parser import BytesFeedParser
from pathlib import Path

import pytest

from funsuite_bgc_np.server import multipart as mp
from funsuite_bgc_np.server.multipart import (
    BodyReader,
    MultipartError,
    MultipartParser,
    PartData,
    PartEnd,
    PartStart,
    UploadRefused,
    boundary_of,
    iter_text_lines,
    receive_files,
)

B = "XBOUND"


def body_of(parts, boundary: str = B, eol: bytes = b"\r\n") -> bytes:
    """``parts``: ``(filename or None, content)``; a ``None`` filename is a plain form field."""
    out = b""
    for index, (filename, content) in enumerate(parts):
        disposition = f'form-data; name="f{index}"' + (f'; filename="{filename}"' if filename is not None else "")
        out += b"--" + boundary.encode() + eol + b"Content-Disposition: " + disposition.encode() + eol + eol
        out += content + eol
    return out + b"--" + boundary.encode() + b"--" + eol


def feed_all(body: bytes, chunk: int, boundary: str = B, **kw) -> list[tuple[str | None, bytes]]:
    """``(filename, content)`` of every part of ``body``, fed ``chunk`` bytes at a time."""
    parser = MultipartParser(boundary.encode(), **kw)
    parts: list[tuple[str | None, bytearray]] = []
    for at in range(0, len(body), chunk):
        for event in parser.feed(body[at : at + chunk]):
            if isinstance(event, PartStart):
                parts.append((event.filename, bytearray()))
            elif isinstance(event, PartData):
                parts[-1][1].extend(event.data)
    parser.finish()
    return [(name, bytes(data)) for name, data in parts]


def oracle(body: bytes, boundary: str = B) -> list[tuple[str, bytes]]:
    """The files the parser this module replaced (``email``, whole body in memory) found."""
    parser = BytesFeedParser(policy=email.policy.default)
    parser.feed(f"Content-Type: multipart/form-data; boundary={boundary}\r\nMIME-Version: 1.0\r\n\r\n".encode())
    parser.feed(body)
    found = []
    for part in parser.close().iter_parts():
        payload = part.get_payload(decode=True)
        if part.get_filename() and payload:
            found.append((part.get_filename(), payload))
    return found


class Stream(io.RawIOBase):
    """A request body produced on demand: ``read(n)`` never needs the whole body in memory."""

    def __init__(self, pieces):
        self._pieces = iter(pieces)
        self._left = b""

    def readable(self) -> bool:
        return True

    def read(self, size: int = -1) -> bytes:
        while len(self._left) < size:
            more = next(self._pieces, None)
            if more is None:
                break
            self._left += more
        out, self._left = self._left[:size], self._left[size:]
        return out


class TestBoundary:
    def test_boundary_of_content_types(self):
        assert boundary_of("multipart/form-data; boundary=XBOUND") == b"XBOUND"
        assert boundary_of('multipart/form-data; boundary="a b:c"') == b"a b:c"
        assert boundary_of("multipart/form-data; boundary=----WebKitFormBoundaryAbC123") == b"----WebKitFormBoundaryAbC123"
        for content_type in ("multipart/form-data", "multipart/form-data; charset=utf-8"):
            with pytest.raises(MultipartError, match="no boundary"):
                boundary_of(content_type)

    def test_an_empty_boundary_is_refused(self):
        with pytest.raises(MultipartError):
            MultipartParser(b"")


class TestFraming:
    FILES = [("a.gbk", b"LOCUS       a\n//\n"), ("b.fasta", b">c\nACGT\n"), (None, b"field value")]

    @pytest.mark.parametrize("chunk", [1, 2, 3, 5, 7, 13, 64, 10_000])
    def test_two_files_and_a_field_at_any_chunk_size(self, chunk):
        assert feed_all(body_of(self.FILES), chunk) == self.FILES

    def test_the_boundary_split_at_every_offset(self):
        body = body_of(self.FILES)
        for cut in range(1, len(body)):
            parser = MultipartParser(B.encode())
            collected: list[bytes] = []
            for piece in (body[:cut], body[cut:]):
                collected += [e.data for e in parser.feed(piece) if isinstance(e, PartData)]
            parser.finish()
            assert b"".join(collected) == b"".join(content for _, content in self.FILES), cut

    def test_content_that_holds_the_boundary_prefix(self):
        tricky = (
            b"line1\r\n--XBOUN\r\nline2\r\n--XBOUNDX trailing\r\n--XBOUND-\r\nline3\r\n-- XBOUND\r\n"
            b"--XBOUND inside a line\r\nend\r\n--XBOUN"
        )
        for chunk in (1, 2, 5, 11, 4096):
            assert feed_all(body_of([("t.fasta", tricky)]), chunk) == [("t.fasta", tricky)], chunk

    def test_crlf_in_content_is_kept_byte_for_byte(self):
        for content in (
            b"",
            b"\r\n",
            b"\r\n\r\n",
            b"a\r\n",
            b"\n",
            b"\r",
            b"a\rb\nc\r\nd",
            b"\x00\x01\xff\xfe",
            b"--",
            b"\r\n--",
            b"x" * 5000,
        ):
            for chunk in (1, 3, 100):
                assert feed_all(body_of([("f.bin", content)]), chunk) == [("f.bin", content)], (content, chunk)

    def test_a_bare_lf_body_is_read_like_a_crlf_one(self):
        parts = [("lf.fasta", b">c\nACGT\n"), (None, b"v")]
        for chunk in (1, 4, 1000):
            assert feed_all(body_of(parts, eol=b"\n"), chunk) == parts

    def test_preamble_epilogue_and_transport_padding_are_ignored(self):
        parts = [("pre.fasta", b">c\nACGT\n")]
        body = b"preamble text\r\nmore\r\n" + body_of(parts) + b"epilogue\r\nmore\r\n"
        for chunk in (1, 6, 1000):
            assert feed_all(body, chunk) == parts
        padded = b"--XBOUND  \t\r\n" + b'Content-Disposition: form-data; name="f"; filename="p.fa"\r\n\r\n>c\r\n--XBOUND--  \r\n'
        assert feed_all(padded, 1) == [("p.fa", b">c")]

    def test_a_part_without_headers_and_one_without_content(self):
        body = b"--XBOUND\r\n\r\nnoheaders\r\n" + body_of([("e.gbk", b"")])
        assert feed_all(body, 1) == [(None, b"noheaders"), ("e.gbk", b"")]

    def test_file_names_are_read_as_email_reads_them(self):
        def name_of(disposition: str) -> str | None:
            body = (
                b"--XBOUND\r\nContent-Disposition: " + disposition.encode("utf-8") + b"\r\n\r\nx\r\n--XBOUND--\r\n"
            )
            return feed_all(body, 3)[0][0]

        assert name_of('form-data; name="f"; filename="génome.gbk"') == "génome.gbk"
        assert name_of("form-data; name=\"f\"; filename*=UTF-8''g%C3%A9nome.gbk") == "génome.gbk"
        assert name_of('form-data; name="f"; filename="a\\"b.gbk"') == 'a"b.gbk'
        assert name_of("form-data; name=f; filename=plain.gbk") == "plain.gbk"
        assert name_of('form-data; name="f"; filename=""') in ("", None)

    @pytest.mark.parametrize("seed", range(40))
    def test_the_files_are_those_the_replaced_parser_found(self, seed):
        rng = random.Random(seed)
        pieces = [b"A", b"C", b"G", b"T", b"\n", b"\r\n", b"\r", b"-", b"--", b" ", b"\r\n--XBOUN", b"\n--X", b"XBOUND"]
        parts = []
        for index in range(rng.randint(1, 4)):
            content = b"".join(rng.choice(pieces) for _ in range(rng.randint(1, 60)))
            while b"--XBOUND" in content:  # never a real delimiter in the content
                content = content.replace(b"--XBOUND", b"--XBOUN_")
            parts.append((f"f{index}.fasta", content))
        body = body_of(parts)
        expected = oracle(body)
        got = [(name, content) for name, content in feed_all(body, rng.choice([1, 2, 7, 4096])) if content]
        assert got == expected
        assert got == [(name, content) for name, content in parts if content]


class TestMalformed:
    BODY = body_of([("a.gbk", b"LOCUS a\n//\n" * 20)])

    def test_a_body_cut_anywhere_before_the_closing_boundary_is_refused(self):
        closing_starts = self.BODY.rindex(b"\r\n--XBOUND--")
        for cut in range(0, closing_starts + len(b"\r\n--XBOUND-")):
            parser = MultipartParser(B.encode())
            parser.feed(self.BODY[:cut])
            with pytest.raises(MultipartError):
                parser.finish()
        parser = MultipartParser(B.encode())
        parser.feed(self.BODY)
        parser.finish()  # whole body: fine
        assert parser.done

    def test_a_body_that_is_not_multipart_names_the_boundary(self):
        parser = MultipartParser(B.encode())
        parser.feed(b"this is not multipart\r\nat all\r\n")
        with pytest.raises(MultipartError, match="no multipart boundary"):
            parser.finish()

    def test_headers_over_the_bound_and_too_many_parts(self):
        parser = MultipartParser(B.encode(), max_header_bytes=64)
        with pytest.raises(MultipartError, match="headers are longer"):
            parser.feed(b"--XBOUND\r\n" + b"X-Long: " + b"a" * 200 + b"\r\n\r\n")
        with pytest.raises(MultipartError, match="headers are longer"):
            MultipartParser(B.encode(), max_header_bytes=64).feed(b"--XBOUND\r\n" + b"X-Long: " + b"a" * 200)
        with pytest.raises(MultipartError, match="more than 2 parts"):
            feed_all(body_of([("a.fa", b"x"), ("b.fa", b"x"), ("c.fa", b"x")]), 5, max_parts=2)
        assert len(feed_all(body_of([("a.fa", b"x"), ("b.fa", b"x")]), 5, max_parts=2)) == 2

    def test_nothing_is_read_after_the_closing_boundary(self):
        parser = MultipartParser(B.encode())
        events = parser.feed(body_of([("a.fa", b"x")]) + b"--XBOUND\r\nContent-Disposition: form-data; filename=late.fa\r\n\r\nz")
        assert [e for e in events if isinstance(e, PartStart)][0].filename == "a.fa"
        assert len([e for e in events if isinstance(e, PartStart)]) == 1
        assert parser.feed(b"more") == []


class TestReceiveFiles:
    @staticmethod
    def receive(tmp_path: Path, body: bytes, *, chunk: int = 7, check=lambda name: None, cap: int = 10**9, parts: int = 100):
        reader = BodyReader(io.BytesIO(body), len(body), chunk_size=chunk)
        return reader, receive_files(
            reader,
            B.encode(),
            tmp_path,
            check_file=check,
            max_part_bytes=cap,
            max_parts=parts,
            too_large=lambda name, limit: f"{name} over {limit}",
        )

    def test_files_are_written_to_disk_in_order_and_fields_are_dropped(self, tmp_path):
        body = body_of([("a.gbk", b"AAA"), (None, b"field"), ("b.fa", b">c\nACGT\n"), ("", b"nofile"), ("e.fa", b"")])
        _, files = self.receive(tmp_path, body)
        assert [(f.filename, f.size, f.path.read_bytes()) for f in files] == [
            ("a.gbk", 3, b"AAA"),
            ("b.fa", 8, b">c\nACGT\n"),
        ]
        assert sorted(p.name for p in tmp_path.iterdir()) == ["1.part", "2.part"]

    def test_the_check_runs_on_the_first_byte_of_a_file_never_on_an_empty_one(self, tmp_path):
        seen = []
        self.receive(tmp_path, body_of([("empty.exe", b""), ("a.gbk", b"x")]), check=seen.append)
        assert seen == ["a.gbk"]

    def test_a_refused_file_stops_the_reading_and_nothing_of_it_is_kept(self, tmp_path):
        def refuse_exe(name):
            if name.endswith(".exe"):
                raise UploadRefused(f"no {name}")

        body = body_of([("a.gbk", b"x" * 100), ("b.exe", b"y" * 100)])
        with pytest.raises(UploadRefused, match="no b.exe"):
            self.receive(tmp_path, body, check=refuse_exe)
        assert [p.name for p in tmp_path.iterdir()] == ["1.part"]  # a.gbk only; b.exe never opened a file

    def test_a_part_over_the_cap_is_refused_mid_stream(self, tmp_path):
        body = body_of([("a.gbk", b"A" * 5000)])
        reader = BodyReader(io.BytesIO(body), len(body), chunk_size=1000)
        with pytest.raises(UploadRefused) as err:
            receive_files(
                reader, B.encode(), tmp_path, check_file=lambda n: None, max_part_bytes=2500, max_parts=10,
                too_large=lambda name, limit: f"{name} over {limit}",
            )
        assert err.value.status == 413 and "a.gbk over 2500" in err.value.message
        assert reader.remaining > 0  # it stopped reading
        assert (tmp_path / "1.part").stat().st_size <= 3000  # never past the cap by more than a chunk
        reader.drain()
        assert reader.remaining == 0

    def test_a_body_cut_short_is_refused_and_says_how_much_arrived(self, tmp_path):
        body = body_of([("a.gbk", b"A" * 5000)])
        reader = BodyReader(io.BytesIO(body[:3000]), len(body), chunk_size=1000)
        with pytest.raises(MultipartError, match=r"3000 of \d+ bytes arrived"):
            receive_files(
                reader, B.encode(), tmp_path, check_file=lambda n: None, max_part_bytes=10**9, max_parts=10,
                too_large=lambda name, limit: "",
            )

    def test_missing_closing_boundary_with_every_byte_sent(self, tmp_path):
        body = body_of([("a.gbk", b"A" * 50)])[: -len(b"--XBOUND--\r\n")]
        with pytest.raises(MultipartError, match="closing boundary"):
            self.receive(tmp_path, body)

    def test_a_content_transfer_encoding_that_is_not_the_identity_is_refused(self, tmp_path):
        def with_encoding(encoding: str) -> bytes:
            return (
                b"--XBOUND\r\nContent-Disposition: form-data; name=f; filename=a.fa\r\n"
                b"Content-Transfer-Encoding: " + encoding.encode() + b"\r\n\r\nACGT\r\n--XBOUND--\r\n"
            )

        for encoding in ("base64", "quoted-printable", "x-uuencode"):
            with pytest.raises(UploadRefused, match=encoding):
                self.receive(tmp_path, with_encoding(encoding))
        for encoding in ("binary", "7bit", "8bit", "BINARY"):
            _, files = self.receive(tmp_path, with_encoding(encoding))
            assert files[0].path.read_bytes() == b"ACGT"
            files[0].path.unlink()

    def test_drain_reads_what_is_left_and_survives_a_dead_stream(self):
        reader = BodyReader(io.BytesIO(b"x" * 10_000), 10_000, chunk_size=777)
        reader.read()
        reader.drain()
        assert reader.remaining == 0

        class Broken(io.RawIOBase):
            def read(self, size=-1):
                raise TimeoutError("timed out")

        BodyReader(Broken(), 10).drain()  # no exception

    def test_an_upload_does_not_grow_the_memory_of_the_process(self, tmp_path):
        """200 MB through the reader holds a small constant (the figure is in the card's commit
        message); a body 10x smaller holds the same."""
        mib = 1024 * 1024
        head = b'--XBOUND\r\nContent-Disposition: form-data; name="file"; filename="big.fasta"\r\n\r\n'
        tail = b"\r\n--XBOUND--\r\n"

        def peak(megabytes: int) -> int:
            block = (b">c1\n" + b"ACGT" * 262_143 + b"\n")[: mib]  # 1 MiB of FASTA-like text, no delimiter
            pieces = [head] + [block] * megabytes + [tail]
            length = len(head) + len(block) * megabytes + len(tail)
            out = tmp_path / f"peak{megabytes}"
            out.mkdir()
            tracemalloc.start()
            try:
                reader = BodyReader(Stream(pieces), length)
                files = receive_files(
                    reader, B.encode(), out, check_file=lambda n: None, max_part_bytes=10**12, max_parts=10,
                    too_large=lambda n, limit: "",
                )
                _, high = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()
            assert files[0].size == len(block) * megabytes
            files[0].path.unlink()
            return high

        small, large = peak(20), peak(200)
        assert large < 8 * mib, f"200 MB upload peaked at {large / mib:.1f} MiB of traced memory"
        assert large < small + mib, (small, large)  # does not grow with the size


class TestTextLines:
    @pytest.mark.parametrize("seed", range(30))
    def test_lines_equal_decode_and_splitlines_at_any_chunk_size(self, tmp_path, seed):
        rng = random.Random(seed)
        pieces = ["abc", "\t", "\n", "\r", "\r\n", "\x0c", "\x0b", "\x1c", "\x85", " ", "é", "日本", "x" * 40]
        text = "".join(rng.choice(pieces) for _ in range(rng.randint(0, 80)))
        raw = text.encode("utf-8")
        if rng.random() < 0.5:  # undecodable bytes, and a multi-byte character cut at the end
            raw = raw[: rng.randint(0, len(raw))] + bytes(rng.choice([0xFF, 0xC3, 0xE6]) for _ in range(rng.randint(1, 3))) + raw[len(raw) // 2 :]
        path = tmp_path / "t.tsv"
        path.write_bytes(raw)
        expected = raw.decode("utf-8", errors="replace").splitlines()
        for chunk in (1, 2, 3, 5, 8, 4096):
            assert list(iter_text_lines(path, max_line_chars=10**6, chunk_size=chunk)) == expected, (raw, chunk)

    def test_a_line_over_the_bound_is_refused_with_its_number(self, tmp_path):
        path = tmp_path / "t.tsv"
        path.write_bytes(b"a\nb\n" + b"x" * 500)
        with pytest.raises(ValueError, match="line 3 is longer than 100 characters"):
            list(iter_text_lines(path, max_line_chars=100, chunk_size=64))
        path.write_bytes(b"a\nb\n" + b"x" * 90 + b"\n")
        assert list(iter_text_lines(path, max_line_chars=100, chunk_size=64)) == ["a", "b", "x" * 90]


def test_default_chunk_is_one_mebibyte_and_bounds_what_is_held():
    assert mp.CHUNK_SIZE == 1024 * 1024
    assert PartEnd() == PartEnd()
