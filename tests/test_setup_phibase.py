"""The PHI-base 4.19 setup asset (T678, board decision 79; ``docs/phibase.md``).

``funsuite setup --tools phibase`` (:mod:`funsuite_bgc_np.phibase_db`) pins three files of the PHI-base data repository by size and sha256
(the release CSV, PHI-base's protein FASTA and the licence), reads the proteins the FASTA lacks from UniProt, groups the pathogens and hosts
with the pinned NCBI Taxonomy, and builds three DIAMOND databases: the whole set and its plant-host and animal-host partitions.

These tests read real data (``tests/fixtures/phibase/``, README there): 23 interaction records of the release file with the label row and
the header, PHI-base's FASTA records of their proteins, and the UniProtKB entries and the UniParc record the setup fetched for the proteins the
FASTA lacks. The unit tier runs no DIAMOND (``_makedb`` is a stand-in), opens no connection (a stand-in server answers like UniProt's search
endpoints) and uses a small synthetic NCBI Taxonomy that carries the real taxids of the groups.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import urllib.error
import urllib.parse
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

from funsuite_bgc_np import phibase_db as pb
from funsuite_bgc_np import taxdump_db
from funsuite_bgc_np import taxonomy as tx
from funsuite_bgc_np.refhits_db import PinMismatch, PinnedFile
from funsuite_bgc_np.setup_tools import (
    DEEP_SHA256_CHECKS,
    KNOWN_TOOLS,
    SETUP_STEP_BY_TOOL,
    check_tool_health,
    required_tools_for_step,
    setup_plan,
)
from taxon_testkit import _name, _node

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "phibase"
CSV = FIXTURE / "phi-base_v4-19_excerpt.csv"
FASTA = FIXTURE / "phi-base_current_excerpt.fas"
ENTRIES = json.loads((FIXTURE / "uniprotkb_entries.json").read_text(encoding="utf-8"))
UNIPARC = (FIXTURE / "uniparc_records.fasta").read_text(encoding="utf-8")

# ---------------------------------------------------------------------------------------------------------------------
# A small NCBI Taxonomy with the real taxids of the groups and of the fixture's organisms

#: (taxid, parent, rank, scientific name). The names of the decisive taxa are NCBI's (the classifier checks them).
TAXA = [
    (2, 1, "superkingdom", "Bacteria"),
    (2759, 1, "superkingdom", "Eukaryota"),
    (4751, 2759, "kingdom", "Fungi"),
    (147538, 4751, "subphylum", "Pezizomycotina"),
    (4762, 2759, "phylum", "Oomycota"),
    (33090, 2759, "kingdom", "Viridiplantae"),
    (3398, 33090, "class", "Magnoliopsida"),
    (4447, 33090, "class", "Liliopsida"),
    (33208, 2759, "kingdom", "Metazoa"),
    (40674, 33208, "class", "Mammalia"),
    (50557, 33208, "class", "Insecta"),
    (4890, 4751, "phylum", "Ascomycota"),
    (4891, 4751, "class", "Saccharomycetes"),
    (4838, 4751, "class", "Agaricomycetes"),
    (2792576, 147538, "species", "Rhynchosporium commune"),
]
#: Organism taxids of the fixture and the parent each hangs from.
SPECIES = {
    # pathogens, Pezizomycotina
    5017: 147538, 746128: 147538, 29875: 147538, 318829: 147538, 5507: 147538, 5025: 147538, 5059: 147538,
    # pathogens, elsewhere
    5476: 4891, 67593: 4762, 143451: 4762, 5664: 2759, 28901: 2, 553: 2, 287: 2, 573: 2, 1263550: 2,
    # hosts
    4577: 4447, 4530: 4447, 4513: 4447, 4043: 3398, 4081: 3398, 4679: 4447, 29760: 3398, 23211: 3398, 1217306: 3398,
    10090: 40674, 7137: 50557, 456999: 4838,
}


@pytest.fixture(scope="module")
def taxonomy_index(tmp_path_factory: pytest.TempPathFactory) -> Path:
    directory = tmp_path_factory.mktemp("phibase_taxonomy")
    source = directory / "dump"
    source.mkdir()
    nodes = [(1, 1, "no rank"), *((t, p, r) for t, p, r, _n in TAXA), *((t, p, "species") for t, p in SPECIES.items())]
    names = [(1, "root"), *((t, n) for t, _p, _r, n in TAXA), *((t, f"Organism {t}") for t in SPECIES)]
    (source / tx.NODES_FILE).write_text("".join(_node(*row) for row in nodes), encoding="utf-8")
    (source / tx.NAMES_FILE).write_text("".join(_name(t, n, "scientific name") for t, n in names), encoding="utf-8")
    (source / tx.MERGED_FILE).write_text("914237\t|\t2792576\t|\n", encoding="utf-8")
    (source / tx.DELNODES_FILE).write_text("200\t|\n", encoding="utf-8")
    work = directory / "work"
    work.mkdir()
    index = directory / tx.INDEX_FILE
    tx.build_index(
        lambda name: (source / name).open("rb"),
        index,
        meta={"source_sha256": "f" * 64, "snapshot_date": "2000-01-01", "source_name": "synthetic"},
        work_dir=work,
    )
    return index


@pytest.fixture
def taxonomy(taxonomy_index: Path):
    with tx.Taxonomy(taxonomy_index) as opened:
        yield opened


# ---------------------------------------------------------------------------------------------------------------------
# A stand-in for UniProt's search endpoints, answering from the fixture's real entries


class FakeResponse:
    def __init__(self, body: bytes, headers: dict[str, str], status: int = 200) -> None:
        self._body = body
        self.status = status
        self.headers = Message()
        for key, value in headers.items():
            self.headers[key] = value

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None


class FakeUniprot:
    """``opener`` of :class:`~funsuite_bgc_np.phibase_db.UniprotClient`: UniProt's UniProtKB and UniParc search, from ``entries`` (UniProtKB
    result items) and ``uniparc`` (FASTA text). ``faults`` are HTTP statuses (or exceptions) answered before the real answer."""

    def __init__(self, entries: list[dict[str, Any]] | None = None, uniparc: str | None = None, faults: list[Any] | None = None) -> None:
        self.entries = {e["primaryAccession"]: e for e in (ENTRIES if entries is None else entries)}
        self.uniparc = {block.split()[0]: ">" + block for block in (UNIPARC if uniparc is None else uniparc).split(">")[1:]}
        self.faults = list(faults or [])
        self.urls: list[str] = []

    def __call__(self, request: Any, timeout: float = 0) -> FakeResponse:
        url = request.full_url
        self.urls.append(url)
        if self.faults:
            fault = self.faults.pop(0)
            if isinstance(fault, BaseException):
                raise fault
            raise urllib.error.HTTPError(url, fault, "fault", Message(), None)
        parsed = urllib.parse.urlparse(url)
        params = urllib.parse.parse_qs(parsed.query)
        query = params["query"][0]
        ids = query[query.index("(") + 1 : query.rindex(")")].split(" OR ")
        headers = {"X-UniProt-Release": "2026_04", "Date": "Wed, 04 Nov 2026 16:00:00 GMT"}
        if "/uniprotkb/search" in parsed.path:
            results = [self.entries[i] for i in ids if i in self.entries]
            headers["X-Total-Results"] = str(len(results))
            return FakeResponse(json.dumps({"results": results}).encode(), headers)
        records = [self.uniparc[i] for i in ids if i in self.uniparc]
        headers["X-Total-Results"] = str(len(records))
        return FakeResponse("".join(records).encode(), headers)


def client(opener: FakeUniprot) -> pb.UniprotClient:
    return pb.UniprotClient(opener=opener, sleep=lambda s: None, min_interval_s=0)


# ---------------------------------------------------------------------------------------------------------------------
# The CSV and the FASTA


class TestCsv:
    def test_the_label_row_is_not_a_record_and_the_text_is_cleaned(self) -> None:
        table = pb.parse_csv(CSV)
        assert table.rows_below_header == 24  # 23 records and PHI-base's row of column labels
        assert len(table.interactions) == 23
        first = table.interactions[0]
        assert (first.record_id, first.phi_id, first.protein_cell, first.gene, first.pathogen_species, first.pathogen_taxid) == (
            "Record 1", "PHI:3", "P26215", "PGN1", "Bipolaris zeicola", 5017,
        )
        assert first.host_species == "Zea mays" and first.host_taxid == 4577  # "Zea mays (related: maize)"
        assert first.phenotype == "unaffected pathogenicity" and first.pubmed_id == "2152162" and first.doi == "10.1105/tpc.2.12.1191"
        nbsp = next(i for i in table.interactions if i.record_id == "Record 21392")
        assert nbsp.protein_cell == "A0A034T1N5" and nbsp.pathogen_taxid == 1263550  # the no-break spaces are gone

    def test_a_taxid_that_is_not_a_number_is_recorded_as_written(self) -> None:
        by_id = {i.record_id: i for i in pb.parse_csv(CSV).interactions}
        assert by_id["Record 22753"].pathogen_taxid is None and by_id["Record 22753"].pathogen_taxid_cell == "Valsa pyri"
        assert by_id["Record 22766"].pathogen_taxid is None and by_id["Record 22766"].pathogen_taxid_cell == ""
        assert by_id["Record 950"].host_taxid is None and by_id["Record 950"].host_taxid_cell == "No host tests done"

    def test_the_raw_protein_cells_are_counted_as_the_pack_s_review_counted_them(self) -> None:
        # the pack's "10,968 protein identifiers" counts the cells as written in every row below the header: the label row's "Protein ID",
        # "no data found" and a cell with its no-break space too; here 21 cells in 24 rows, and 20 distinct texts in the 23 records
        table = pb.parse_csv(CSV)
        assert table.raw_protein_cells == 21
        assert len({i.protein_cell for i in table.interactions}) == 20

    def test_a_file_without_the_label_row_is_refused(self, tmp_path: Path) -> None:
        lines = CSV.read_text(encoding="utf-8").splitlines(keepends=True)
        (tmp_path / "no_labels.csv").write_text(lines[0] + "".join(lines[2:]), encoding="utf-8")
        with pytest.raises(ValueError, match="PHI-base's label"):
            pb.parse_csv(tmp_path / "no_labels.csv")

    def test_a_file_without_a_column_is_refused(self, tmp_path: Path) -> None:
        lines = CSV.read_text(encoding="utf-8").splitlines(keepends=True)
        (tmp_path / "renamed.csv").write_text(lines[0].replace("Host_NCBI_Taxonomy_ID", "Host_taxid") + "".join(lines[1:]), encoding="utf-8")
        with pytest.raises(ValueError, match="lacks the column"):
            pb.parse_csv(tmp_path / "renamed.csv")

    def test_a_uniprot_accession_is_recognised_by_its_shape(self) -> None:
        for good in ("P26215", "A0A034T1N5", "Q9KML4", "A0A7U2QZR2"):
            assert pb.UNIPROT_ACCESSION.match(good), good
        for bad in ("A0A060VRS3n", "W8DUB2-W8DW48", "A0A0V3MA40.1", "SSRP_XANCP", "no data found", ""):
            assert not pb.UNIPROT_ACCESSION.match(bad), bad


class TestFasta:
    def test_the_sequence_of_each_accession(self) -> None:
        sequences, stats = pb.parse_fasta(FASTA)
        assert stats.accessions == len(sequences) == 13 and stats.records >= 13
        assert sequences["P26215"].startswith("MVAYALTSML") and set(sequences["P26215"]) <= set("ACDEFGHIKLMNPQRSTVWY")

    def test_two_records_of_one_accession_must_agree(self, tmp_path: Path) -> None:
        path = tmp_path / "dup.fas"
        path.write_text(">P1#PHI:1#g#1#s#a\nMKV\n>P1#PHI:2#g#1#s#b\nMKV\n", encoding="utf-8")
        sequences, stats = pb.parse_fasta(path)
        assert sequences == {"P1": "MKV"} and (stats.records, stats.accessions) == (2, 1)
        path.write_text(">P1#PHI:1#g#1#s#a\nMKV\n>P1#PHI:2#g#1#s#b\nMKA\n", encoding="utf-8")
        with pytest.raises(ValueError, match="different sequences"):
            pb.parse_fasta(path)


# ---------------------------------------------------------------------------------------------------------------------
# The NCBI Taxonomy


class TestGroups:
    def test_pathogens_and_hosts_are_grouped_by_the_lineage(self, taxonomy: tx.Taxonomy) -> None:
        classifier = pb.TaxonClassifier(taxonomy)
        assert classifier.pathogen(5017) == ("Pezizomycotina", 5017)
        assert classifier.pathogen(5476) == ("other Fungi", 5476)
        assert classifier.pathogen(28901) == ("Bacteria", 28901)
        assert classifier.pathogen(67593) == ("Oomycota", 67593)
        assert classifier.pathogen(5664) == ("other Eukaryota", 5664)
        assert classifier.host(4577) == ("plant", "Liliopsida")
        assert classifier.host(10090) == ("animal", "Mammalia")
        assert classifier.host(7137) == ("animal", "Insecta")
        assert classifier.host(456999) == ("other", "Agaricomycetes")

    def test_a_merged_taxid_is_followed_and_a_missing_or_unknown_one_is_not_assessed(self, taxonomy: tx.Taxonomy) -> None:
        classifier = pb.TaxonClassifier(taxonomy)
        assert classifier.pathogen(914237) == ("Pezizomycotina", 2792576)  # NCBI merged it into 2792576
        assert classifier.pathogen(None) == (pb.NOT_ASSESSED, None)
        assert classifier.pathogen(200) == (pb.NOT_ASSESSED, None)  # deleted
        assert classifier.host(None) == (pb.NOT_ASSESSED, None)

    def test_a_taxonomy_that_is_not_ncbis_is_refused(self, tmp_path: Path) -> None:
        source = tmp_path / "dump"
        source.mkdir()
        (source / tx.NODES_FILE).write_text(_node(1, 1, "no rank") + _node(2, 1, "superkingdom"), encoding="utf-8")
        (source / tx.NAMES_FILE).write_text(_name(1, "root", "scientific name") + _name(2, "Something else", "scientific name"), encoding="utf-8")
        (source / tx.MERGED_FILE).write_text("", encoding="utf-8")
        (source / tx.DELNODES_FILE).write_text("", encoding="utf-8")
        (tmp_path / "work").mkdir()
        tx.build_index(lambda name: (source / name).open("rb"), tmp_path / tx.INDEX_FILE, meta={"source_sha256": "f" * 64, "snapshot_date": "x"}, work_dir=tmp_path / "work")
        with tx.Taxonomy(tmp_path / tx.INDEX_FILE) as odd, pytest.raises(ValueError, match="not the NCBI Taxonomy"):
            pb.TaxonClassifier(odd)


# ---------------------------------------------------------------------------------------------------------------------
# UniProt


class TestClient:
    def test_requests_name_at_most_100_sorted_identifiers(self) -> None:
        with pytest.raises(ValueError):
            pb.FetchRequest(pb.KIND_UNIPROTKB, tuple(f"P{n:05d}" for n in range(101)))
        with pytest.raises(ValueError):
            pb.FetchRequest(pb.KIND_UNIPROTKB, ("Q1", "P1"))
        request = pb.FetchRequest(pb.KIND_UNIPROTKB, ("P26215", "Q03456"))
        assert "accession%3A%28P26215+OR+Q03456%29" in request.url() and "format=json" in request.url()
        assert pb.FetchRequest(pb.KIND_UNIPARC, ("UPI000042BF9C",)).url().startswith("https://rest.uniprot.org/uniparc/search?")

    def test_a_busy_server_is_asked_again_and_the_answer_is_recorded_as_received(self) -> None:
        opener = FakeUniprot(faults=[503, http.client.IncompleteRead(b"x"), OSError("reset")])
        pause: list[float] = []
        c = pb.UniprotClient(opener=opener, sleep=pause.append, min_interval_s=0)
        response = c.fetch(pb.FetchRequest(pb.KIND_UNIPROTKB, ("A4I0F6",)))
        assert response.http_status == 200 and response.release == "2026_04" and response.total == 1 and response.retrieved == "2026-11-04"
        assert pause == [4.0, 8.0, 16.0] and len(opener.urls) == 4

    def test_a_refusal_is_not_asked_again_and_a_dead_server_is_an_error(self) -> None:
        opener = FakeUniprot(faults=[400])
        with pytest.raises(pb.FetchError, match="answered 400"):
            client(opener).fetch(pb.FetchRequest(pb.KIND_UNIPROTKB, ("A4I0F6",)))
        assert len(opener.urls) == 1
        down = FakeUniprot(faults=[503] * 6)
        with pytest.raises(pb.FetchError, match="after 6 attempts"):
            client(down).fetch(pb.FetchRequest(pb.KIND_UNIPROTKB, ("A4I0F6",)))

    def test_a_paged_answer_is_refused(self) -> None:
        class Paged(FakeUniprot):
            def __call__(self, request: Any, timeout: float = 0) -> FakeResponse:
                response = super().__call__(request, timeout)
                response.headers["Link"] = '<https://rest.uniprot.org/next>; rel="next"'
                return response

        with pytest.raises(pb.FetchError, match="paged"):
            client(Paged()).fetch(pb.FetchRequest(pb.KIND_UNIPROTKB, ("A4I0F6",)))

    def test_an_error_body_with_status_200_is_not_a_sequence_list(self) -> None:
        request = pb.FetchRequest(pb.KIND_UNIPARC, ("UPI000042BF9C",))
        stream_error = pb.FetchResponse(request, 200, "2026-11-04", "2026_03", "\n\nError encountered when streaming data. Please try again later.\n", None)
        with pytest.raises(pb.FetchError, match="not FASTA"):
            pb.parse_uniparc(stream_error)
        short = pb.FetchResponse(request, 200, "2026-11-04", "2026_04", UNIPARC, 2)
        with pytest.raises(pb.FetchError, match="states 2 results"):
            pb.parse_uniparc(short)
        listing = pb.FetchResponse(pb.FetchRequest(pb.KIND_UNIPROTKB, ("A4I0F6",)), 200, "2026-11-04", "2026_04", json.dumps({"results": []}), 3)
        with pytest.raises(pb.FetchError, match="states 3 results"):
            pb.parse_uniprotkb(listing)


class TestResolve:
    def test_each_kind_of_entry_gives_a_sequence_or_a_reason(self, tmp_path: Path) -> None:
        opener = FakeUniprot()
        resolution = pb.resolve_sequences(
            ["A4I0F6", "B8N558", "Q03456", "Q59PD2", "X9X9X9"], pb.FetchCache(tmp_path / "uniprot"), client(opener)
        )
        found = resolution.found
        assert found["A4I0F6"].source == pb.SOURCE_UNIPROTKB and found["A4I0F6"].origin == "UniProtKB A4I0F6" and len(found["A4I0F6"].sequence) == 168
        assert found["Q03456"].source == pb.SOURCE_UNIPROTKB
        # B8N558 was merged into A0A7U2QZR2 by UniProt: the target's sequence, said so
        assert found["B8N558"].source == pb.SOURCE_UNIPROTKB_MERGED and "A0A7U2QZR2" in found["B8N558"].origin and len(found["B8N558"].sequence) == 1254
        # Q59PD2 was deleted by UniProt ("Redundant sequence"): UniParc still holds the sequence
        assert found["Q59PD2"].source == pb.SOURCE_UNIPARC and "UPI000042BF9C" in found["Q59PD2"].origin and "Redundant sequence" in found["Q59PD2"].origin
        assert found["Q59PD2"].sequence.startswith("MSEKDLVQHYKVLKQFLAISDD")
        assert resolution.failed == {"X9X9X9": "UniProtKB has no entry for the accession"}
        assert resolution.releases == {"2026_04"}

    def test_the_answers_are_kept_and_a_second_run_opens_no_connection(self, tmp_path: Path) -> None:
        cache = pb.FetchCache(tmp_path / "uniprot")
        first = FakeUniprot()
        a = pb.resolve_sequences(["A4I0F6", "B8N558", "Q59PD2"], cache, client(first))
        # one UniProtKB request, the merge target's, the UniParc request
        assert a.requests == 3 and a.cached == 0 and len(first.urls) == 3
        assert len(list((tmp_path / "uniprot").glob("*.json"))) == 3
        second = FakeUniprot(entries=[], uniparc="")
        b = pb.resolve_sequences(["A4I0F6", "B8N558", "Q59PD2"], cache, client(second))
        assert second.urls == [] and b.requests == 0 and b.cached == 3 and b.found == a.found
        # an offline rebuild (no client) works from the cache, and says what is missing otherwise
        c = pb.resolve_sequences(["A4I0F6", "B8N558", "Q59PD2"], cache, None)
        assert c.found == a.found
        with pytest.raises(pb.FetchError, match="may not use the network"):
            pb.resolve_sequences(["Q03456"], cache, None)
        count, digest = cache.digest()
        assert count == 3 and len(digest) == 64

    def test_batches_are_sorted_and_bounded(self, tmp_path: Path) -> None:
        opener = FakeUniprot()
        pb.resolve_sequences(["Q03456", "A4I0F6", "Q03456"], pb.FetchCache(tmp_path / "u"), client(opener), batch_size=1)
        queries = [urllib.parse.parse_qs(urllib.parse.urlparse(u).query)["query"][0] for u in opener.urls]
        assert queries == ["accession:(A4I0F6)", "accession:(Q03456)"]

    def test_entries_UniProt_cannot_give_are_reasons_never_silence(self, tmp_path: Path) -> None:
        entries = [
            {"entryType": "Inactive", "primaryAccession": "P00001", "inactiveReason": {"inactiveReasonType": "MERGED", "mergeDemergeTo": ["P00002", "P00003"]}, "extraAttributes": {"uniParcId": "UPI0000000001"}},
            {"entryType": "Inactive", "primaryAccession": "P00004", "inactiveReason": {"inactiveReasonType": "DELETED", "deletedReason": "Excluded proteome"}},
            {"entryType": "Inactive", "primaryAccession": "P00005", "inactiveReason": {"inactiveReasonType": "DELETED", "deletedReason": "Redundant sequence"}, "extraAttributes": {"uniParcId": "UPI0000000005"}},
            {"entryType": "Inactive", "primaryAccession": "P00006", "inactiveReason": {"inactiveReasonType": "MERGED", "mergeDemergeTo": ["P00007"]}},
            {"entryType": "UniProtKB unreviewed (TrEMBL)", "primaryAccession": "P00008", "sequence": {"value": ""}},
            {"entryType": "Inactive", "primaryAccession": "P00009", "inactiveReason": {"inactiveReasonType": "MERGED", "mergeDemergeTo": ["P00010"]}},
            {"entryType": "Inactive", "primaryAccession": "P00010", "inactiveReason": {"inactiveReasonType": "DELETED", "deletedReason": "Redundant sequence"}, "extraAttributes": {"uniParcId": "UPI000042BF9C"}},
        ]
        resolution = pb.resolve_sequences(
            ["P00001", "P00004", "P00005", "P00006", "P00008", "P00009"], pb.FetchCache(tmp_path / "u"), client(FakeUniprot(entries=entries))
        )
        # P00009 was merged into P00010, which UniProt then deleted: UniParc's sequence, the origin telling both steps
        assert set(resolution.found) == {"P00009"} and resolution.found["P00009"].source == pb.SOURCE_UNIPARC
        assert resolution.found["P00009"].origin == "UniParc UPI000042BF9C (UniProtKB deleted the entry: Redundant sequence; P00009 was merged into P00010)"
        assert "split the entry into 2 entries (P00002, P00003)" in resolution.failed["P00001"]
        assert resolution.failed["P00004"] == "UniProtKB deleted the entry (Excluded proteome) and names no UniParc record"
        assert "UniParc has no sequence for UPI0000000005" in resolution.failed["P00005"]  # the stand-in holds the one record the real fixture has
        assert resolution.failed["P00006"] == "UniProtKB has no entry for P00007"
        assert resolution.failed["P00008"] == "the UniProtKB entry holds no sequence"


# ---------------------------------------------------------------------------------------------------------------------
# The build


@pytest.fixture
def pins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    """The three pinned files replaced by the fixture's (their size and sha256), and a downloader that copies them."""
    licence = tmp_path / "source" / "LICENSE"
    licence.parent.mkdir()
    licence.write_text("Attribution 4.0 International (a stand-in for the licence text)\n", encoding="utf-8")
    sources = {"csv": CSV, "fasta": FASTA, "licence": licence}
    made = {
        key: PinnedFile(name, f"https://example.invalid/{name}", path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest())
        for key, name, path in (("csv", pb.RELEASE_CSV.name, CSV), ("fasta", pb.RELEASE_FASTA.name, FASTA), ("licence", pb.LICENCE_FILE.name, licence))
    }
    monkeypatch.setattr(pb, "RELEASE_CSV", made["csv"])
    monkeypatch.setattr(pb, "RELEASE_FASTA", made["fasta"])
    monkeypatch.setattr(pb, "LICENCE_FILE", made["licence"])
    monkeypatch.setattr(pb, "PINNED_FILES", (made["csv"], made["fasta"], made["licence"]))
    return sources


