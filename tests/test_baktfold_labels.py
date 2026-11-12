"""The label tables of the hits of Baktfold's structure search (T786): the mapping of InterPro's matches to units, the filtered stream, the ranged download, the installed tables, the pre-flight and
the reader, on tiny synthetic inputs (a handful of lines, a gzip of 1 KB, a database of a few rows): no network, no installed tool, each test well under a second."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import sqlite3
import urllib.request
from pathlib import Path
from typing import Any

import pytest

import funsuite_bgc_np.baktfold as bk
import funsuite_bgc_np.baktfold_labels as bl

ENTRY_LIST = (
    "ENTRY_AC\tENTRY_TYPE\tENTRY_NAME\n"
    "IPR000001\tFamily\tKringle family\n"
    "IPR000002\tDomain\tProtein kinase domain\n"
    "IPR000003\tHomologous_superfamily\tProtein kinase-like superfamily\n"
    "IPR000004\tConserved_site\tKinase conserved site\n"
    "IPR000005\tRepeat\tWD40 repeat\n"
    "IPR000006\tDomain\tDomain of unknown function DUF1\n"
)
CLANS = "PF00001\tCL0001\tKinase_like\tPkinase\tProtein kinase domain\nPF00002\t\t\tDUF1\tDomain of unknown function\nPF00003\tCL0001\tKinase_like\tPkinase_Tyr\tProtein tyrosine kinase\n"

#: protein2ipr.dat as InterPro writes it: accession, IPR id, IPR name, signature, start, end (tab separated), sorted by accession.
LINES = [
    "A0A001\tIPR000002\tProtein kinase domain\tPF00001\t1\t100",
    "A0A001\tIPR000003\tProtein kinase-like superfamily\tSSF56112\t2\t200",
    "A0A001\tIPR000003\tProtein kinase-like superfamily\tG3DSA:1.10.510.10\t1\t90",
    "A0A001\tIPR000004\tKinase conserved site\tPS00107\t5\t15",
    "A0A001\tIPR000002\tProtein kinase domain\tPS50011\t1\t100",
    "A0A002\tIPR000001\tKringle family\tPF00002\t1\t50",
    "P12345\tIPR000004\tKinase conserved site\tPS00107\t5\t15",
    "Q9NUD5\tIPR000006\tDomain of unknown function DUF1\tPF00002\t1\t90",
    "Q9NUD5\tIPR000005\tWD40 repeat\tPF00003\t100\t140",
    "Q9ZZZ9\tIPR999999\tAn entry the list lacks\tPF00001\t1\t10",
]
STREAM = ("\n".join(LINES) + "\n").encode()


def tiny_baktfold_db(root: Path) -> Path:
    """A ``baktfold.db`` with the five tables and a few rows: AFDBClusters has Q9NUD5, A0A001 and P12345's neighbours, Swiss-Prot Q9ZZZ9, the PDB chain 101m_A names P12345-2."""
    root.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(root / "baktfold.db")
    connection.executescript(
        """
        CREATE TABLE afdbclusters (id TEXT PRIMARY KEY, product TEXT NOT NULL) WITHOUT ROWID;
        CREATE TABLE swissprot (id TEXT PRIMARY KEY, product TEXT NOT NULL) WITHOUT ROWID;
        CREATE TABLE pdb (id TEXT PRIMARY KEY, product TEXT NOT NULL) WITHOUT ROWID;
        CREATE TABLE cath (id TEXT PRIMARY KEY, cath_class TEXT NOT NULL, product TEXT NOT NULL) WITHOUT ROWID;
        CREATE TABLE pdb_chain (id TEXT PRIMARY KEY, product TEXT, source TEXT, uniprot TEXT);
        INSERT INTO afdbclusters VALUES ('A0A001', 'Kinase'), ('Q9NUD5', 'Uncharacterized protein'), ('B0B0B0', 'Not in the file');
        INSERT INTO swissprot VALUES ('Q9ZZZ9', 'Some kinase');
        INSERT INTO pdb VALUES ('101m', 'Myoglobin');
        INSERT INTO cath VALUES ('13pkA02', '3.40.50.1260', 'Phosphoglycerate kinase'), ('af_A0A023GPK8_21_130_2.60.40.10', '2.60.40.10', 'Immunoglobulins'),
                                ('125d000', '3.40.50.1260', 'Phosphoglycerate kinase, other domain');
        INSERT INTO pdb_chain VALUES ('101m_A', 'Myoglobin', 'uniprot', 'P12345-2'), ('102l_A', 'Endolysin', 'uniprot', 'Q9NUD5'), ('1xyz_B', 'Fusion', 'pdb_entity', NULL);
        """
    )
    connection.commit()
    connection.close()
    return root


def gz(data: bytes) -> bytes:
    buffer = io.BytesIO()
    with gzip.GzipFile(fileobj=buffer, mode="wb", mtime=0) as handle:
        handle.write(data)
    return buffer.getvalue()


class Response:
    """A ``urlopen`` response: status, headers and bytes."""

    def __init__(self, body: bytes, status: int = 200, headers: dict[str, str] | None = None) -> None:
        self.body, self.status, self.headers = io.BytesIO(body), status, headers or {}

    def read(self, n: int = -1) -> bytes:
        return self.body.read(n)

    def getcode(self) -> int:
        return self.status

    def __enter__(self) -> Response:
        return self

    def __exit__(self, *exc: object) -> None:
        return None


