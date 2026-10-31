"""The fungal MIBiG 5.0rc1 reference set of ``reference_homology`` (T491; board decision 58, U4; ``docs/bgc_annotate.md`` §9, §17).

``funsuite setup --tools refhits`` (:mod:`funsuite_bgc_np.refhits_db`) builds the MIBiG database from the active entries of the
pre-release archive ``mibig_json_5.0rc1.tar.bz2`` whose taxon has Fungi in its lineage (the pinned NCBI Taxonomy of the
``taxdump`` setup tool): the entries whose loci MIBiG 4.0 recorded take their proteins from the 4.0 FASTA, the others are
translated from NCBI nuccore records (:mod:`funsuite_bgc_np.ncbi_nuccore`), and the result must equal the committed content
manifest ``resources/refhits/mibig_5.0rc1_fungi.tsv``.

The data are real (``tests/fixtures/refhits/``, README there): six entries of the real 5.0rc1 archive, the NCBI records the
E-utilities returned for two of them and for FmqA's cluster, and the MIBiG 4.0 files of the T270 fixture. The unit tier reads no
network: the fetcher is a stand-in that serves those records, and the taxonomy is a small index in NCBI's dump format with the
real taxids and names of the six entries (lineages shortened between the phylum and the taxon). The real numbers (452 entries,
3,999 + 274 proteins) are in the card's Outcome; ``test_the_committed_manifest_is_the_real_one`` pins their shape.
"""

from __future__ import annotations

import dataclasses
import hashlib
import io
import json
import re
import shutil
import tarfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

from funsuite_bgc_np import ncbi_nuccore as nn
from funsuite_bgc_np import refhits_db as refdb
from funsuite_bgc_np import taxonomy as tx
from funsuite_bgc_np.setup_tools import SETUP_STEP_BY_TOOL, required_tools_for_step, setup_plan

from refhits_mibig_testkit import ARCHIVE_SHA, CONTENT, FASTA4, FIXTURE, JSON4, JSON5, REPO_ROOT, Ncbi, build_taxonomy_index