def fake_download(sources: dict[str, Path]):
    by_url = {pin.url: sources[key] for key, pin in (("csv", pb.RELEASE_CSV), ("fasta", pb.RELEASE_FASTA), ("licence", pb.LICENCE_FILE))}
    calls: list[str] = []

    def fetch(url: str, target: Path) -> tuple[int, str]:
        calls.append(url)
        data = by_url[url].read_bytes()
        target.write_bytes(data)
        return len(data), hashlib.sha256(data).hexdigest()

    fetch.calls = calls  # type: ignore[attr-defined]
    return fetch


#: What the fixture must give, counted by hand from its 23 records (Record 1 ... Record 22766; see the fixture's README).
EXPECTED = {
    "csv_rows_below_header": 24,
    "csv_interactions": 23,
    "csv_interactions_no_protein": 1,
    "csv_interactions_bad_protein_id": 2,
    "csv_interactions_without_pathogen_taxid": 2,
    "csv_uniprot_accessions": 17,
    "csv_species_names": 19,
    "fasta_accessions": 13,
    "fasta_accessions_not_in_csv": 0,
    "interactions_pathogen_Pezizomycotina": 11,
    "interactions_pathogen_Bacteria": 5,
    "interactions_pathogen_other_Fungi": 1,
    "interactions_pathogen_Oomycota": 2,
    "interactions_pathogen_other_Eukaryota": 2,
    "interactions_pathogen_not_assessed": 2,
    "interactions_host_plant": 11,
    "interactions_host_animal": 10,
    "interactions_host_other": 1,
    "interactions_host_not_assessed": 1,
    "pezizomycotina_species_names": 8,
    "pezizomycotina_uniprot_accessions": 8,
}