class Server:
    """An HTTP server over ``files`` ``{url: bytes}`` that honours ``Range`` (or not), fails the first ``fail_first`` requests to each range and records every request."""

    def __init__(self, files: dict[str, bytes], *, ranges: bool = True, fail_first: int = 0, wrong_range: int = 0, short: int = 0) -> None:
        self.files, self.ranges, self.fail_first, self.wrong_range, self.short = files, ranges, fail_first, wrong_range, short
        self.requests: list[tuple[str, str | None]] = []
        self.attempts: dict[tuple[str, str | None], int] = {}

    def __call__(self, request: urllib.request.Request, timeout: float | None = None) -> Response:
        url = request.full_url
        header = request.get_header("Range")
        self.requests.append((url, header))
        key = (url, header)
        self.attempts[key] = self.attempts.get(key, 0) + 1
        attempt = self.attempts[key]
        if url not in self.files:
            raise urllib.error.HTTPError(url, 404, "not found", {}, None)  # type: ignore[arg-type]
        data = self.files[url]
        if header and self.ranges:
            if attempt <= self.fail_first:
                raise ConnectionResetError("reset by the peer")
            start, end = (int(x) for x in header.removeprefix("bytes=").split("-"))
            end = min(end, len(data) - 1)
            body = data[start : end + 1]
            content_range = f"bytes {start}-{end}/{len(data)}"
            if attempt <= self.fail_first + self.wrong_range:
                content_range = f"bytes {start + 1}-{end + 1}/{len(data)}"
            if attempt <= self.fail_first + self.wrong_range + self.short:
                body = body[:-1]
            return Response(body, 206, {"Content-Range": content_range})
        return Response(data, 200, {})


def pinned_inputs(monkeypatch: pytest.MonkeyPatch, stream: bytes = STREAM) -> dict[str, bytes]:
    """Replace the three input pins by pins of the synthetic files and return the files by URL."""
    big = gz(stream)
    entry = ENTRY_LIST.encode()
    clans = gz(CLANS.encode())
    pins = {
        "PROTEIN2IPR": bl.InputPin("protein2ipr.dat.gz", "https://example.invalid/protein2ipr.dat.gz", len(big), "md5", hashlib.md5(big).hexdigest()),  # noqa: S324
        "ENTRY_LIST": bl.InputPin("entry.list", "https://example.invalid/entry.list", len(entry), "sha256", hashlib.sha256(entry).hexdigest()),
        "PFAM_CLANS": bl.InputPin("Pfam-A.clans.tsv.gz", "https://example.invalid/Pfam-A.clans.tsv.gz", len(clans), "sha256", hashlib.sha256(clans).hexdigest()),
    }
    for name, pin in pins.items():
        monkeypatch.setattr(bl, name, pin)
    monkeypatch.setattr(bl, "INPUTS", tuple(pins.values()))
    return {pins["PROTEIN2IPR"].url: big, pins["ENTRY_LIST"].url: entry, pins["PFAM_CLANS"].url: clans}