@pytest.fixture(scope="module")
def taxonomy_index(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_taxonomy_index(tmp_path_factory.mktemp("taxonomy"))


@pytest.fixture
def taxonomy(taxonomy_index: Path):
    with tx.Taxonomy(taxonomy_index) as opened:
        yield opened


def _tar_with(path: Path, changes: dict[str, dict]) -> Path:
    """A copy of the 4.0 JSON archive with members rewritten by ``changes`` (accession -> a function of nothing: the new JSON)."""
    out = path.parent / "changed_4.0.tar.gz"
    with tarfile.open(JSON4) as source, tarfile.open(out, "w:gz") as target:
        for member in source:
            handle = source.extractfile(member)
            data = handle.read() if handle else b""
            accession = Path(member.name).stem
            if accession in changes:
                data = json.dumps(changes[accession]).encode("utf-8")
                member.size = len(data)
            target.addfile(member, io.BytesIO(data) if member.isfile() else None)
    return out


def _entry4(accession: str) -> dict:
    with tarfile.open(JSON4) as source:
        return json.load(source.extractfile(f"mibig_json_4.0/{accession}.json"))


@pytest.fixture
def selection(taxonomy) -> refdb.MibigSelection:
    return refdb.read_mibig(JSON5, JSON4, FASTA4, taxonomy, Ncbi(), {"BGC0003175": ["PV026309.1"]})


# --------------------------------------------------------------------------------------------------------------------
# The pins and the scope


class TestThePins:
    def test_the_release_candidate_is_pinned_and_flagged_as_a_pre_release(self):
        assert refdb.MIBIG.release == "5.0rc1 (pre-release)" and refdb.MIBIG_RELEASE == "5.0rc1"
        assert [p.name for p in refdb.MIBIG.files] == ["mibig_json_5.0rc1.tar.bz2", "mibig_json_4.0.tar.gz", "mibig_prot_seqs_4.0.fasta"]
        rc1 = refdb.MIBIG_JSON_5
        assert (rc1.size, rc1.sha256) == (701537, "a808260291d8c7f2b097a2facbd085615cea6db17996eac656306c80bc2316fc")
        assert rc1.url == "https://dl.secondarymetabolites.org/mibig/mibig_json_5.0rc1.tar.bz2"
        assert refdb.TAXON_SCOPE_RECORD["mibig"].startswith("Fungi (NCBI taxid 4751") and "pre-release" in refdb.TAXON_SCOPE_RECORD["mibig"]
        assert refdb.REFERENCE_TAXON_SCOPE["mibig"] == [refdb.FUNGI_TAXID] == [4751]
        assert refdb.BUILDER_VERSION == "4"

    def test_the_4_0_files_are_the_gold_sets_pins(self):
        gold = (REPO_ROOT / "tests" / "fixtures" / "annotation" / "make_gold_set.py").read_text(encoding="utf-8")
        for pinned in (refdb.MIBIG_JSON_4, refdb.MIBIG_FASTA_4):
            assert pinned.sha256 in gold and str(pinned.size) in gold and pinned.url.split("?")[0].rsplit("/", 1)[1] in gold

    def test_the_refhits_setup_step_requires_the_taxonomy_and_orders_it_first(self):
        assert SETUP_STEP_BY_TOOL["refhits"].requires == ("taxdump",) and SETUP_STEP_BY_TOOL["refhits"].helpers == ("mibig_blast",)
        plan = [step.tool for step in setup_plan(["refhits"])]
        assert plan.index("taxdump") < plan.index("refhits")

    def test_the_run_verifies_the_taxonomy_index_since_t437_reads_it(self):
        tools = required_tools_for_step("bgc_annotate", annotators=["reference_homology"])
        assert tools == ["refhits", "enzyme", "taxdump", "curated_bgc"]  # enzyme (T489) checks its EC numbers; the taxon relation of each hit (T437) reads the taxonomy index; curated_bgc (T598) holds the FunBGCs entries' genes


# --------------------------------------------------------------------------------------------------------------------
# The selection of entries and their proteins


class TestTheSelection:
    def test_active_entries_with_fungi_in_the_lineage_are_kept_and_the_rest_counted(self, selection):
        stats = selection.stats
        assert stats.records == 6 and sorted(e.accession for e in selection.entries) == ["BGC0000355", "BGC0003175", "BGC0003307"]
        assert stats.details["entries_by_status"] == {"active": 4, "pending": 1, "retired": 1}
        assert stats.details["fungal_entries_by_status"] == {"active": 3, "pending": 1, "retired": 1}
        assert stats.left_out == {
            "entry of a taxon outside Fungi (active)": 1,  # BGC0000016, Streptomyces nodosus
            "fungal entry pending in MIBiG 5.0rc1": 1,  # BGC0003024
            "fungal entry retired in MIBiG 5.0rc1 (T439 will index it as weak_similarity only)": 1,  # BGC0001613
        }

    def test_an_entry_with_mibig_4_0s_loci_takes_its_proteins_from_the_4_0_fasta(self, selection):
        entry = {e.accession: e for e in selection.entries}["BGC0000355"]
        assert entry.protein_source == refdb.SOURCE_FASTA_4 and entry.record == () and len(entry.sequences) == 5
        assert entry.loci == (("CM000174.1", 3010494, 3035305),) and entry.version == "5"
        refs = {r.ref_id: r for r in selection.references if r.meta["mibig_accession"] == "BGC0000355"}
        assert sorted(refs) == [f"BGC0000355:EAL890{n}.1" for n in (45, 46, 47, 48, 49)]
        fmqa = refs["BGC0000355:EAL89049.1"].meta
        assert fmqa["mibig_category"] == ["Scaffold biosynthesis"] and fmqa["experimental"] is True
        assert fmqa["taxon_is_fungal"] is True and fmqa["taxon_id"] == "330879" and fmqa["organism"] == "Aspergillus fumigatus Af293"
        assert fmqa["release"] == "5.0rc1 (pre-release)" and fmqa["database"] == "MIBiG"
        assert fmqa["source_details"]["protein_source"] == refdb.SOURCE_FASTA_4 and fmqa["source_details"]["mibig_status"] == "active"
        assert fmqa["source_details"]["gene_id"] == "AFUA_6G12080" and fmqa["source_details"]["mibig_entry_version"] == "5"
        assert refs["BGC0000355:EAL89049.1"].accessions == ("AFUA_6G12080", "EAL89049.1")

    def test_an_entry_new_in_5_0rc1_is_translated_from_its_ncbi_record(self, selection):
        entries = {e.accession: e for e in selection.entries}
        gliotoxin = entries["BGC0003307"]
        assert gliotoxin.protein_source == refdb.SOURCE_NUCCORE and gliotoxin.record == ("AY838877.1",) and len(gliotoxin.sequences) == 12
        refs = {r.ref_id: r for r in selection.references if r.meta["mibig_accession"] == "BGC0003307"}
        glip = refs["BGC0003307:AAW03307.1"].meta  # the NRPS gliP of the gliotoxin cluster (GliP)
        assert glip["name"] == "GliP" and glip["source_details"]["gene_id"] == "gliP" and glip["taxon_is_fungal"] is True
        # MIBiG 5.0rc1 records no gene function for this entry: a reference with a name, no category, no experiment
        assert glip["mibig_category"] == [] and glip["experimental"] is False and glip["function"] is None
        assert glip["source_details"]["protein_source"] == refdb.SOURCE_NUCCORE and glip["accession"] == "AAW03307.1"
        assert len(refs["BGC0003307:AAW03307.1"].sequence) > 2000

    def test_an_accession_with_no_version_is_fetched_at_the_pinned_version_when_the_manifest_has_one(self, taxonomy):
        pinned = Ncbi()
        found = refdb.read_mibig(JSON5, JSON4, FASTA4, taxonomy, pinned, {"BGC0003175": ["PV026309.1"]})
        assert ("PV026309.1", None, None) in pinned.asked and ("PV026309", None, None) not in pinned.asked
        latest = Ncbi()
        again = refdb.read_mibig(JSON5, JSON4, FASTA4, taxonomy, latest)
        assert ("PV026309", None, None) in latest.asked
        entry = {e.accession: e for e in found.entries}["BGC0003175"]
        assert entry.record == ("PV026309.1",) and entry.loci == (("PV026309", 0, 0),) and len(entry.sequences) == 10
        assert [e.row() for e in found.entries] == [e.row() for e in again.entries]

    def test_the_ncbi_route_reproduces_mibig_4_0s_own_proteins(self, taxonomy, tmp_path):
        """FmqA's cluster (BGC0000355) with its 4.0 locus made different: the 5.0rc1 locus is then 'not 4.0's' and its proteins are
        translated from the NCBI slice, which gives the very proteins MIBiG 4.0's FASTA holds, with the same ids and genes."""
        entry = _entry4("BGC0000355")
        entry["loci"][0]["location"]["to"] -= 1
        changed = _tar_with(tmp_path, {"BGC0000355": entry})
        ncbi = Ncbi({("CM000174.1", 3010494, 3035305): FIXTURE / "CM000174.1_3010494_3035305.gb"})
        via_ncbi = refdb.read_mibig(JSON5, changed, FASTA4, taxonomy, ncbi)
        via_fasta = refdb.read_mibig(JSON5, JSON4, FASTA4, taxonomy, Ncbi())
        assert ("CM000174.1", 3010494, 3035305) in ncbi.asked
        mine = {e.accession: e for e in via_ncbi.entries}["BGC0000355"]
        assert mine.protein_source == refdb.SOURCE_NUCCORE and mine.record == ("CM000174.1",)
        wanted = {r.ref_id: r for r in via_fasta.references if r.meta["mibig_accession"] == "BGC0000355"}
        got = {r.ref_id: r for r in via_ncbi.references if r.meta["mibig_accession"] == "BGC0000355"}
        assert sorted(got) == sorted(wanted) and all(got[k].sequence == wanted[k].sequence for k in wanted)
        assert all(got[k].accessions == wanted[k].accessions for k in wanted)  # the locus tags and protein ids
        assert got["BGC0000355:EAL89049.1"].meta["mibig_category"] == ["Scaffold biosynthesis"]  # the 5.0rc1 function either way
        assert mine.proteins_sha256 == {e.accession: e for e in via_fasta.entries}["BGC0000355"].proteins_sha256

    def test_a_fasta_that_is_not_the_4_0_archives_is_refused(self, taxonomy, tmp_path):
        entry = _entry4("BGC0000355")
        entry["version"] = 9
        with pytest.raises(ValueError, match=r"BGC0000355\.5 is not the version 9 of the 4\.0 JSON archive"):
            refdb.read_mibig(JSON5, _tar_with(tmp_path, {"BGC0000355": entry}), FASTA4, taxonomy, Ncbi())

    def test_an_entry_that_needs_ncbi_with_no_fetcher_is_a_loud_failure(self, taxonomy):
        with pytest.raises(RuntimeError, match="BGC0003175: its locus PV026309 is not MIBiG 4.0's"):
            refdb.read_mibig(JSON5, JSON4, FASTA4, taxonomy, None)

    def test_a_taxon_the_pinned_taxonomy_does_not_know_is_counted_not_guessed(self, taxonomy, tmp_path):
        rewritten = tmp_path / "five.tar.bz2"
        with tarfile.open(JSON5) as source, tarfile.open(rewritten, "w:bz2") as target:
            for member in source:
                data = source.extractfile(member).read()
                if member.name.endswith("BGC0003024.json"):
                    entry = json.loads(data)
                    entry["taxonomy"]["ncbiTaxId"] = 999999999
                    data = json.dumps(entry).encode()
                    member.size = len(data)
                target.addfile(member, io.BytesIO(data))
        found = refdb.read_mibig(rewritten, JSON4, FASTA4, taxonomy, Ncbi())
        assert found.stats.left_out["entry of a taxon the pinned NCBI Taxonomy does not resolve (pending)"] == 1

    @pytest.mark.parametrize(("span", "expected"), [((0, 0), (None, None)), ((1, 27768), (1, 27768)), ((0, 41840), (1, 41840))])
    def test_a_locus_without_coordinates_is_the_whole_record(self, span, expected):
        assert refdb._locus_span(*span) == expected

    @pytest.mark.parametrize("span", [(5, 0), (10, 4), (-1, 20)])
    def test_coordinates_that_are_not_a_span_are_refused(self, span):
        with pytest.raises(ValueError, match="not a span of bases"):
            refdb._locus_span(*span)

    def test_genes_a_5_0rc1_entry_lists_as_to_add_are_refused_on_the_ncbi_route(self, taxonomy, tmp_path):
        rewritten = tmp_path / "five.tar.bz2"
        with tarfile.open(JSON5) as source, tarfile.open(rewritten, "w:bz2") as target:
            for member in source:
                data = source.extractfile(member).read()
                if member.name.endswith("BGC0003307.json"):
                    entry = json.loads(data)
                    entry["genes"] = {"to_add": [{"id": "x", "location": {"exons": [{"from": 1, "to": 30}], "strand": 1}, "translation": None}]}
                    data = json.dumps(entry).encode()
                    member.size = len(data)
                target.addfile(member, io.BytesIO(data))
        with pytest.raises(ValueError, match="BGC0003307: genes.to_add"):
            refdb.read_mibig(rewritten, JSON4, FASTA4, taxonomy, Ncbi())


# --------------------------------------------------------------------------------------------------------------------
# The content manifest


class TestTheContentManifest:
    def test_the_fixture_manifest_is_what_the_fixture_builds(self, selection):
        assert CONTENT.read_text(encoding="utf-8") == refdb.content_manifest_text(selection.entries)
        rows = refdb.read_content_manifest(CONTENT)
        assert [r["entry"] for r in rows] == ["BGC0000355", "BGC0003175", "BGC0003307"]
        assert rows[1] == {
            "entry": "BGC0003175",
            "entry_version": "1",
            "loci": "PV026309:0-0",
            "record": "PV026309.1",
            "protein_source": "ncbi_nuccore",
            "protein_count": "10",
            "proteins_sha256": rows[1]["proteins_sha256"],
        }
        assert refdb.content_differences(selection.entries, rows) == []

    def test_the_hash_is_the_sorted_sequences_joined_by_a_newline(self):
        entry = refdb.MibigEntry("BGC1", "1", (("X.1", 0, 0),), refdb.SOURCE_NUCCORE, ("X.1",), ("MKV", "MAA"))
        assert entry.proteins_sha256 == hashlib.sha256(b"MAA\nMKV").hexdigest()
        assert entry.row()["protein_count"] == "2" and entry.row()["loci"] == "X.1:0-0"
        none = refdb.MibigEntry("BGC2", "3", (("Y.2", 1, 9),), refdb.SOURCE_FASTA_4, (), ())
        assert none.proteins_sha256 == hashlib.sha256(b"").hexdigest() and none.row()["record"] == "-"

    def test_every_kind_of_difference_is_named(self, selection):
        rows = refdb.read_content_manifest(CONTENT)
        changed = [dict(r) for r in rows]
        changed[0]["proteins_sha256"] = "0" * 64
        changed[1]["entry_version"] = "7"
        changed.append({**rows[0], "entry": "BGC9999999"})
        del changed[2]
        found = refdb.content_differences(selection.entries, changed)
        assert "BGC0000355: proteins_sha256 differs" in found and "BGC0003175: entry_version differs" in found
        assert "BGC9999999: in the content manifest, not built" in found and "BGC0003307: built, not in the content manifest" in found

    def test_a_manifest_with_other_columns_is_refused(self, tmp_path):
        path = tmp_path / "m.tsv"
        path.write_text("entry\tsha\nBGC1\tx\n", encoding="utf-8")
        with pytest.raises(ValueError, match="does not have the columns"):
            refdb.read_content_manifest(path)

    def test_the_committed_manifest_is_the_real_one(self):
        """The shape of the card's numbers: 452 active fungal entries of MIBiG 5.0rc1, 423 with 3,999 proteins from the 4.0 FASTA and
        29 translated from NCBI records (274 proteins)."""
        rows = refdb.read_content_manifest(refdb.mibig_content_path())
        by_source: dict[str, list[dict[str, str]]] = {}
        for row in rows:
            by_source.setdefault(row["protein_source"], []).append(row)
        assert len(rows) == 452 and [r["entry"] for r in rows] == sorted(r["entry"] for r in rows)
        assert len(by_source[refdb.SOURCE_FASTA_4]) == 423 and sum(int(r["protein_count"]) for r in by_source[refdb.SOURCE_FASTA_4]) == 3999
        assert len(by_source[refdb.SOURCE_NUCCORE]) == 29 and sum(int(r["protein_count"]) for r in by_source[refdb.SOURCE_NUCCORE]) == 274
        gliotoxin = next(r for r in rows if r["entry"] == "BGC0003307")  # active in 5.0rc1; BGC0000361 is retired in 4.0
        assert gliotoxin["loci"] == "AY838877.1:1-27768" and gliotoxin["protein_count"] == "12"
        assert all(len(r["proteins_sha256"]) == 64 for r in rows)
        assert [r["entry"] for r in rows if r["protein_count"] == "0"] == ["BGC0002224"]  # MIBiG 4.0's FASTA has none for it
        # unversioned accessions are pinned to the record NCBI served
        assert next(r for r in rows if r["entry"] == "BGC0003175")["record"] == "PV026309.1"
        assert refdb.mibig_content_path().read_bytes().endswith(b"\n") and b"\r" not in refdb.mibig_content_path().read_bytes()


# --------------------------------------------------------------------------------------------------------------------
# The nuccore client and the proteins of a record


def _response(text: str):
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return text.encode("utf-8")

    return Response()


class Wire:
    """urlopen's stand-in: it answers from a script (a text, or an HTTP status to raise) and keeps a clock so that the pauses
    the client takes are the pauses it asked for."""

    def __init__(self, script: list) -> None:
        self.script = list(script)
        self.now = 0.0
        self.started: list[float] = []
        self.urls: list[str] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def __call__(self, request, timeout):
        self.started.append(self.now)
        self.urls.append(request.full_url)
        step = self.script.pop(0)
        if isinstance(step, int):
            raise urllib.error.HTTPError(request.full_url, step, "stand-in", {}, None)  # type: ignore[arg-type]
        return _response(step)


def _client(wire: Wire, **kwargs) -> nn.NuccoreClient:
    return nn.NuccoreClient(opener=wire, sleep=wire.sleep, monotonic=wire.monotonic, **kwargs)


GENBANK = (FIXTURE / "AY838877.1_1_27768.gb").read_text(encoding="utf-8")


class TestTheNcbiClient:
    def test_the_request_is_an_efetch_of_the_locus_with_the_tool_name_and_nothing_about_a_person(self):
        wire = Wire([GENBANK])
        assert _client(wire).fetch("AY838877.1", 1, 27768) == GENBANK
        query = urllib.parse.parse_qs(urllib.parse.urlparse(wire.urls[0]).query)
        assert wire.urls[0].startswith("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?")
        assert {k: v[0] for k, v in query.items()} == {
            "db": "nuccore", "id": "AY838877.1", "rettype": "gbwithparts", "retmode": "text", "seq_start": "1", "seq_stop": "27768", "tool": "FunSuite-BGC-NP",
        }
        whole = Wire([GENBANK])
        _client(whole).fetch("PV026309.1")
        assert "seq_start" not in whole.urls[0]

    def test_the_email_and_api_key_are_sent_only_when_they_are_given(self, monkeypatch):
        wire = Wire([GENBANK])
        _client(wire, email="dev@example.org", api_key="K").fetch("X.1")
        query = urllib.parse.parse_qs(urllib.parse.urlparse(wire.urls[0]).query)
        assert query["email"] == ["dev@example.org"] and query["api_key"] == ["K"]
        monkeypatch.delenv(nn.EMAIL_VARIABLE, raising=False)
        monkeypatch.delenv(nn.API_KEY_VARIABLE, raising=False)
        bare = nn.client_from_environment()
        assert bare.email is None and bare.api_key is None
        monkeypatch.setenv(nn.EMAIL_VARIABLE, "maintainer@example.org")
        assert nn.client_from_environment().email == "maintainer@example.org"
        with pytest.raises(ValueError, match="together or not at all"):
            bare.fetch("X.1", 5, None)

    def test_requests_start_at_least_a_third_of_a_second_apart_even_with_an_api_key(self):
        wire = Wire([GENBANK] * 8)
        client = _client(wire, api_key="K")
        for number in range(8):
            client.fetch(f"X{number}.1")
        gaps = [b - a for a, b in zip(wire.started, wire.started[1:], strict=False)]
        assert nn.MIN_INTERVAL_S >= 1 / 3 and min(gaps) >= 1 / 3
        assert 7 / (wire.started[-1] - wire.started[0]) <= 3  # never more than three a second
        assert client.requests == 8

    def test_a_busy_server_is_tried_again_and_a_missing_record_is_not(self):
        busy = Wire([503, 429, GENBANK])
        assert _client(busy).fetch("X.1") == GENBANK and len(busy.urls) == 3
        assert min(b - a for a, b in zip(busy.started, busy.started[1:], strict=False)) >= 2.0  # it backed off
        gone = Wire([404, GENBANK])
        with pytest.raises(nn.NuccoreError, match="NCBI answered 404"):
            _client(gone).fetch("X.1")
        assert len(gone.urls) == 1
        down = Wire([500, 500])
        with pytest.raises(nn.NuccoreError, match="after 2 attempts"):
            _client(down, attempts=2).fetch("X.1")

    def test_an_answer_that_is_not_a_genbank_record_is_refused_and_the_key_is_not_shown(self):
        with pytest.raises(nn.NuccoreError, match="not a GenBank record"):
            _client(Wire(["<html>Error</html>"]), api_key="SECRET").fetch("X.1")
        with pytest.raises(nn.NuccoreError) as caught:
            _client(Wire([404]), api_key="SECRET").fetch("X.1")
        assert "SECRET" not in str(caught.value)


class TestTheProteinsOfARecord:
    def test_the_gliotoxin_locus_gives_its_twelve_proteins_translated_from_the_nucleotides(self):
        found = nn.locus_proteins(GENBANK, "AY838877.1", 27768)
        assert found.record_id == "AY838877.1" and len(found.proteins) == 12 and found.left_out == {}
        by_gene = {p.gene_id: p for p in found.proteins}
        assert sorted(by_gene) == sorted(f"gli{c}" for c in "ZIJPCMGKANFT")
        glip = by_gene["gliP"]
        assert glip.protein_id == "AAW03307.1" and glip.product == "GliP" and glip.gene_name == "gliP" and glip.strand in (1, -1)
        assert 1 <= glip.start < glip.end <= 27768 and glip.sequence.startswith("M")

    def test_the_record_must_be_the_one_asked_for_and_the_locus_the_length_its_coordinates_span(self):
        with pytest.raises(nn.NuccoreError, match="NCBI returned AY838877.1, not AY838878.1"):
            nn.locus_proteins(GENBANK, "AY838878.1")
        with pytest.raises(nn.NuccoreError, match="holds 27768 bases, not the 27000"):
            nn.locus_proteins(GENBANK, "AY838877.1", 27000)
        assert nn.locus_proteins(GENBANK, "AY838877").record_id == "AY838877.1"  # no version asked: the record's is returned

    def test_a_cds_cut_by_the_boundary_a_pseudo_cds_and_a_translation_that_differs_are_left_out_and_counted(self):
        lines = GENBANK.splitlines(keepends=True)
        cds = [i for i, line in enumerate(lines) if line.startswith("     CDS ")]
        assert len(cds) == 12
        cut = list(lines)
        cut[cds[0]] = re.sub(r"^(     CDS\s+(?:complement\()?(?:join\()?)(\d)", r"\1<\2", cut[cds[0]], count=1)
        assert "<" in cut[cds[0]]
        pseudo = list(cut)
        pseudo.insert(cds[1] + 1, '                     /pseudo\n')
        found = nn.locus_proteins("".join(pseudo), "AY838877.1", 27768)
        assert len(found.proteins) == 10 and found.left_out == {"CDS cut by the locus boundary": 1, "pseudo CDS": 1}
        wrong = GENBANK.replace('/translation="M', '/translation="MM', 1)
        assert nn.locus_proteins(wrong, "AY838877.1").left_out == {"translation differs from the record's /translation": 1}
        assert len(nn.locus_proteins(wrong, "AY838877.1").proteins) == 11


# --------------------------------------------------------------------------------------------------------------------
# The build: the install refuses anything but the committed content


@pytest.fixture
def fake_diamond(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(refdb, "diamond_version", lambda limit: "2.2.8")
    monkeypatch.setattr(refdb, "diamond_binary", lambda: "diamond")
    monkeypatch.setattr(refdb, "diamond_problem", lambda: None)
    monkeypatch.setattr(refdb, "_makedb", lambda faa, prefix, threads: prefix.with_suffix(".dmnd").write_bytes(faa.read_bytes()))
    monkeypatch.setattr(refdb, "_run_blastp", lambda *args, **kwargs: [])
    monkeypatch.setattr(refdb, "load_leakage", lambda: ())
    monkeypatch.setattr(refdb, "mibig_content_path", lambda: CONTENT)
    monkeypatch.setattr(refdb, "pinned_taxonomy_sha256", lambda: ARCHIVE_SHA)


def _only_mibig(monkeypatch: pytest.MonkeyPatch) -> refdb.ReferenceSource:
    """The MIBiG source with the fixture's three files (pinned by their own size and sha256, fetched through ``file://``)."""
    files = []
    for pinned, path in zip(refdb.MIBIG.files, (JSON5, JSON4, FASTA4), strict=True):
        files.append(refdb.PinnedFile(pinned.name, path.as_uri(), path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest()))
    source = dataclasses.replace(refdb.MIBIG, files=tuple(files), built_sha256={})
    monkeypatch.setattr(refdb, "SOURCES", (source,))
    return source


def _file_fetch(url: str, target: Path) -> tuple[int, str]:
    with urllib.request.urlopen(url) as response, target.open("wb") as sink:  # noqa: S310 - file:// of the fixture
        shutil.copyfileobj(response, sink)
    return target.stat().st_size, hashlib.sha256(target.read_bytes()).hexdigest()


class TestTheBuild:
    def build(self, root: Path, taxonomy_index: Path, monkeypatch, fetch=None, content: Path = CONTENT, sha: str = ARCHIVE_SHA):
        source = _only_mibig(monkeypatch)
        inputs = refdb.MibigInputs(taxonomy=lambda: tx.Taxonomy(taxonomy_index), fetch=fetch or Ncbi(), content=content, taxonomy_sha256=sha)
        return refdb.build_databases(root, threads=1, sources=(source,), fetch=_file_fetch, mibig=inputs)

    def test_the_mibig_database_holds_the_fungal_set_and_the_manifest_says_what_it_is(self, tmp_path, taxonomy_index, monkeypatch, fake_diamond):
        root = tmp_path / "refhits"
        monkeypatch.setenv("FUNSUITE_REFHITS_DIR", str(root))
        manifest = self.build(root, taxonomy_index, monkeypatch)
        record = manifest["databases"]["mibig"]
        assert record["release"] == "5.0rc1 (pre-release)" and record["entries"] == 27 and record["fungal"] == 27
        assert record["taxon_scope"] == refdb.TAXON_SCOPE_RECORD["mibig"] and manifest["reference_taxon_scope"]["mibig"] == [4751]
        assert manifest["builder_version"] == "4"
        details = record["parse"]["details"]
        assert details["entries_selected"] == 3 and details["entries_from_mibig_4_fasta"] == 1 and details["entries_from_ncbi_nuccore"] == 2
        assert details["proteins_from_mibig_4_fasta"] == 5 and details["proteins_from_ncbi_nuccore"] == 22
        assert details["taxonomy"]["source_sha256"] == ARCHIVE_SHA
        assert details["content_manifest"] == {
            "file": "src/funsuite_bgc_np/resources/refhits/mibig_5.0rc1_fungi.tsv", "sha256": refdb._sha256(CONTENT), "entries": 3,
        }
        refs = refdb.read_references(root / "mibig.refs.tsv")
        assert len(refs) == 27 and {m["release"] for m in refs.values()} == {"5.0rc1 (pre-release)"}
        assert {m["mibig_accession"] for m in refs.values()} == {"BGC0000355", "BGC0003175", "BGC0003307"}
        faa = (root / "mibig.faa").read_text().splitlines()
        assert faa[0].startswith(">BGC0000355:EAL89045.1") and len(faa) == 54

    def test_content_that_is_not_the_committed_manifests_installs_nothing(self, tmp_path, taxonomy_index, monkeypatch, fake_diamond):
        root = tmp_path / "refhits"
        altered = tmp_path / "other.tsv"
        text = CONTENT.read_text(encoding="utf-8")
        row = [line for line in text.splitlines() if line.startswith("BGC0003307")][0]
        altered.write_text(text.replace(row, row[:-3] + "000"), encoding="utf-8")
        with pytest.raises(refdb.MibigContentMismatch, match=r"BGC0003307: proteins_sha256 differs.*nothing was installed"):
            self.build(root, taxonomy_index, monkeypatch, content=altered)
        assert [p.name for p in root.iterdir()] == []

    def test_a_record_that_changed_at_ncbi_is_refused(self, tmp_path, taxonomy_index, monkeypatch, fake_diamond):
        """NCBI re-annotated AY838877.1 (here: one protein's CDS lost): the entry's content no longer equals the manifest."""
        gone = tmp_path / "changed.gb"
        text = (FIXTURE / "AY838877.1_1_27768.gb").read_text(encoding="utf-8")
        lines = text.splitlines(keepends=True)
        first = next(i for i, line in enumerate(lines) if line.startswith("     CDS "))
        lines.insert(first + 1, "                     /pseudo\n")
        gone.write_text("".join(lines), encoding="utf-8")
        with pytest.raises(refdb.MibigContentMismatch, match="BGC0003307: protein_count, proteins_sha256 differ"):
            self.build(tmp_path / "refhits", taxonomy_index, monkeypatch, fetch=Ncbi({("AY838877.1", 1, 27768): gone}))

    def test_a_taxonomy_that_is_not_the_pinned_archive_or_not_installed_stops_the_build(self, tmp_path, taxonomy_index, monkeypatch, fake_diamond):
        with pytest.raises(RuntimeError, match="was built from an archive with sha256 f+, not the pinned a+"):
            self.build(tmp_path / "a", taxonomy_index, monkeypatch, sha="a" * 64)
        source = _only_mibig(monkeypatch)
        missing = refdb.MibigInputs(taxonomy=lambda: tx.Taxonomy(tmp_path / "none.sqlite"), fetch=Ncbi(), content=CONTENT)
        with pytest.raises(RuntimeError, match="funsuite setup --tools refhits' installs the taxdump tool first"):
            refdb.build_databases(tmp_path / "b", threads=1, sources=(source,), fetch=_file_fetch, mibig=missing)

    def test_the_preflight_refuses_a_database_built_against_another_manifest_or_taxonomy(self, tmp_path, taxonomy_index, monkeypatch, fake_diamond):
        root = tmp_path / "refhits"
        monkeypatch.setenv("FUNSUITE_REFHITS_DIR", str(root))
        manifest = self.build(root, taxonomy_index, monkeypatch)
        # (this build holds the MIBiG source alone, so the Swiss-Prot claims check of the pre-flight has nothing to read)
        assert [p for p in refdb.manifest_problems(manifest, root) if "MIBiG" in p] == []
        monkeypatch.setattr(refdb, "mibig_content_sha256", lambda: "e" * 64)
        assert any("another content manifest than the package's mibig_5.0rc1_fungi.tsv" in p for p in refdb.manifest_problems(manifest, root))
        monkeypatch.setattr(refdb, "mibig_content_sha256", lambda: refdb._sha256(CONTENT))
        monkeypatch.setattr(refdb, "pinned_taxonomy_sha256", lambda: "d" * 64)
        assert any("chosen with another NCBI Taxonomy" in p for p in refdb.manifest_problems(manifest, root))

    def test_the_preflight_refuses_a_runtime_diamond_other_than_the_one_that_built_the_databases(self, tmp_path, taxonomy_index, monkeypatch, fake_diamond):
        """T487 (comparison row A17): the manifest records the DIAMOND that ran ``makedb`` (2.2.8 here); a runtime that prints
        another version is a pre-flight error naming both versions and ``funsuite setup --tools refhits``, so setup builds the
        databases again (``bootstrap_refhits`` keeps an installation only when the pre-flight is ready)."""
        root = tmp_path / "refhits"
        monkeypatch.setenv("FUNSUITE_REFHITS_DIR", str(root))
        manifest = self.build(root, taxonomy_index, monkeypatch)
        assert manifest["diamond_version"] == "2.2.8"
        # (this build holds the MIBiG source alone, so the pre-flight has other things to say; only DIAMOND's sentence is read)
        health = refdb.check_refhits_health()
        assert health["diamond_version"] == "2.2.8" and health["diamond_version_at_build"] == "2.2.8"
        assert not [e for e in health["errors"] if "DIAMOND" in e]
        monkeypatch.setattr(refdb, "diamond_version", lambda limit: "2.2.9")
        health = refdb.check_refhits_health()
        assert health["ready"] is False and health["diamond_version"] == "2.2.9"
        error = next(e for e in health["errors"] if "DIAMOND" in e)
        assert "built with DIAMOND 2.2.8" in error and "is 2.2.9" in error and "funsuite setup --tools refhits" in error
        assert "FUNSUITE_MIBIG_BLAST_ENV" in error and "FUNSUITE_REFHITS_DIR names this directory" in error
        # the manifest on disk is what is compared: another recorded version, or none, with the runtime that built it
        monkeypatch.setattr(refdb, "diamond_version", lambda limit: "2.2.8")
        path = root / refdb.MANIFEST_FILE
        for recorded in ("2.1.24", None, ""):
            changed = {**json.loads(path.read_text()), "diamond_version": recorded}
            path.write_text(json.dumps(changed))
            errors = [e for e in refdb.check_refhits_health()["errors"] if "DIAMOND" in e]
            assert errors, recorded
            if recorded:
                assert f"built with DIAMOND {recorded}" in errors[0] and "is 2.2.8" in errors[0]
            else:
                assert "record no DIAMOND version" in errors[0]
        # a runtime whose version cannot be read is a failure too, never a pass
        monkeypatch.setattr(refdb, "diamond_version", lambda limit: (_ for _ in ()).throw(RuntimeError("'diamond version' gave no version (exit 1)")))
        health = refdb.check_refhits_health()
        assert health["ready"] is False and "'diamond version' gave no version" in " ".join(health["errors"])
        # no DIAMOND at all: the pre-flight says so once, and does not probe a version
        monkeypatch.setattr(refdb, "diamond_problem", lambda: "DIAMOND was not found")
        probed: list[object] = []
        monkeypatch.setattr(refdb, "diamond_version", lambda limit: probed.append(limit) or "2.2.8")
        refdb.check_refhits_health()
        assert probed == []

    def test_diamond_build_problem_names_both_versions_and_the_way_out(self):
        from funsuite_bgc_np.mibig_blast import diamond_build_problem

        hint = "Run 'funsuite setup --tools merops'."
        assert diamond_build_problem("merops", Path("/x"), "2.2.8", "2.2.8", hint) is None
        message = diamond_build_problem("merops", Path("/x"), "2.2.8", "2.2.9", hint)
        assert message is not None and "DIAMOND 2.2.8" in message and "is 2.2.9" in message and hint in message
        assert "FUNSUITE_MIBIG_BLAST_ENV" in message and "funsuite-mibig-blast" in message
        for recorded in (None, "", "  ", 2.2):
            assert "record no DIAMOND version" in (diamond_build_problem("merops", Path("/x"), recorded, "2.2.8", hint) or "")

    def test_the_annotator_records_the_mibig_release_beside_the_data_version_of_kcb(self):
        from funsuite_bgc_np.bgc_annotate.refhits import mibig_release_record

        record = mibig_release_record()
        assert record["refhits_mibig_release"] == "5.0rc1" and record["refhits_mibig_release_status"] == "pre-release"
        assert "KnownClusterBlast" in record["refhits_mibig_release_note"] and "5.0 final" in record["refhits_mibig_release_note"]


class TestTheMaintainerScript:
    def test_its_nuccore_fetches_are_cached_by_record_and_span(self, tmp_path):
        from funsuite_bgc_np.resources.refhits import build_mibig5_manifest as script

        class Client:
            requests = 0

            def fetch(self, accession, start, stop):
                self.requests += 1
                return f"LOCUS {accession} {start} {stop}"

        client = Client()
        fetch = script._cached_fetch(client, tmp_path)  # type: ignore[arg-type]
        assert fetch("X.1", 1, 9) == fetch("X.1", 1, 9) == "LOCUS X.1 1 9" and client.requests == 1
        assert fetch("X.1", None, None) == "LOCUS X.1 None None" and client.requests == 2
        assert sorted(p.name for p in (tmp_path / "nuccore").iterdir()) == ["X.1_0_0.gb", "X.1_1_9.gb"]
        assert script.OUTPUT.name == refdb.MIBIG_CONTENT_FILE  # the script writes the file the package reads