@pytest.fixture
def diamond(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """DIAMOND 2.2.8 as a stand-in: ``makedb`` writes a file that names its input."""
    built: list[str] = []
    monkeypatch.setattr(pb, "diamond_problem", lambda: None)
    monkeypatch.setattr(pb, "diamond_binary", lambda: "/bin/diamond")
    monkeypatch.setattr(pb, "diamond_version", lambda limit: "2.2.8")

    def makedb(faa: Path, prefix: Path, threads: int) -> None:
        built.append(faa.name)
        prefix.with_suffix(".dmnd").write_bytes(b"dmnd:" + faa.read_bytes()[:64])

    monkeypatch.setattr(pb, "_makedb", makedb)
    return built


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An asset root, with the synthetic taxonomy as the one the package pins (a build records the taxonomy it read, the pre-flight compares)."""
    path = tmp_path / "phibase"
    monkeypatch.setenv("FUNSUITE_PHIBASE_DIR", str(path))
    monkeypatch.setattr(taxdump_db, "ARCHIVE", PinnedFile("synthetic", "https://example.invalid/synthetic", 0, "f" * 64))
    return path


def build(root: Path, pins: dict[str, Path], taxonomy: tx.Taxonomy, opener: FakeUniprot | None = None, **kwargs: Any) -> dict[str, Any]:
    kwargs.setdefault("fetch", fake_download(pins))
    kwargs.setdefault("client", client(opener or FakeUniprot()))
    kwargs.setdefault("pinned_counts", EXPECTED)
    return pb.build_database(root, taxonomy=taxonomy, threads=2, **kwargs)


class TestBuild:
    def test_the_counts_the_fixture_gives(self, taxonomy: tx.Taxonomy) -> None:
        table = pb.parse_csv(CSV)
        sequences, stats = pb.parse_fasta(FASTA)
        pb.annotate_taxa(table.interactions, pb.TaxonClassifier(taxonomy))
        measured = pb.measure_counts(table, stats, sequences)
        assert {key: measured[key] for key in EXPECTED} == EXPECTED

    def test_three_databases_the_metadata_and_the_list_of_what_has_no_protein(self, root: Path, pins: dict[str, Path], diamond: list[str], taxonomy: tx.Taxonomy) -> None:
        manifest = build(root, pins, taxonomy)
        assert diamond == ["phibase.faa", "phibase_plant.faa", "phibase_animal.faa"]

        def ids(name: str) -> list[str]:
            return [line[1:] for line in (root / name).read_text(encoding="utf-8").splitlines() if line.startswith(">")]

        everyone = ids("phibase.faa")
        assert len(everyone) == 17 and everyone == sorted(everyone)
        plant, animal = ids("phibase_plant.faa"), ids("phibase_animal.faa")
        assert set(plant) == {"A0A194VAV4", "G4NEB8", "P0CU91", "P26215", "Q02039", "Q6Q475", "Q870A3", "A0A0D2XJY4", "B8N558"}
        assert set(animal) == {"O59897", "P0CZ04", "Q59PD2", "A4I0F6", "Q03456", "A0A034T1N5", "Q870A3", "A0A0D2XJY4"}
        assert set(plant) & set(animal) == {"Q870A3", "A0A0D2XJY4"}  # host_dual: in both partitions
        assert set(everyone) - set(plant) - set(animal) == {"O59928", "P41388"}  # a fungus as the host, and no host tested: the whole set only
        refs = pb.installed_references(["Q870A3", "P26215", "O59928", "B8N558", "Q59PD2"], root)
        dual = refs["Q870A3"]
        assert dual["host_dual"] is True and dual["partitions"] == ["all", "plant", "animal"] and dual["sequence_source"] == pb.SOURCE_FASTA
        assert [(i["host_kingdom"], i["host_class"], i["phenotype"]) for i in dual["interactions"]] == [
            ("animal", "Mammalia", "reduced virulence"),
            ("plant", "Magnoliopsida", "increased virulence (hypervirulence)"),
        ]
        assert dual["interactions"][0]["pathogen_group"] == "Pezizomycotina" and dual["pathogen_taxids"] == [5507] and dual["pathogen_species"] == ["Fusarium oxysporum"]
        assert refs["P26215"]["partitions"] == ["all", "plant"] and refs["P26215"]["host_dual"] is False
        assert refs["O59928"]["partitions"] == ["all"] and refs["O59928"]["interactions"][0]["host_kingdom"] == "other"
        assert refs["B8N558"]["sequence_source"] == pb.SOURCE_UNIPROTKB_MERGED and refs["Q59PD2"]["sequence_source"] == pb.SOURCE_UNIPARC
        # the merged taxid is followed and written both ways
        merged = pb.installed_references(["Q02039"], root)["Q02039"]["interactions"][0]
        assert (merged["pathogen_taxid"], merged["pathogen_taxid_current"], merged["pathogen_group"]) == (914237, 2792576, "Pezizomycotina")
        # every record that has no protein is listed with its reason
        skipped = [line.split("\t") for line in (root / "phibase.skipped.tsv").read_text(encoding="utf-8").splitlines()]
        assert skipped[0] == ["record_id", "phi_id", "protein_id", "pathogen_species", "pathogen_group", "reason"]
        by_record = {row[0]: row for row in skipped[1:]}
        assert set(by_record) == {"Record 236", "Record 4640", "Record 20173"}
        assert by_record["Record 236"][5] == pb.REASON_NO_ACCESSION and by_record["Record 236"][4] == "Pezizomycotina"
        assert by_record["Record 4640"][5] == "ProteinID is not a UniProtKB accession ('W8DUB2-W8DW48')"
        # the manifest
        assert manifest["release"] == "4.19" and manifest["release_tag"] == "PHIbase_release_v4.19" and manifest["diamond_version"] == "2.2.8"
        assert manifest["interactions"]["total"] == 23 and manifest["interactions"]["indexed"] == 20
        assert manifest["interactions"]["skipped"] == {
            pb.REASON_NO_ACCESSION: 1,
            "ProteinID is not a UniProtKB accession ('A0A060VRS3n')": 1,
            "ProteinID is not a UniProtKB accession ('W8DUB2-W8DW48')": 1,
        }
        assert manifest["proteins"]["by_sequence_source"] == {"phibase_fasta": 13, "uniparc": 1, "uniprotkb": 2, "uniprotkb_merged": 1}
        assert manifest["partitions"]["all"]["proteins"] == 17 and manifest["partitions"]["plant"]["proteins"] == 9 and manifest["partitions"]["animal"]["proteins"] == 8
        assert manifest["partitions"]["animal"]["host_dual_proteins"] == 2 and manifest["proteins"]["host_dual"] == 2
        assert manifest["pezizomycotina"]["interactions"] == 11 and manifest["pezizomycotina"]["mammalian_host_interactions"] == 2
        assert manifest["fetch"]["uniprot_releases"] == ["2026_04"] and manifest["fetch"]["unresolved"] == {} and manifest["fetch"]["cache_files"] == 3
        assert manifest["taxonomy"]["source_name"] == "synthetic" and manifest["grouping"]["method"] == "funsuite-heuristic:phibase-taxon-groups"
        assert manifest["files"] == [pb.source_record(pin) for pin in pb.PINNED_FILES]
        assert set(manifest["built_files"]) == set(pb.DATABASE_FILES.values())
        assert json.loads((root / "manifest.json").read_text(encoding="utf-8")) == manifest
        assert not [p for p in root.iterdir() if p.name.startswith(".build-")]

    def test_the_pre_flight_sizes_every_file_and_setup_compares_every_sha256(self, root: Path, pins: dict[str, Path], diamond: list[str], taxonomy: tx.Taxonomy) -> None:
        assert check_tool_health("phibase")["ready"] is False and "not installed" in check_tool_health("phibase")["errors"][0]
        build(root, pins, taxonomy)
        health = check_tool_health("phibase")
        assert health["ready"] is True and health["proteins"] == 17 and health["release"] == "4.19" and health["diamond_version"] == "2.2.8"
        assert pb.phibase_deep_problems() == [] and DEEP_SHA256_CHECKS["phibase"]() == []
        # a damaged file of the same size passes the run's check and fails setup's
        path = root / "phibase.faa"
        data = path.read_bytes()
        damaged = data[:-4] + b"XXX\n"
        assert damaged != data and len(damaged) == len(data)
        path.write_bytes(damaged)
        assert check_tool_health("phibase")["ready"] is True
        assert any("does not match the sha256" in p and "phibase.faa" in p for p in pb.phibase_deep_problems())
        # a truncated file fails the run's check, naming the setup command
        path.write_bytes(data[:-10])
        health = check_tool_health("phibase")
        assert health["ready"] is False and "phibase.faa is not the file its manifest records" in health["errors"][0] and "funsuite setup --tools phibase" in health["errors"][0]
        path.unlink()
        assert "phibase.faa is missing" in check_tool_health("phibase")["errors"][0]

    def test_a_different_diamond_or_builder_or_taxonomy_fails_the_pre_flight(self, root: Path, pins: dict[str, Path], diamond: list[str], taxonomy: tx.Taxonomy, monkeypatch: pytest.MonkeyPatch) -> None:
        manifest = build(root, pins, taxonomy)
        monkeypatch.setattr(pb, "diamond_version", lambda limit: "2.3.0")
        health = check_tool_health("phibase")
        assert health["ready"] is False and "built with DIAMOND 2.2.8" in health["errors"][0] and "is 2.3.0" in health["errors"][0]
        monkeypatch.setattr(pb, "diamond_version", lambda limit: "2.2.8")
        assert check_tool_health("phibase")["ready"] is True
        # a manifest that was built by another builder, or from another taxonomy, or that names another release
        for change, needle in (
            ({"builder_version": "0"}, "builder version 0"),
            ({"release": "4.18"}, "is not release 4.19"),
            ({"release_commit": "0" * 40}, "is not release 4.19"),
            ({"taxonomy": {**manifest["taxonomy"], "source_sha256": "0" * 64}}, "another NCBI Taxonomy"),
        ):
            (root / "manifest.json").write_text(json.dumps({**manifest, **change}), encoding="utf-8")
            health = check_tool_health("phibase")
            assert health["ready"] is False and needle in " ".join(health["errors"]), (change, health["errors"])
        (root / "manifest.json").write_text("{", encoding="utf-8")
        assert "cannot be read" in check_tool_health("phibase")["errors"][0]

    def test_a_rebuild_is_offline_and_byte_for_byte_the_same(self, root: Path, pins: dict[str, Path], diamond: list[str], taxonomy: tx.Taxonomy, tmp_path: Path) -> None:
        first = build(root, pins, taxonomy)
        files = {name: (root / name).read_bytes() for name in (*pb.DATABASE_FILES.values(), "manifest.json")}
        opener = FakeUniprot(entries=[], uniparc="")
        download = fake_download(pins)
        second = build(root, pins, taxonomy, opener=opener, fetch=download)
        assert opener.urls == [] and download.calls == []  # the cached downloads and answers served the rebuild
        assert second["fetch"]["requests_sent"] == 0 and second["fetch"]["answers_from_cache"] == 3 and second["fetch"]["network_used"] is False
        again = {name: (root / name).read_bytes() for name in (*pb.DATABASE_FILES.values(), "manifest.json")}
        assert {k: v for k, v in again.items() if k != "manifest.json"} == {k: v for k, v in files.items() if k != "manifest.json"}
        assert {k: v for k, v in second.items() if k not in ("fetch", "build_seconds")} == {k: v for k, v in first.items() if k not in ("fetch", "build_seconds")}
        # with no client at all
        third = build(root, pins, taxonomy, client=None, fetch=download)
        assert third["fetch"]["cache_sha256"] == first["fetch"]["cache_sha256"]

    def test_files_that_do_not_reproduce_the_pinned_counts_build_nothing(self, root: Path, pins: dict[str, Path], diamond: list[str], taxonomy: tx.Taxonomy) -> None:
        with pytest.raises(pb.CountMismatch, match=r"csv_interactions: 23, pinned 24122.*interactions_pathogen_Pezizomycotina: 11, pinned 8643"):
            build(root, pins, taxonomy, pinned_counts=pb.PINNED_COUNTS)
        assert not (root / "manifest.json").exists() and diamond == []
        with pytest.raises(pb.CountMismatch, match="fasta_accessions: 13, pinned 14"):
            build(root, pins, taxonomy, pinned_counts={**EXPECTED, "fasta_accessions": 14})

    def test_a_download_that_is_not_the_pinned_file_is_refused(self, root: Path, pins: dict[str, Path], diamond: list[str], taxonomy: tx.Taxonomy) -> None:
        good = fake_download(pins)

        def corrupt(url: str, target: Path) -> tuple[int, str]:
            size, digest = good(url, target)
            if url == pb.RELEASE_CSV.url:
                target.write_bytes(target.read_bytes() + b"x")
                return size + 1, digest
            return size, digest

        with pytest.raises(PinMismatch, match="is not the file this package pins"):
            build(root, pins, taxonomy, fetch=corrupt)
        assert not (root / "manifest.json").exists()
        assert not [p for p in (root / "cache" / "downloads").iterdir() if p.name == pb.RELEASE_CSV.name]

    def test_an_unresolvable_protein_is_listed_with_its_reason_and_never_dropped(self, root: Path, pins: dict[str, Path], diamond: list[str], taxonomy: tx.Taxonomy) -> None:
        entries = [e for e in ENTRIES if e["primaryAccession"] != "Q03456"]  # UniProt gives no entry for Q03456
        manifest = build(root, pins, taxonomy, opener=FakeUniprot(entries=entries), pinned_counts={})
        assert manifest["interactions"]["indexed"] == 19 and manifest["proteins"]["indexed"] == 16
        assert manifest["fetch"]["unresolved"] == {"Q03456": "UniProtKB has no entry for the accession"}
        assert manifest["interactions"]["skipped"]["UniProtKB has no entry for the accession"] == 1
        rows = (root / "phibase.skipped.tsv").read_text(encoding="utf-8")
        assert "Record 11347\tPHI:8065\tQ03456\tPseudomonas aeruginosa\tBacteria\tUniProtKB has no entry for the accession" in rows

    def test_a_sequence_with_an_internal_stop_is_skipped_with_the_reason(self, root: Path, pins: dict[str, Path], diamond: list[str], taxonomy: tx.Taxonomy) -> None:
        entries = [json.loads(json.dumps(e)) for e in ENTRIES]
        next(e for e in entries if e["primaryAccession"] == "Q03456")["sequence"]["value"] = "MKV*LL"
        manifest = build(root, pins, taxonomy, opener=FakeUniprot(entries=entries), pinned_counts={})
        assert manifest["proteins"]["indexed"] == 16
        assert any(reason.startswith(pb.REASON_UNUSABLE_SEQUENCE) for reason in manifest["interactions"]["skipped"])

    def test_bootstrap_keeps_a_complete_installation_and_refuses_another_taxonomy(
        self, root: Path, pins: dict[str, Path], diamond: list[str], taxonomy: tx.Taxonomy, taxonomy_index: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setenv("FUNSUITE_TAXDUMP_DIR", str(taxonomy_index.parent))
        monkeypatch.setattr(taxdump_db, "ARCHIVE", PinnedFile("taxdmp_other.zip", "https://example.invalid/other", 0, "0" * 64))
        with pytest.raises(RuntimeError, match="is not the snapshot this package pins"):
            pb.bootstrap_phibase()
        monkeypatch.setattr(taxdump_db, "ARCHIVE", PinnedFile("synthetic", "https://example.invalid/synthetic", 0, "f" * 64))
        build(root, pins, taxonomy)
        assert pb.bootstrap_phibase() == root
        assert "present in" in capsys.readouterr().out
        # a file damaged since (same size) is built again from the cached downloads, with no connection (the excerpt has its own counts)
        monkeypatch.setattr(pb, "PINNED_COUNTS", EXPECTED)
        good = (root / "phibase.faa").read_bytes()
        (root / "phibase.faa").write_bytes(good[:-4] + b"XXX\n")
        monkeypatch.setattr(pb, "download", lambda url, target: (_ for _ in ()).throw(AssertionError("a connection was opened")))
        real = pb.UniprotClient
        monkeypatch.setattr(pb, "UniprotClient", lambda: real(opener=FakeUniprot(entries=[], uniparc=""), sleep=lambda s: None, min_interval_s=0))
        assert pb.bootstrap_phibase() == root
        assert (root / "phibase.faa").read_bytes() == good and "damaged" in capsys.readouterr().out


@pytest.mark.integration
def test_the_real_diamond_builds_and_searches_the_three_databases(root: Path, pins: dict[str, Path], taxonomy: tx.Taxonomy) -> None:
    """The DIAMOND of ``funsuite-mibig-blast`` (``FUNSUITE_MIBIG_BLAST_ENV``) builds the databases of the fixture, and a protein finds itself in
    each partition that holds it and in none that does not."""
    import subprocess

    problem = pb.diamond_problem()
    if problem:
        pytest.skip(f"DIAMOND is not available: {problem}")
    manifest = build(root, pins, taxonomy)
    assert manifest["diamond_version"] == pb.diamond_version(pb.TimeLimit.probe("test"))
    query = root / "query.faa"
    query.write_text("".join(f">{a}\n{_sequence(root, a)}\n" for a in ("Q870A3", "P26215", "A4I0F6")), encoding="utf-8")
    found = {}
    for partition in pb.PARTITIONS:
        out = subprocess.run(
            [pb.diamond_binary(), "blastp", "--db", str(root / pb.database_files(partition)["dmnd"]), "--query", str(query), "--outfmt", "6", "qseqid", "sseqid", "pident",
             "--max-target-seqs", "1", "--threads", "2", "--quiet"],
            capture_output=True, text=True, check=True,
        ).stdout.split()
        found[partition] = dict(zip(out[0::3], out[1::3], strict=True))
    assert found["all"] == {"Q870A3": "Q870A3", "P26215": "P26215", "A4I0F6": "A4I0F6"}
    assert set(found["plant"]) == {"Q870A3", "P26215"} and set(found["animal"]) == {"Q870A3", "A4I0F6"}  # dual host; plant only; animal only


def _sequence(root: Path, accession: str) -> str:
    lines = (root / "phibase.faa").read_text(encoding="utf-8").splitlines()
    return lines[lines.index(f">{accession}") + 1]


# ---------------------------------------------------------------------------------------------------------------------
# The wiring


class TestSetupWiring:
    def test_phibase_is_a_setup_tool_that_reads_the_taxonomy_and_uses_the_diamond_env(self) -> None:
        step = SETUP_STEP_BY_TOOL["phibase"]
        assert step.requires == ("taxdump",) and step.helpers == ("mibig_blast",) and step.env is None and not step.licensed
        assert "phibase" in KNOWN_TOOLS
        plan = [s.tool for s in setup_plan(["phibase"])]
        assert plan.index("taxdump") < plan.index("phibase")

    def test_the_phibase_annotator_reads_it_so_the_pre_flight_of_bgc_annotate_verifies_it(self) -> None:
        # T679 built the annotator and, with it, the tool is in the pre-flight of BGC Annotate (and the taxonomy that gives its genus verdicts)
        from funsuite_bgc_np.pipeline_steps import BGC_ANNOTATE

        tools = required_tools_for_step(BGC_ANNOTATE)
        assert "phibase" in tools and "taxdump" in tools
        assert "phibase" not in required_tools_for_step(BGC_ANNOTATE, annotators=["antismash_harvest"])

    def test_the_asset_root_is_resolved_by_the_one_helper(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        monkeypatch.delenv("FUNSUITE_PHIBASE_DIR", raising=False)
        assert pb.phibase_root() == (REPO_ROOT / "third_party" / "phibase").resolve()
        monkeypatch.setenv("FUNSUITE_PHIBASE_DIR", str(tmp_path / "elsewhere"))
        assert pb.phibase_root() == (tmp_path / "elsewhere").resolve()
        assert "FUNSUITE_PHIBASE_DIR names this directory" in " ".join(check_tool_health("phibase")["errors"])

    def test_the_databases_are_named_per_partition(self) -> None:
        assert [pb.database_files(p) for p in pb.PARTITIONS] == [
            {"faa": "phibase.faa", "dmnd": "phibase.dmnd"},
            {"faa": "phibase_plant.faa", "dmnd": "phibase_plant.dmnd"},
            {"faa": "phibase_animal.faa", "dmnd": "phibase_animal.dmnd"},
        ]
        with pytest.raises(ValueError):
            pb.database_files("mammal")

    def test_the_pins_are_the_files_read_on_2026_11_04(self) -> None:
        assert pb.RELEASE_COMMIT in pb.RELEASE_CSV.url and pb.RELEASE_COMMIT in pb.RELEASE_FASTA.url and pb.RELEASE_COMMIT in pb.LICENCE_FILE.url
        assert (pb.RELEASE_CSV.size, pb.RELEASE_CSV.sha256) == (40398816, "465082bd2d8091f6a0d9546eac6ac8d780253b1c8d1957f47a0fac7a7d9b33dd")
        assert (pb.RELEASE_FASTA.size, pb.LICENCE_FILE.size) == (5947871, 18650)
        # the card's figures that the file reproduces exactly (docs/phibase.md has the reading that gives the rest)
        assert pb.PINNED_COUNTS["csv_rows_below_header"] == 24123 and pb.PINNED_COUNTS["csv_raw_protein_cells"] == 10968


class TestDocumentation:
    def test_the_variable_the_licence_and_the_card_are_documented(self) -> None:
        for document in ("docs/setup_assets.md", "CLAUDE.md"):
            text = (REPO_ROOT / document).read_text(encoding="utf-8")
            assert "`FUNSUITE_PHIBASE_DIR`" in text and "third_party/phibase" in text, document
        notice = (REPO_ROOT / "NOTICE").read_text(encoding="utf-8")
        licences = (REPO_ROOT / "docs" / "third_party_licenses.md").read_text(encoding="utf-8")
        for text in (notice, licences):
            assert "PHI-base" in text and "CC BY 4.0" in text and "gkae1084" in text
        spec = (REPO_ROOT / "docs" / "phibase.md").read_text(encoding="utf-8")
        for needle in ("PHIbase_release_v4.19", pb.RELEASE_COMMIT, pb.RELEASE_CSV.sha256, pb.RELEASE_FASTA.sha256, "host_dual", "phibase_plant", "T679", "T700"):
            assert needle in spec, needle
        for key, value in pb.PINNED_COUNTS.items():
            assert f"`{key}`" in spec and f"{value:,}" in spec or value < 1000, key

    def test_the_fixture_is_licensed_and_its_origin_is_stated(self) -> None:
        readme = (FIXTURE / "README.md").read_text(encoding="utf-8")
        assert "CC BY 4.0" in readme and pb.RELEASE_COMMIT in readme and "trim_phibase_fixture.py" in readme