@pytest.fixture
def installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Tables built from the synthetic inputs in ``tmp_path / 'labels'`` against a synthetic Baktfold database; ``expected_output`` is empty."""
    files = pinned_inputs(monkeypatch)
    baktfold_root = tiny_baktfold_db(tmp_path / "baktfold")
    monkeypatch.setattr(bl, "baktfold_problems", lambda root: [])
    monkeypatch.setattr(bl, "expected_output", lambda: {})
    monkeypatch.setattr(bl, "expected_output_sha256", lambda: "0" * 64)
    server = Server(files)
    root = tmp_path / "labels"
    manifest = bl.install_tables(root, baktfold_root, opener=server)
    return {"root": root, "baktfold": baktfold_root, "manifest": manifest, "files": files, "server": server}


# ---------------------------------------------------------------------------------------------
# The pins
# ---------------------------------------------------------------------------------------------


def test_the_inputs_are_one_release_of_interpro_and_of_pfam_and_name_no_moving_directory() -> None:
    assert bl.INTERPRO_RELEASE == "110.0" and bl.PFAM_RELEASE == "38.2"
    for pin in bl.INPUTS:
        assert "current_release" not in pin.url and "latest" not in pin.url
        assert pin.url.startswith(("https://ftp.ebi.ac.uk/pub/databases/interpro/releases/110.0/", "https://ftp.ebi.ac.uk/pub/databases/Pfam/releases/Pfam38.2/"))
        assert pin.algorithm in ("md5", "sha256") and len(pin.digest) == {"md5": 32, "sha256": 64}[pin.algorithm]
    assert bl.PROTEIN2IPR.size == 13_345_597_962 and bl.PROTEIN2IPR.algorithm == "md5"
    assert {pin.name for pin in bl.INPUTS} == {"protein2ipr.dat.gz", "entry.list", "Pfam-A.clans.tsv.gz"}


def test_the_expected_output_resource_is_a_json_object_and_complete_when_pinned() -> None:
    bl.expected_output.cache_clear()
    pinned = bl.expected_output()
    assert isinstance(pinned, dict) and len(bl.expected_output_sha256()) == 64
    if pinned.get("pinned"):  # the maintainer's acceptance run wrote it: the stream, both tables and the accessions Baktfold names
        assert set(pinned) == {"pinned", "protein2ipr", "target_units", "units", "accessions"}
        assert set(pinned["protein2ipr"]) == {"lines", "uncompressed_bytes", "lines_of_wanted_accessions"} and all(isinstance(v, int) and v > 0 for v in pinned["protein2ipr"].values())
        for table in ("target_units", "units"):
            assert set(pinned[table]) == {"content_sha256", "content_bytes", "rows"} and len(pinned[table]["content_sha256"]) == 64
        assert pinned["accessions"]["count"] > 3_000_000 and len(pinned["accessions"]["sha256"]) == 64


def test_the_asset_root_is_the_third_party_default_and_the_variable_overrides_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import funsuite_bgc_np.tool_assets as tool_assets

    assert bl.LABELS_DIR_VAR == "FUNSUITE_BAKTFOLD_LABELS_DIR"
    monkeypatch.setattr(tool_assets, "third_party_dir", lambda: tmp_path / "third_party")
    assert bl.labels_root() == (tmp_path / "third_party" / "baktfold_labels").resolve()
    monkeypatch.setenv(bl.LABELS_DIR_VAR, str(tmp_path / "chosen"))
    assert bl.labels_root() == (tmp_path / "chosen").resolve()
    assert "FUNSUITE_BAKTFOLD_LABELS_DIR names this directory" in bl.asset_problems()[0]


# ---------------------------------------------------------------------------------------------
# The small inputs and the mapping
# ---------------------------------------------------------------------------------------------


def test_entry_list_and_pfam_clans_are_read() -> None:
    entries = bl.parse_entry_list(ENTRY_LIST)
    assert entries["IPR000003"] == ("Homologous_superfamily", "Protein kinase-like superfamily") and len(entries) == 6
    families, clans = bl.parse_pfam_clans(CLANS)
    assert families["PF00001"] == bl.PfamFamily("Pkinase", "Protein kinase domain", "CL0001") and families["PF00002"].clan is None
    assert clans == {"CL0001": "Kinase_like"}


@pytest.mark.parametrize("text", ["IPR000001\tFamily\tx\n", "ENTRY_AC\tENTRY_TYPE\tENTRY_NAME\nnot-an-entry\tFamily\tx\n", ""])
def test_a_file_that_is_not_the_entry_list_is_refused(text: str) -> None:
    with pytest.raises(bl.BaktfoldLabelsError, match="entry"):
        bl.parse_entry_list(text)


def test_a_file_that_is_not_the_clans_table_is_refused() -> None:
    with pytest.raises(bl.BaktfoldLabelsError, match="not a Pfam family"):
        bl.parse_pfam_clans("PF00001\tCL0001\tonly three\n")


@pytest.mark.parametrize(
    ("ipr", "signature", "units"),
    [
        (b"IPR000002", b"PF00001", ["pf:PF00001", "ipf:IPR000002"]),  # a Pfam signature and a Domain entry
        (b"IPR000001", b"PS50011", ["ipf:IPR000001"]),  # a Family entry through any other member
        (b"IPR000005", b"SM00320", ["ipf:IPR000005"]),  # a Repeat entry
        (b"IPR000003", b"SSF56112", ["ssf:SSF56112", "isf:IPR000003"]),  # SCOP superfamily and its Homologous_superfamily entry
        (b"IPR000003", b"G3DSA:1.10.510.10", ["cath:1.10.510.10", "isf:IPR000003"]),  # CATH-Gene3D
        (b"IPR000004", b"PS00107", []),  # a conserved site gives no unit
        (b"IPR999999", b"PF00001", ["pf:PF00001"]),  # an entry the list does not know gives no entry unit
        (b"IPR000002", b"PTHR13693", ["ipf:IPR000002"]),  # a signature of no unit kind
        (b"IPR000002", b"PF001", ["ipf:IPR000002"]),  # not a Pfam accession
    ],
)
def test_one_line_gives_these_units(ipr: bytes, signature: bytes, units: list[str]) -> None:
    types = {key.encode(): value[0] for key, value in bl.parse_entry_list(ENTRY_LIST).items()}
    assert bl.unit_ids_of(ipr, signature, types) == units


# ---------------------------------------------------------------------------------------------
# The stream
# ---------------------------------------------------------------------------------------------


def test_decompressed_blocks_join_to_the_content_whatever_the_block_size() -> None:
    for size in (1, 7, 64, 1 << 20):
        assert b"".join(bl.iter_decompressed(io.BytesIO(gz(STREAM)), size)) == STREAM


def test_concatenated_gzip_members_are_one_stream() -> None:
    halves = gz(STREAM[:100]) + gz(STREAM[100:])
    assert b"".join(bl.iter_decompressed(io.BytesIO(halves), 13)) == STREAM


@pytest.mark.parametrize("data", [gz(STREAM)[:-8], b"", b"this is not gzip at all"])
def test_a_broken_stream_is_refused(data: bytes) -> None:
    with pytest.raises(bl.BaktfoldLabelsError):
        list(bl.iter_decompressed(io.BytesIO(data)))


def entry_types() -> dict[bytes, str]:
    return {key.encode(): value[0] for key, value in bl.parse_entry_list(ENTRY_LIST).items()}


def test_the_filter_keeps_the_units_of_the_wanted_accessions_only() -> None:
    result = bl.filter_protein2ipr([STREAM], {b"A0A001", b"P12345", b"Q9NUD5", b"NOTINFILE"}, entry_types())
    named = {accession: tuple(sorted(result.unit_names[i] for i in ids)) for accession, ids in result.units.items()}
    assert named == {
        b"A0A001": ("cath:1.10.510.10", "ipf:IPR000002", "isf:IPR000003", "pf:PF00001", "ssf:SSF56112"),
        b"P12345": (),  # matches, and none of them gives a unit
        b"Q9NUD5": ("ipf:IPR000005", "ipf:IPR000006", "pf:PF00002", "pf:PF00003"),
    }
    assert (result.lines, result.bytes, result.wanted_lines) == (10, len(STREAM), 8)
    assert dict(result.ipr_not_in_entry_list) == {}  # IPR999999 is on a line of an accession nobody wanted


def test_an_entry_missing_from_the_list_is_counted() -> None:
    result = bl.filter_protein2ipr([STREAM], {b"Q9ZZZ9"}, entry_types())
    assert [result.unit_names[i] for i in result.units[b"Q9ZZZ9"]] == ["pf:PF00001"]
    assert dict(result.ipr_not_in_entry_list) == {"IPR999999": 1}


@pytest.mark.parametrize("size", [1, 5, 37, 10_000])
def test_the_result_does_not_depend_on_where_the_blocks_are_cut(size: int) -> None:
    blocks = [STREAM[i : i + size] for i in range(0, len(STREAM), size)]
    reference = bl.filter_protein2ipr([STREAM], {b"A0A001", b"Q9NUD5"}, entry_types())
    cut = bl.filter_protein2ipr(blocks, {b"A0A001", b"Q9NUD5"}, entry_types())
    assert {k: [cut.unit_names[i] for i in v] for k, v in cut.units.items()} == {k: [reference.unit_names[i] for i in v] for k, v in reference.units.items()}
    assert cut.lines == reference.lines


def test_an_accession_that_comes_back_later_in_the_file_is_merged() -> None:
    lines = "A0A001\tIPR000002\tx\tPF00001\t1\t2\nB1B1B1\tIPR000001\tx\tPF00002\t1\t2\nA0A001\tIPR000005\tx\tPF00003\t1\t2\n".encode()
    result = bl.filter_protein2ipr([lines], {b"A0A001"}, entry_types())
    assert sorted(result.unit_names[i] for i in result.units[b"A0A001"]) == ["ipf:IPR000002", "ipf:IPR000005", "pf:PF00001", "pf:PF00003"]


def test_an_accession_that_starts_like_another_is_not_mistaken_for_it() -> None:
    lines = "A0A001\tIPR000002\tx\tPF00001\t1\t2\nA0A0010\tIPR000005\tx\tPF00003\t1\t2\n".encode()
    result = bl.filter_protein2ipr([lines], {b"A0A0010"}, entry_types())
    assert list(result.units) == [b"A0A0010"] and [result.unit_names[i] for i in result.units[b"A0A0010"]] == ["pf:PF00003", "ipf:IPR000005"]


@pytest.mark.parametrize(
    "data",
    [b"A0A001\tIPR000002\tonly\tfour\n", b"\tIPR000002\tx\tPF00001\t1\t2\n", b"A0A001\tIPR000002\tx\tPF00001\t1\t2"],
)
def test_a_malformed_line_of_a_wanted_accession_or_a_cut_stream_is_refused(data: bytes) -> None:
    with pytest.raises(bl.BaktfoldLabelsError):
        bl.filter_protein2ipr([data], {b"A0A001"}, entry_types())


def test_progress_is_reported_per_block() -> None:
    seen: list[tuple[int, int]] = []
    bl.filter_protein2ipr([STREAM[:60], STREAM[60:]], {b"A0A001"}, entry_types(), lambda lines, nbytes: seen.append((lines, nbytes)))
    assert len(seen) == 2 and seen[-1][1] == len(STREAM)


# ---------------------------------------------------------------------------------------------
# The accessions Baktfold names
# ---------------------------------------------------------------------------------------------


def test_the_accessions_are_those_of_the_alphafold_tables_and_the_pdb_chains(tmp_path: Path) -> None:
    accessions = bl.baktfold_accessions(tiny_baktfold_db(tmp_path / "bk"))
    assert accessions.accessions == frozenset({"A0A001", "Q9NUD5", "B0B0B0", "Q9ZZZ9", "P12345"})  # P12345-2 is P12345; the chain with no UniProt entry adds none
    assert accessions.counts == {"afdbclusters": 3, "swissprot": 1, "pdb": 2, "all": 5}
    again = bl.baktfold_accessions(tmp_path / "bk")
    assert again.sha256 == accessions.sha256 and len(accessions.sha256) == 64


def test_an_identifier_that_is_no_uniprot_accession_stops_the_build(tmp_path: Path) -> None:
    root = tiny_baktfold_db(tmp_path / "bk")
    connection = sqlite3.connect(root / "baktfold.db")
    connection.execute("INSERT INTO swissprot VALUES ('not an accession', 'x')")
    connection.commit()
    connection.close()
    with pytest.raises(bl.BaktfoldLabelsError, match="not UniProt accessions"):
        bl.baktfold_accessions(root)


def test_a_missing_database_names_the_setup_command(tmp_path: Path) -> None:
    with pytest.raises(bl.BaktfoldLabelsError, match="funsuite setup --tools baktfold"):
        bl.baktfold_accessions(tmp_path / "nothing")


def test_the_cath_names_do_not_depend_on_the_row_order(tmp_path: Path) -> None:
    names = bl.cath_superfamily_names(tiny_baktfold_db(tmp_path / "bk"))
    # two domains of one superfamily: the name is that of the smaller id (125d000 before 13pkA02), whatever order the rows were written in
    assert names == {"3.40.50.1260": "Phosphoglycerate kinase, other domain", "2.60.40.10": "Immunoglobulins"}


def test_baktfold_must_be_the_pinned_installation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tiny_baktfold_db(tmp_path / "bk")
    assert "not installed" in bl.baktfold_problems(root)[0]  # no manifest
    (root / bk.BAKTFOLD_MANIFEST).write_text("{}")
    assert "not the pinned Baktfold database file" in bl.baktfold_problems(root)[0]
    content = (root / "baktfold.db").read_bytes()
    monkeypatch.setattr(bl, "baktfold_db_pin", lambda: bk.FilePin("baktfold.db", len(content), hashlib.sha256(content).hexdigest(), "tarball", "baktfold.db"))
    assert bl.baktfold_problems(root) == []


# ---------------------------------------------------------------------------------------------
# The ranged download
# ---------------------------------------------------------------------------------------------

DATA = bytes(range(256)) * 41  # 10,496 bytes


def read_all(reader: bl.RangedReader, step: int = 1000) -> bytes:
    parts = []
    while True:
        part = reader.read(step)
        if not part:
            return b"".join(parts)
        parts.append(part)


@pytest.mark.parametrize(("chunk", "connections"), [(1000, 1), (1000, 4), (4096, 3), (20_000, 2), (7, 8)])
def test_ranges_come_back_in_order(chunk: int, connections: int) -> None:
    server = Server({"https://example.invalid/f": DATA})
    with bl.RangedReader("https://example.invalid/f", len(DATA), server, connections=connections, chunk=chunk, pause=lambda _: None) as reader:
        assert read_all(reader, 333) == DATA
    sent = sorted(int(h.removeprefix("bytes=").split("-")[0]) for _, h in server.requests)
    assert sent == list(range(0, len(DATA), chunk))  # every range once, none beyond the file
    assert all(h and h.startswith("bytes=") for _, h in server.requests)


def test_a_range_that_fails_is_asked_again() -> None:
    server = Server({"https://example.invalid/f": DATA}, fail_first=2, wrong_range=1, short=1)
    with bl.RangedReader("https://example.invalid/f", len(DATA), server, connections=2, chunk=5000, retries=6, pause=lambda _: None) as reader:
        assert read_all(reader) == DATA
    assert max(server.attempts.values()) == 5  # two resets, a wrong Content-Range, a short body, then the range


def test_a_range_that_never_arrives_stops_the_download_after_its_retries() -> None:
    server = Server({"https://example.invalid/f": DATA}, fail_first=99)
    slept: list[float] = []
    with bl.RangedReader("https://example.invalid/f", len(DATA), server, connections=1, chunk=5000, retries=3, pause=slept.append) as reader:
        with pytest.raises(bl.DownloadError, match="after 3 attempts"):
            read_all(reader)
    assert len(slept) == 2 and server.attempts[("https://example.invalid/f", "bytes=0-4999")] == 3


def test_a_server_that_ignores_range_is_refused() -> None:
    server = Server({"https://example.invalid/f": DATA}, ranges=False)
    with bl.RangedReader("https://example.invalid/f", len(DATA), server, connections=1, chunk=5000, pause=lambda _: None) as reader:
        with pytest.raises(bl.DownloadError, match="does not honour Range"):
            read_all(reader)


# ---------------------------------------------------------------------------------------------
# The installation
# ---------------------------------------------------------------------------------------------


def read_table(root: Path) -> list[str]:
    return gzip.decompress((root / bl.TARGET_UNITS_FILE).read_bytes()).decode().splitlines()


def test_the_tables_are_built_from_the_pinned_inputs(installed: dict[str, Any]) -> None:
    root, manifest = installed["root"], installed["manifest"]
    assert read_table(root) == [
        "accession\tunits",
        "A0A001\tcath:1.10.510.10,ipf:IPR000002,isf:IPR000003,pf:PF00001,ssf:SSF56112",
        "Q9NUD5\tipf:IPR000005,ipf:IPR000006,pf:PF00002,pf:PF00003",
        "Q9ZZZ9\tpf:PF00001",
    ]
    units = (root / bl.UNITS_FILE).read_text().splitlines()
    assert units[0] == "unit\tname\tshort_name\tclan"
    assert "pf:PF00001\tProtein kinase domain\tPkinase\tCL0001" in units and "clan:CL0001\tKinase_like\t\t" in units
    assert "cath:1.10.510.10\t\t\t" in units  # the tiny database knows no name for it
    assert "ipf:IPR000006\tDomain of unknown function DUF1\t\t" in units and "isf:IPR000003\tProtein kinase-like superfamily\t\t" in units
    assert manifest["counts"] == {
        "accessions_wanted": 5,
        "accessions_with_matches": 4,  # A0A001, P12345, Q9NUD5, Q9ZZZ9 (B0B0B0 is in no line of the stream)
        "accessions_without_matches": 1,
        "accessions_with_units": 3,
        "accessions_with_matches_and_no_unit": 1,  # P12345: its only line is a conserved site
        "units": 9,
        "units_by_tag": {"pf": 3, "ipf": 3, "cath": 1, "ssf": 1, "isf": 1},
        "ipr_entries_not_in_entry_list": 1,
        "pf_not_in_pfam_clans": 0,
        "ipr_not_in_entry_list": 0,
        "cath_without_name": 1,
    }
    assert manifest["stream"] == {"lines": 10, "uncompressed_bytes": len(STREAM), "lines_of_wanted_accessions": 9}
    assert manifest["method"] == bl.METHOD == "funsuite-heuristic:baktfold-target-units"
    assert manifest["inputs"] == {pin.name: bl.input_pin_dict(pin) for pin in bl.INPUTS}
    assert bl.read_manifest(root) == json.loads((root / bl.MANIFEST).read_text())
    assert bl.asset_problems(root, deep=True) == [] and bl.check_baktfold_labels_health()["ready"] is False  # the default root is another directory


def test_the_small_inputs_stay_in_the_root_and_the_big_one_is_never_stored(installed: dict[str, Any]) -> None:
    root, server = installed["root"], installed["server"]
    assert sorted(path.name for path in root.rglob("*") if path.is_file()) == sorted(["entry.list", "Pfam-A.clans.tsv.gz", bl.MANIFEST, bl.TARGET_UNITS_FILE, bl.UNITS_FILE])
    assert {url.rsplit("/", 1)[1] for url, _ in server.requests} == {"protein2ipr.dat.gz", "entry.list", "Pfam-A.clans.tsv.gz"}
    assert list(root.glob("*.part")) == [] and list((root / bl.INPUTS_DIR).glob("*.part")) == []


def test_the_build_is_reproducible(installed: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    again = tmp_path / "again"
    bl.install_tables(again, installed["baktfold"], opener=installed["server"])
    for name in (bl.TARGET_UNITS_FILE, bl.UNITS_FILE):
        assert bl.content_sha256(again / name, gzipped=name.endswith(".gz")) == installed["manifest"]["outputs"][name]["content_sha256"]
    assert (again / bl.TARGET_UNITS_FILE).read_bytes() == (installed["root"] / bl.TARGET_UNITS_FILE).read_bytes()  # the gzip carries no date


def test_a_wrong_download_installs_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    files = pinned_inputs(monkeypatch)
    big_url = bl.PROTEIN2IPR.url
    tiny_baktfold_db(tmp_path / "bk")
    monkeypatch.setattr(bl, "baktfold_problems", lambda root: [])
    monkeypatch.setattr(bl, "expected_output", lambda: {})
    for damaged, message in ((gz(STREAM.replace(b"A0A001", b"A0A002")), "not the pinned"), (files[big_url][:-10], "broken download|ended before|not the pinned")):
        bad = {**files, big_url: damaged}
        root = tmp_path / f"root{len(damaged)}"
        monkeypatch.setattr(bl, "PROTEIN2IPR", bl.InputPin(bl.PROTEIN2IPR.name, big_url, len(damaged), "md5", bl.PROTEIN2IPR.digest))
        with pytest.raises(bl.BaktfoldLabelsError, match=message):
            bl.install_tables(root, tmp_path / "bk", opener=Server(bad))
        assert not (root / bl.MANIFEST).exists() and not (root / bl.TARGET_UNITS_FILE).exists() and not (root / bl.UNITS_FILE).exists()


def test_a_table_that_is_not_the_pinned_result_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    files = pinned_inputs(monkeypatch)
    tiny_baktfold_db(tmp_path / "bk")
    monkeypatch.setattr(bl, "baktfold_problems", lambda root: [])
    monkeypatch.setattr(bl, "expected_output", lambda: {"target_units": {"content_sha256": "0" * 64, "content_bytes": 1, "rows": 1}})
    root = tmp_path / "root"
    with pytest.raises(bl.BaktfoldLabelsError, match="not the pinned tables"):
        bl.install_tables(root, tmp_path / "bk", opener=Server(files))
    assert not (root / bl.MANIFEST).exists() and not (root / bl.TARGET_UNITS_FILE).exists() and not list(root.glob("*.part"))


def test_the_pinned_result_is_accepted_when_the_build_equals_it(installed: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    outputs = installed["manifest"]["outputs"]
    pinned = {
        "protein2ipr": installed["manifest"]["stream"],
        "target_units": {k: outputs[bl.TARGET_UNITS_FILE][k] for k in ("content_sha256", "content_bytes", "rows")},
        "units": {k: outputs[bl.UNITS_FILE][k] for k in ("content_sha256", "content_bytes", "rows")},
        "accessions": {"count": 5, "sha256": installed["manifest"]["baktfold"]["accessions"]["sha256"]},
    }
    monkeypatch.setattr(bl, "expected_output", lambda: pinned)
    bl.install_tables(tmp_path / "pinned", installed["baktfold"], opener=installed["server"])
    assert bl.asset_problems(tmp_path / "pinned", deep=True) == []


def test_the_build_needs_baktfold_to_be_the_pinned_installation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    files = pinned_inputs(monkeypatch)
    tiny_baktfold_db(tmp_path / "bk")
    with pytest.raises(bl.BaktfoldLabelsError, match="funsuite setup --tools baktfold"):
        bl.install_tables(tmp_path / "root", tmp_path / "bk", opener=Server(files))


def test_a_download_that_fails_names_the_setup_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    files = pinned_inputs(monkeypatch)
    tiny_baktfold_db(tmp_path / "bk")
    monkeypatch.setattr(bl, "baktfold_problems", lambda root: [])
    monkeypatch.setattr(bl, "RANGE_RETRIES", 1)
    monkeypatch.setattr(bl.time, "sleep", lambda _: None)
    server = Server(files, fail_first=99)
    # the small files are fetched whole, so only the big one's ranges fail
    server.files.pop(bl.PROTEIN2IPR.url)
    with pytest.raises(bl.DownloadError, match="funsuite setup --tools baktfold_labels"):
        bl.install_tables(tmp_path / "root", tmp_path / "bk", opener=server)


def test_a_local_copy_of_the_big_file_downloads_nothing_of_it(installed: dict[str, Any], tmp_path: Path) -> None:
    local = tmp_path / "protein2ipr.dat.gz"
    local.write_bytes(installed["files"][bl.PROTEIN2IPR.url])
    server = Server({url: data for url, data in installed["files"].items() if url != bl.PROTEIN2IPR.url})
    manifest = bl.install_tables(tmp_path / "fromfile", installed["baktfold"], opener=server, from_file=local)
    assert manifest["installed_via"] == "file:protein2ipr.dat.gz" and not any(url.endswith("protein2ipr.dat.gz") for url, _ in server.requests)
    assert manifest["outputs"] == {
        name: {**value, "file_bytes": (tmp_path / "fromfile" / name).stat().st_size} for name, value in installed["manifest"]["outputs"].items()
    }
    with pytest.raises(bl.BaktfoldLabelsError, match="is not a file"):
        bl.install_tables(tmp_path / "other", installed["baktfold"], opener=server, from_file=tmp_path / "missing.gz")


def test_bootstrap_is_idempotent_and_makes_no_request_when_the_tables_are_intact(installed: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("a request was made")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    before = (installed["root"] / bl.MANIFEST).read_bytes()
    assert bl.bootstrap_baktfold_labels(target_dir=installed["root"], baktfold_root=installed["baktfold"]) == installed["root"]
    assert (installed["root"] / bl.MANIFEST).read_bytes() == before


def test_bootstrap_builds_what_is_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    files = pinned_inputs(monkeypatch)
    tiny_baktfold_db(tmp_path / "bk")
    monkeypatch.setattr(bl, "baktfold_problems", lambda root: [])
    monkeypatch.setattr(bl, "expected_output", lambda: {})
    root = bl.bootstrap_baktfold_labels(target_dir=tmp_path / "labels", baktfold_root=tmp_path / "bk", opener=Server(files))
    assert bl.asset_problems(root, deep=True) == []


# ---------------------------------------------------------------------------------------------
# The pre-flight
# ---------------------------------------------------------------------------------------------


def test_nothing_installed_names_the_setup_command(tmp_path: Path) -> None:
    (message,) = bl.asset_problems(tmp_path / "nothing")
    assert "funsuite setup --tools baktfold_labels" in message and "not installed" in message


def test_the_health_record_has_the_shape_of_check_tool_health(installed: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(bl.LABELS_DIR_VAR, str(installed["root"]))
    health = bl.check_baktfold_labels_health()
    assert health["name"] == "baktfold_labels" and health["ready"] is True and health["errors"] == [] and health["assets"] == {"tables": True}
    assert health["versions"] == {"interpro": "110.0", "pfam": "38.2"} and health["version"] == "InterPro 110.0, Pfam 38.2"
    from funsuite_bgc_np.setup_tools import check_tool_health

    assert check_tool_health("baktfold_labels")["ready"] is True


def rewrite_manifest(root: Path, path: tuple[str, ...], value: Any) -> None:
    manifest = json.loads((root / bl.MANIFEST).read_text())
    target = manifest
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = value
    (root / bl.MANIFEST).write_text(json.dumps(manifest))


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        (("rule_version",), "0", "another rule"),
        (("inputs", "entry.list", "sha256"), "0" * 64, "other inputs"),
        (("baktfold", "baktfold_db_sha256"), "0" * 64, "another Baktfold database"),
    ],
)
def test_a_manifest_made_under_other_pins_asks_for_setup_again(installed: dict[str, Any], path: tuple[str, ...], value: str, message: str) -> None:
    rewrite_manifest(installed["root"], path, value)
    problems = bl.asset_problems(installed["root"])
    assert any(message in problem for problem in problems) and all("funsuite setup --tools baktfold_labels" in problem for problem in problems)


def test_a_changed_pinned_result_asks_for_setup_again(installed: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bl, "expected_output", lambda: {"pinned": True})
    monkeypatch.setattr(bl, "expected_output_sha256", lambda: "1" * 64)
    assert any("another pinned result" in problem for problem in bl.asset_problems(installed["root"]))


def test_a_missing_or_changed_table_is_found_by_size_and_by_content(installed: dict[str, Any]) -> None:
    root = installed["root"]
    original = (root / bl.TARGET_UNITS_FILE).read_bytes()
    units_original = (root / bl.UNITS_FILE).read_bytes()
    (root / bl.UNITS_FILE).write_text("tampered, and of another size\n")
    assert any(bl.UNITS_FILE in problem and "missing or changed" in problem for problem in bl.asset_problems(root))
    (root / bl.UNITS_FILE).unlink()
    assert any("missing or changed" in problem for problem in bl.asset_problems(root))
    (root / bl.UNITS_FILE).write_bytes(units_original)
    # a table of the right size whose bytes changed passes the size check a run makes, and setup and --check-only (deep) find it: here as an unreadable gzip file ...
    manifest = json.loads((root / bl.MANIFEST).read_text())
    swapped = bytearray(original)
    swapped[len(swapped) // 2] ^= 0x01
    (root / bl.TARGET_UNITS_FILE).write_bytes(bytes(swapped))
    assert len(swapped) == manifest["outputs"][bl.TARGET_UNITS_FILE]["file_bytes"]
    assert [p for p in bl.asset_problems(root) if bl.TARGET_UNITS_FILE in p] == []
    assert any(bl.TARGET_UNITS_FILE in p and ("cannot be read" in p or "does not match" in p) for p in bl.asset_problems(root, deep=True))
    # ... and here as a readable file with another content hash than the manifest records
    (root / bl.TARGET_UNITS_FILE).write_bytes(original)
    assert bl.asset_problems(root, deep=True) == []
    rewrite_manifest(root, ("outputs", bl.TARGET_UNITS_FILE, "content_sha256"), "0" * 64)
    assert any("does not match the content hash" in p for p in bl.asset_problems(root, deep=True))
    assert bl.asset_problems(root) == []


def test_the_setup_registry_knows_the_tool_and_its_deep_check() -> None:
    from funsuite_bgc_np import setup_tools

    assert "baktfold_labels" in setup_tools.KNOWN_TOOLS
    step = setup_tools.SETUP_STEP_BY_TOOL["baktfold_labels"]
    assert step.explicit_only and step.requires == ("baktfold",) and step.helpers == () and step.env is None
    assert setup_tools.DEEP_SHA256_CHECKS["baktfold_labels"] is bl.deep_problems


def test_the_installed_tables_are_a_database_of_the_toolchain_record() -> None:
    from funsuite_bgc_np.toolchain import DATABASE_SOURCES

    (source,) = DATABASE_SOURCES["baktfold_labels"]
    root, manifest_name = source.resolve()
    assert root == bl.labels_root() and manifest_name == bl.MANIFEST


# ---------------------------------------------------------------------------------------------
# The reader
# ---------------------------------------------------------------------------------------------


def test_stored_units_become_the_units_of_the_study(installed: dict[str, Any]) -> None:
    info = bl.load_unit_info(installed["root"])
    stored = bl.read_accession_units({"A0A001", "Q9NUD5", "P12345"}, installed["root"])
    assert set(stored) == {"A0A001", "Q9NUD5"}  # P12345 has no unit
    assert bl.expand_units(stored["A0A001"], info) == frozenset(
        {("pf", "PF00001"), ("clan", "CL0001"), ("ipf", "IPR000002"), ("isf", "IPR000003"), ("cath", "1.10.510.10"), ("ssf", "SSF56112")}
    )
    # a family with no clan is its own clan: a shared family is always a shared superfamily-level unit
    assert ("clan", "PF00002") in bl.expand_units(stored["Q9NUD5"], info) and ("clan", "CL0001") in bl.expand_units(stored["Q9NUD5"], info)
    assert {bl.unit_level(unit) for unit in bl.expand_units(stored["A0A001"], info)} == {"FAM", "SF"}
    assert [bl.unit_level(("pf", "x")), bl.unit_level(("ipf", "x")), bl.unit_level(("clan", "x")), bl.unit_level(("cath", "x")), bl.unit_level(("ssf", "x")), bl.unit_level(("isf", "x"))] == [
        "FAM",
        "FAM",
        "SF",
        "SF",
        "SF",
        "SF",
    ]


def test_targets_are_named_like_the_foldseek_headers() -> None:
    assert bl.target_accession("afdbclusters", "AF-Q9NUD5-F1-model_v6") == "Q9NUD5"
    assert bl.target_accession("swissprot", "AF-P0DX11-F2-model_v6") == "P0DX11"
    assert bl.target_accession("afdbclusters", "2hmf-assembly1.cif.gz_D") is None
    assert bl.target_accession("pdb", "AF-Q9NUD5-F1-model_v6") is None and bl.target_accession("cath", "13pkA02") is None
    assert bl.pdb_chain_key("101m-assembly1.cif.gz_A") == "101m_A" and bl.pdb_chain_key("3a0b-assembly1.cif.gz_x") == "3a0b_x"
    assert bl.pdb_chain_key("AF-Q9NUD5-F1-model_v6") is None


def test_every_kind_of_target_gets_its_units(installed: dict[str, Any]) -> None:
    targets = [
        ("afdbclusters", "AF-A0A001-F1-model_v6"),
        ("swissprot", "AF-Q9ZZZ9-F1-model_v6"),
        ("pdb", "102l-assembly1.cif.gz_A"),  # chain 102l_A -> Q9NUD5
        ("pdb", "101m-assembly1.cif.gz_A"),  # chain 101m_A -> P12345-2 -> P12345, which has no unit
        ("pdb", "1xyz-assembly1.cif.gz_B"),  # no UniProt entry
        ("pdb", "9zzz-assembly1.cif.gz_A"),  # not in the table
        ("cath", "13pkA02"),
        ("cath", "af_A0A023GPK8_21_130_2.60.40.10"),
        ("cath", "missing"),
        ("afdbclusters", "AF-B0B0B0-F1-model_v6"),  # in Baktfold's table, in no line of the stream
        ("afdbclusters", "not-an-af-name"),
    ]
    labels = bl.label_targets(targets, installed["root"], installed["baktfold"])
    assert set(labels) == set(targets)
    assert labels[("afdbclusters", "AF-A0A001-F1-model_v6")].status == "ok"
    assert ("pf", "PF00001") in labels[("afdbclusters", "AF-A0A001-F1-model_v6")].units
    assert labels[("swissprot", "AF-Q9ZZZ9-F1-model_v6")].units == frozenset({("pf", "PF00001"), ("clan", "CL0001")})
    assert labels[("pdb", "102l-assembly1.cif.gz_A")].units == bl.label_targets([("afdbclusters", "AF-Q9NUD5-F1-model_v6")], installed["root"], installed["baktfold"])[("afdbclusters", "AF-Q9NUD5-F1-model_v6")].units
    assert labels[("cath", "13pkA02")] == bl.TargetLabel(frozenset({("cath", "3.40.50.1260")}), "ok")
    assert labels[("cath", "af_A0A023GPK8_21_130_2.60.40.10")].units == frozenset({("cath", "2.60.40.10")})
    for none in (("pdb", "101m-assembly1.cif.gz_A"), ("pdb", "1xyz-assembly1.cif.gz_B"), ("pdb", "9zzz-assembly1.cif.gz_A"), ("cath", "missing"), ("afdbclusters", "AF-B0B0B0-F1-model_v6"), ("afdbclusters", "not-an-af-name")):
        assert labels[none] == bl.NO_LABEL and labels[none].status == "no_label_source" and labels[none].units == frozenset()


def test_labelling_no_target_or_an_unknown_database_is_handled(installed: dict[str, Any]) -> None:
    assert bl.label_targets([], installed["root"], installed["baktfold"]) == {}
    with pytest.raises(bl.BaktfoldLabelsError, match="not one of Baktfold's databases"):
        bl.label_targets([("uniref", "x")], installed["root"], installed["baktfold"])


def test_a_table_with_another_header_is_refused(installed: dict[str, Any]) -> None:
    (installed["root"] / bl.TARGET_UNITS_FILE).write_bytes(gz(b"acc\tunits\n"))
    with pytest.raises(bl.BaktfoldLabelsError, match="another header"):
        bl.read_accession_units({"A0A001"}, installed["root"])
    (installed["root"] / bl.UNITS_FILE).write_text("unit\tname\n")
    with pytest.raises(bl.BaktfoldLabelsError, match="another header"):
        bl.load_unit_info(installed["root"])


def test_the_reader_makes_no_request(installed: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("a request was made")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    labels = bl.label_targets([("afdbclusters", "AF-A0A001-F1-model_v6")], installed["root"], installed["baktfold"])
    assert labels[("afdbclusters", "AF-A0A001-F1-model_v6")].status == "ok"
