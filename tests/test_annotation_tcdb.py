"""BGC Annotate: transporter classes from TCDB with DIAMOND (T274; ``docs/bgc_annotate.md`` §3, §4.1, §5, §7, §8, §9
and §21).

``funsuite setup --tools tcdb`` (:mod:`funsuite_bgc_np.tcdb_db`) downloads four files of TCDB as it was on the pinned date
(every protein, the family, substrate and TC-System tables; TCDB has no numbered release), reads each TC number into
class, subclass, family and subfamily with the names TCDB's own tables give, and builds one DIAMOND database and its
benchmark copy; the annotator ``tcdb`` (:mod:`funsuite_bgc_np.bgc_annotate.tcdb`) searches every protein of the
consolidated BGCs against it and writes, from each protein's best hit, a ``transporter_tc`` row for the TC family and one
for the subfamily and a ``transporter_substrate`` row per substrate, each at its own identity and coverage thresholds.

These tests read real data (``tests/fixtures/annotation/tcdb/``, README there): records and lines of the four pinned
downloads, and DIAMOND 2.2.8's real table for twelve A. fumigatus Af293 proteins against the installed database. The unit
tier runs no DIAMOND: the build's ``makedb`` is a stand-in, and the search answers with the fixture's real table
(``FixtureSearch``); the integration tests at the end run the real DIAMOND.
"""

from __future__ import annotations

import csv
import dataclasses
import hashlib
import json
import random
import sys
from pathlib import Path
from typing import Any

from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord
from funsuite_bgc_np import pinned_data_record, step_reports
from funsuite_bgc_np import tcdb_db as tdb
from funsuite_bgc_np.annotation_contract import sequence_key
from funsuite_bgc_np.bgc_annotate import (
    ANNOTATORS,
    annotator_tools,
    annotators_for_bgc_mining,
    default_annotator_names,
    load_scope,
    run_bgc_annotate,
)
from funsuite_bgc_np.bgc_annotate import tcdb as annotator
from funsuite_bgc_np.bgc_annotate.tcdb import (
    ANNOTATOR,
    Tcdb,
    family_floors_waived,
    levels_reached,
    protein_rows,
    run_tcdb,
    thresholds,
)
from funsuite_bgc_np.consolidation.models import BgcAnnotateReport
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.refhits_db import LeakageEntry, parse_hits
from funsuite_bgc_np.reporting import TimeLimit

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "tcdb"
FASTA = FIXTURE / "tcdb.sample.fasta"
FAMILIES = FIXTURE / "families.sample.tsv"
SUBSTRATES = FIXTURE / "substrates.sample.tsv"
PAGE = FIXTURE / "browse.sample.html"
SAMPLE = "NC_007199.1"


def fresh_limit() -> TimeLimit:
    """A ten-minute limit that starts now. A limit made when the module is imported starts at collection, so it
    ends ten minutes into the test session whatever the test does."""
    return TimeLimit.fixed("test", 600, "test")


#: The consolidated BGCs of the fixture's chromosome 6 proteins, and one test BGC holding the four proteins of the rest of
#: the genome (README.md says what each protein shows).
BGCS: dict[str, list[str]] = {
    **json.loads((FIXTURE / "bgcs.json").read_text(encoding="utf-8")),
    "BGC_GENOME": ["AFUA_3G01400", "AFUA_4G01140", "AFUA_5G00340", "AFUA_5G06070"],
}
GLIA, MDR_BGC, AQUAPORIN, WEAK_MFS, P450, FKBP, CDF, GLIZ = (
    "AFUA_6G09710",
    "AFUA_6G03470",
    "AFUA_6G08480",
    "AFUA_6G13880",
    "AFUA_6G09760",
    "AFUA_6G12170",
    "AFUA_6G00440",
    "AFUA_6G09630",
)
ATRB, DHA1, FUM19, MDR1 = "AFUA_3G01400", "AFUA_4G01140", "AFUA_5G00340", "AFUA_5G06070"


def _proteins() -> dict[str, str]:
    return {r.id: str(r.seq) for r in SeqIO.parse(str(FIXTURE / "proteins.fasta"), "fasta")}


def _key(tag: str) -> str:
    return sequence_key(_proteins()[tag])


def _tables() -> tuple[dict[str, str], dict[str, str], dict[str, list[dict[str, str]]]]:
    names = tdb.parse_class_names(PAGE.read_text(encoding="utf-8"))
    families = tdb.parse_families(FAMILIES.read_text(encoding="utf-8").splitlines())
    substrates, _unreadable = tdb.parse_substrates(SUBSTRATES.read_text(encoding="utf-8").splitlines())
    return names, families, substrates


def _references() -> dict[str, dict[str, Any]]:
    references, _stats = tdb.parse_fasta(FASTA.read_text(encoding="utf-8").splitlines(), *_tables())
    return {r.ref_id: dict(r.meta) for r in references}


def _tree(root: Path) -> Path:
    """A BGC Mining report and GenBank of :data:`BGCS` (synthetic coordinates; the annotator reads the proteins)."""
    sample = root / SAMPLE
    (sample / "consolidated").mkdir(parents=True, exist_ok=True)
    proteins = _proteins()
    tags = sorted({tag for members in BGCS.values() for tag in members})
    where: dict[str, tuple[int, int]] = {}
    features = []
    for number, tag in enumerate(tags):
        start = 100 * number
        where[tag] = (start + 1, start + 30)
        features.append(
            SeqFeature(FeatureLocation(start, start + 30, strand=1), type="CDS", qualifiers={"locus_tag": [tag], "translation": [proteins[tag]]})
        )
    record = SeqRecord(Seq("N" * (100 * len(tags) + 50)), id=SAMPLE, name=SAMPLE, description="test", features=features)
    record.annotations["molecule_type"] = "DNA"
    SeqIO.write([record], str(sample / step_reports.BGC_MINING_GENBANK), "genbank")
    report = {
        "sample_id": SAMPLE,
        "created_at": "2026-10-21T00:00:00Z",
        "bgcs": [
            {
                "consolidated_id": bgc_id,
                "scaffold": SAMPLE,
                "consensus_class": "NRPS",
                "consensus_tier": "Low",
                "max_start": min(where[tag][0] for tag in members),
                "max_end": max(where[tag][1] for tag in members),
                "genes": [{"locus_tag": tag, "start": where[tag][0], "end": where[tag][1], "strand": 1} for tag in members],
                "tool_predictions": [{"tool_name": "FunBGCeX", "original_id": "BGC1", "raw_class": "NRPS", "start": 1, "end": 2}],
                "mobilome": {},
            }
            for bgc_id, members in BGCS.items()
        ],
        "metadata": {"tool_runs": {}},
    }
    (sample / step_reports.BGC_MINING_REPORT).write_text(json.dumps(report), encoding="utf-8")
    return sample


class FixtureSearch(tdb.TcdbSearch):
    """A stand-in for DIAMOND: it answers a search with the fixture's real DIAMOND 2.2.8 table (the rows of the queries
    asked) and reads the references from the fixture's real records; it keeps the table in the chunk's directory as the
    real search does and counts its calls."""

    calls: list[int] = []

    def __init__(self, root: Path | None = None, benchmark: bool = False) -> None:
        super().__init__(root=FIXTURE, benchmark=benchmark)
        entry = {"entries": 89, "fasta_sha256": "f" * 64}
        self._manifest = {
            "builder_version": tdb.BUILDER_VERSION,
            "snapshot_date": tdb.SNAPSHOT_DATE,
            "refs_sha256": "e" * 64,
            **entry,
            "benchmark": {**entry, "entries": 88, "fasta_sha256": "b" * 64},
        }

    def version(self, limit: TimeLimit) -> str:
        return "2.2.8"

    def search(self, query: Path, workdir: Path, threads: int, limit: TimeLimit):
        keys = {line[1:].strip() for line in query.read_text(encoding="utf-8").splitlines() if line.startswith(">")}
        lines = [line for line in (FIXTURE / "diamond_tcdb.tsv").read_text(encoding="utf-8").splitlines(keepends=True) if line.split("\t")[0] in keys]
        (workdir / "diamond_tcdb.tsv").write_text("".join(lines), encoding="utf-8")
        type(self).calls.append(len(keys))
        return parse_hits("".join(lines)), tdb.display_command(threads, self.benchmark)

    def references(self, ids):
        wanted = set(ids)
        return {key: value for key, value in _references().items() if key in wanted}


@pytest.fixture
def fixture_search(monkeypatch: pytest.MonkeyPatch):
    FixtureSearch.calls = []
    monkeypatch.setattr(Tcdb, "search_class", FixtureSearch)
    return FixtureSearch


def _run(sample: Path, cpus: int = 2, tcdb: Tcdb | None = None) -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [tcdb or Tcdb()], cpus=cpus)


def _table(sample: Path) -> list[dict[str, Any]]:
    with open(sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR), encoding="utf-8", newline="") as handle:
        return [{**row, "qualifiers": json.loads(row["qualifiers"])} for row in csv.DictReader(handle, delimiter="\t")]


def _rows(sample: Path, locus_tag: str) -> list[dict[str, Any]]:
    return [r for r in _table(sample) if r["locus_tag"] == locus_tag]


@pytest.fixture
def annotated(tmp_path: Path, fixture_search) -> tuple[Path, BgcAnnotateReport]:
    sample = _tree(tmp_path)
    return sample, _run(sample)


# --------------------------------------------------------------------------------------------------------------------
# The pins, the TC number and the parsers (on real lines of the pinned downloads)


class TestThePins:
    def test_four_downloads_of_the_snapshot_are_pinned_each_with_its_digest_form(self):
        assert tdb.SNAPSHOT_DATE == "2026-11-04" and tdb.DB_NAME == "TCDB"
        assert tdb.PINNED_FILES == (tdb.FASTA, tdb.FAMILIES, tdb.SUBSTRATES, tdb.SYSTEM_PAGE)
        assert (tdb.FASTA.url, tdb.FASTA.digest_of, tdb.FASTA.size, tdb.FASTA.sha256[:12]) == (
            "https://www.tcdb.org/public/tcdb", "bytes", 13590695, "b0c74f910da3"
        )
        assert (tdb.FAMILIES.url, tdb.FAMILIES.digest_of, tdb.FAMILIES.size, tdb.FAMILIES.sha256[:12]) == (
            "https://www.tcdb.org/cgi-bin/projectv/public/families.py", "sorted_lines", 142267, "8fa8d4c66615"
        )
        assert (tdb.SUBSTRATES.url, tdb.SUBSTRATES.digest_of, tdb.SUBSTRATES.size, tdb.SUBSTRATES.sha256[:12]) == (
            "https://www.tcdb.org/cgi-bin/substrates/getSubstrates.py", "sorted_lines", 449841, "df89b16789fb"
        )
        assert (tdb.SYSTEM_PAGE.url, tdb.SYSTEM_PAGE.digest_of, tdb.SYSTEM_PAGE.size, tdb.SYSTEM_PAGE.sha256[:12]) == (
            "https://www.tcdb.org/browse.php", "class_and_subclass_names", 2915, "d512fd90835c"
        )
        assert "Creative Commons Attribution-Sharealike 3.0 Unported" in tdb.LICENCE and "doi:10.1093/nar/gkaa1004" in tdb.CITATION

    def test_the_search_options_are_the_cards_and_a_constant(self):
        assert tdb.search_options() == ("--more-sensitive", "--evalue", "1e-05", "--max-target-seqs", "10", "--max-hsps", "1")
        assert tdb.neighbour_options()[tdb.neighbour_options().index("--max-target-seqs") + 1] == "0"
        assert "tcdb" in FIXED_SECTIONS and annotator.options() == TOOL_DEFAULTS["tcdb"]

    def test_the_thresholds_of_each_level_are_the_cards_and_constants(self):
        assert thresholds() == {
            "family_min_identity": 0.20,  # T538: calibrated (resources/tcdb/floor_calibration.json), was 0.25
            "family_min_q_coverage": 0.40,  # T538: was 0.60
            "family_min_t_coverage": 0.40,  # T485, confirmed by T538
            "family_coverage_waiver_min_identity": 0.30,  # T539: calibrated (resources/tcdb/transport_call_calibration.json)
            "subfamily_min_identity": 0.40,
            "subfamily_min_coverage": 0.70,
            "substrate_min_identity": 0.60,
            "substrate_min_coverage": 0.80,
        }
        assert "bgc_annotate" in FIXED_SECTIONS


class TestTheTcNumber:
    @pytest.mark.parametrize(
        ("tc_id", "cls", "subclass", "family", "subfamily"),
        [
            ("2.A.1.2.1", "2", "2.A", "2.A.1", "2.A.1.2"),
            ("3.A.1.205.7", "3", "3.A", "3.A.1", "3.A.1.205"),
            ("1.A.1.9.2.3", "1", "1.A", "1.A.1", "1.A.1.9"),  # the pinned FASTA's one number of six components
        ],
    )
    def test_a_number_is_read_into_its_levels(self, tc_id, cls, subclass, family, subfamily):
        number = tdb.parse_tc_number(tc_id)
        assert (number.system, number.tc_class, number.subclass, number.family, number.subfamily) == (tc_id, cls, subclass, family, subfamily)

    @pytest.mark.parametrize("tc_id", ["1.A.165.1..1", "2.A.1", "2.A.1.2", "A.2.1.2.1", "2.a.1.2.1", ""])
    def test_a_number_of_no_system_is_refused(self, tc_id):
        with pytest.raises(ValueError, match="not a TC number"):
            tdb.parse_tc_number(tc_id)


class TestTheHeaders:
    @pytest.mark.parametrize(
        ("line", "accession", "tc_id", "name", "organism"),
        [
            (
                ">gnl|TC-DB|B0Y3B6|3.A.1.201.10 ABC multidrug transporter Mdr1 OS=Aspergillus fumigatus (strain CEA10 / CBS 144.89 / FGSC A1163) GN=AFUB_053630 PE=4 SV=1",
                "B0Y3B6",
                "3.A.1.201.10",
                "ABC multidrug transporter Mdr1",
                "Aspergillus fumigatus (strain CEA10 / CBS 144.89 / FGSC A1163)",
            ),
            (
                ">gnl|TC-DB|OWY53006.1|2.A.1.3.79 MFS general substrate transporter [Alternaria alternata]",
                "OWY53006.1",
                "2.A.1.3.79",
                "MFS general substrate transporter",
                "Alternaria alternata",
            ),
            (
                ">gnl|TC-DB|OLS27678|3.A.1.157.1\t hypothetical protein HeimC3_02550 [Candidatus Heimdallarchaeota archaeon LC_3]",
                "OLS27678",
                "3.A.1.157.1",
                "hypothetical protein HeimC3_02550",
                "Candidatus Heimdallarchaeota archaeon LC_3",
            ),
            (
                ">gnl|TC-DB|P00387 |5.B.1.2.11 NADH-cytochrome b5 reductase 3 OS=Homo sapiens OX=9606 GN=CYB5R3 PE=1 SV=3",
                "P00387",
                "5.B.1.2.11",
                "NADH-cytochrome b5 reductase 3",
                "Homo sapiens",
            ),
            # an old Swiss-Prot description: the organism is not read out of it
            (">gnl|TC-DB|P78577|3.A.1.205.7 AtrB - Aspergillus nidulans.", "P78577", "3.A.1.205.7", "AtrB - Aspergillus nidulans.", None),
            (">gnl|TC-DB|1CN3_F|1.A.83.1.5 Chain F, FRAGMENT OF COAT PROTEIN VP2", "1CN3_F", "1.A.83.1.5", "Chain F, FRAGMENT OF COAT PROTEIN VP2", None),
            (
                ">gnl|TC-DB|Q39253|1.A.1.9.2.3 HIGH AFFINITY CALCIUM ANTIPORTER CAX1 - Arabidopsis thaliana (Mouse-ear cress).",
                "Q39253",
                "1.A.1.9.2.3",
                "HIGH AFFINITY CALCIUM ANTIPORTER CAX1 - Arabidopsis thaliana (Mouse-ear cress).",
                None,
            ),
        ],
    )
    def test_real_headers_of_every_shape(self, line, accession, tc_id, name, organism):
        header = tdb.parse_header(line)
        assert (header.accession, header.tc_id, header.name, header.organism) == (accession, tc_id, name, organism)
        assert header.description == line.split(tc_id, 1)[1].strip()

    @pytest.mark.parametrize("line", [">sp|P0A334|KCSA_STRLI kcsA", ">gnl|TC-DB|P0A334|1.A.1 family, not a system", ">gnl|TC-DB||1.A.1.1.1 x"])
    def test_a_header_of_another_layout_is_refused(self, line):
        with pytest.raises(ValueError, match="not a TC"):
            tdb.parse_header(line)


class TestTheTables:
    def test_the_family_table_names_its_families(self):
        families = tdb.parse_families(FAMILIES.read_text(encoding="utf-8").splitlines())
        assert len(families) == 12 and families["2.A.1"] == "The Major Facilitator Superfamily (MFS)"
        assert families["1.A.1"] == "The Voltage-gated Ion Channel (VIC) Superfamily"  # TCDB's trailing space removed
        for lines in (["2.A.1\tThe MFS", "2.A.1\tagain"], ["2.A.1.2\tnot a family"], ["2.A.1"], ["2.A.1\t "]):
            with pytest.raises(ValueError):
                tdb.parse_families(lines)

    def test_the_substrate_table_as_written_and_its_unreadable_ids(self):
        substrates, unreadable = tdb.parse_substrates(SUBSTRATES.read_text(encoding="utf-8").splitlines())
        assert len(substrates) == 71 and unreadable == ["1.A.165.1..1"]
        assert substrates["3.A.1.201.10"] == [{"chebi_id": "CHEBI:315019", "name": "cilofungin"}, {"chebi_id": "CHEBI:23888", "name": "drug"}]
        assert substrates["2.A.89.1.13"] == [{"chebi_id": "CHEBI:34754", "name": "iron(2+)"}]  # "2.A.89.1.13 " in the table
        assert substrates["1.A.165.1..1"] == [{"chebi_id": "CHEBI:24870", "name": "ion"}]  # kept as written, joins no protein
        # a real line of the pinned table that names one substrate twice
        (only,) = tdb.parse_substrates(["2.A.32.1.3\tCHEBI:26675;silicic acid|CHEBI:26675;silicic acid"])[0].values()
        assert only == [{"chebi_id": "CHEBI:26675", "name": "silicic acid"}]
        for lines in (["2.A.1.1.1\tsilicic acid"], ["2.A.1.1.1"], ["2.A.1.1.1\tCHEBI:1;a", "2.A.1.1.1\tCHEBI:1;a"]):
            with pytest.raises(ValueError):
                tdb.parse_substrates(lines)

    def test_the_tc_system_page_names_every_class_and_subclass(self):
        names = tdb.parse_class_names(PAGE.read_text(encoding="utf-8"))
        assert len(names) == 64 and sum("." not in tc for tc in names) == 8
        assert names["1.A"] == "α-Type Channels" and names["2.A"] == "Porters (uniporters, symporters, antiporters)"
        assert names["3"] == "Primary Active Transporters" and names["3.A"] == "P-P-bond-hydrolysis-driven transporters"
        assert "1.A.2" not in names and "2.A.1" not in names  # families are the family table's
        with pytest.raises(ValueError, match="names no class"):
            tdb.parse_class_names("<html></html>")

    def test_the_digest_forms(self):
        lines = SUBSTRATES.read_bytes().splitlines(keepends=True)
        shuffled = list(lines)
        random.Random(274).shuffle(shuffled)
        assert tdb.digest_form(tdb.SUBSTRATES, b"".join(shuffled)) == tdb.digest_form(tdb.SUBSTRATES, b"".join(lines)) != b"".join(shuffled)
        page = PAGE.read_bytes()
        families_out = b"".join(line for line in page.splitlines(keepends=True) if b"cursor:pointer" not in line)
        assert tdb.digest_form(tdb.SYSTEM_PAGE, page) == tdb.digest_form(tdb.SYSTEM_PAGE, families_out)
        assert tdb.digest_form(tdb.SYSTEM_PAGE, page).startswith(b"1\tChannels/Pores\n1.A\t\xce\xb1-Type Channels\n")
        assert tdb.digest_form(tdb.FASTA, b"xyz") == b"xyz"


class TestTheFasta:
    def test_the_records_join_their_names_families_and_substrates(self):
        references, stats = tdb.parse_fasta(FASTA.read_text(encoding="utf-8").splitlines(), *_tables())
        assert stats.as_dict() == {
            "records": 91,
            "kept": 89,
            "left_out": {},
            "repeated_records_kept_once": ["3.A.1.157.1|OLS27678", "3.A.1.157.1|OLS27679"],
            "families_not_in_table": ["1.B.162"],
            "classes_or_subclasses_not_named": [],
            "systems_with_substrates": 70,
        }
        assert [r.ref_id for r in references] == sorted(r.ref_id for r in references)
        meta = {r.ref_id: r.meta for r in references}
        mdr1 = meta["3.A.1.201.10|B0Y3B6"]
        assert {key: mdr1[key] for key in ("tc_class_name", "tc_subclass", "tc_subclass_name", "tc_family", "tc_family_name", "tc_subfamily")} == {
            "tc_class_name": "Primary Active Transporters",
            "tc_subclass": "3.A",
            "tc_subclass_name": "P-P-bond-hydrolysis-driven transporters",
            "tc_family": "3.A.1",
            "tc_family_name": "The ATP-binding Cassette (ABC) Superfamily",
            "tc_subfamily": "3.A.1.201",
        }
        assert mdr1["substrates"] == [{"chebi_id": "CHEBI:315019", "name": "cilofungin"}, {"chebi_id": "CHEBI:23888", "name": "drug"}]
        assert tuple(mdr1) == tdb.METADATA_KEYS and mdr1["length"] == len(next(r.sequence for r in references if r.ref_id == "3.A.1.201.10|B0Y3B6"))
        assert meta["2.A.89.1.13|Q8I5I0"]["substrates"] == [{"chebi_id": "CHEBI:34754", "name": "iron(2+)"}]
        assert meta["1.B.162.1.4|WP_133465347"]["family_in_table"] is False and meta["1.B.162.1.4|WP_133465347"]["tc_family_name"] is None
        assert meta["5.B.1.2.11|P00387"]["accession"] == "P00387"
        assert meta["1.A.1.9.2.3|Q39253"]["tc_subfamily"] == "1.A.1.9"

    def test_a_record_named_twice_with_two_sequences_is_refused(self):
        lines = [">gnl|TC-DB|P0A334|1.A.1.1.1 a", "MKV", ">gnl|TC-DB|P0A334|1.A.1.1.1 b", "MKW"]
        with pytest.raises(ValueError, match="two sequences"):
            tdb.parse_fasta(lines, *_tables())
        references, stats = tdb.parse_fasta([*lines[:2], ">gnl|TC-DB|P0A335|1.A.1.1.2 c", "MK*W"], *_tables())
        assert [r.ref_id for r in references] == ["1.A.1.1.1|P0A334"] and list(stats.left_out.values()) == [1]


# --------------------------------------------------------------------------------------------------------------------
# Setup and the pre-flight


def _pin(base: tdb.TcdbPin, path: Path) -> tdb.TcdbPin:
    form = tdb.digest_form(base, path.read_bytes())
    return tdb.TcdbPin(base.name, f"https://example.invalid/{base.name}", base.digest_of, len(form), hashlib.sha256(form).hexdigest())


def _fixture_pins(monkeypatch: pytest.MonkeyPatch):
    """The pins moved to the fixture's four files, and the download that serves them."""
    files = {tdb.FASTA.name: FASTA, tdb.FAMILIES.name: FAMILIES, tdb.SUBSTRATES.name: SUBSTRATES, tdb.SYSTEM_PAGE.name: PAGE}
    pins = tuple(_pin(base, files[base.name]) for base in (tdb.FASTA, tdb.FAMILIES, tdb.SUBSTRATES, tdb.SYSTEM_PAGE))
    for attribute, pin in zip(("FASTA", "FAMILIES", "SUBSTRATES", "SYSTEM_PAGE"), pins, strict=True):
        monkeypatch.setattr(tdb, attribute, pin)
    monkeypatch.setattr(tdb, "PINNED_FILES", pins)
    served = {pin.url: files[pin.name] for pin in pins}

    def fetch(url: str, target: Path) -> tuple[int, str]:
        data = served[url].read_bytes()
        target.write_bytes(data)
        return len(data), hashlib.sha256(data).hexdigest()

    return fetch


@pytest.fixture
def fake_diamond(monkeypatch: pytest.MonkeyPatch):
    """The fixture's pins (:func:`_fixture_pins`) and a stand-in DIAMOND."""
    fetch = _fixture_pins(monkeypatch)
    monkeypatch.setattr(tdb, "diamond_problem", lambda: None)
    monkeypatch.setattr(tdb, "diamond_binary", lambda: "/bin/diamond")
    monkeypatch.setattr(tdb, "diamond_version", lambda limit: "2.2.8")
    monkeypatch.setattr(tdb, "_makedb", lambda faa, prefix, threads: prefix.with_suffix(".dmnd").write_bytes(b"dmnd:" + faa.read_bytes()[:64]))
    return fetch


INSTALLED = ["benchmark_excluded.tsv", "manifest.json", "tcdb.dmnd", "tcdb.faa", "tcdb.refs.tsv", "tcdb_benchmark.dmnd", "tcdb_benchmark.faa"]


class TestSetup:
    def test_the_build_writes_the_database_its_benchmark_copy_and_a_manifest(self, tmp_path, monkeypatch, fake_diamond):
        root = tmp_path / "tcdb"
        monkeypatch.setenv("FUNSUITE_TCDB_DIR", str(root))
        manifest = tdb.build_database(root, fetch=fake_diamond, threads=2)
        assert sorted(p.name for p in root.iterdir()) == INSTALLED
        assert manifest["entries"] == 89 and manifest["systems"] == 88 and manifest["families"] == 13
        assert manifest["snapshot_date"] == "2026-11-04" and manifest["builder_version"] == tdb.BUILDER_VERSION
        assert manifest["classes_and_subclasses_named"] == 64 and manifest["families_named"] == 12
        assert manifest["substrate_ids_not_tc_numbers"] == ["1.A.165.1..1"] and manifest["systems_in_substrate_table"] == 71
        assert manifest["files"] == [pin.record() for pin in tdb.PINNED_FILES] and manifest["search_options"] == list(tdb.search_options())
        assert [d["name"] for d in manifest["downloaded"]] == ["tcdb.fasta", "families.tsv", "substrates.tsv", "browse.html"]
        # no leakage protein is in the fixture: the benchmark copy holds every protein (as on the pinned snapshot)
        assert manifest["benchmark"]["entries"] == 89 and manifest["benchmark"]["excluded_leakage"] == 0
        assert len(manifest["benchmark"]["leakage_not_found"]) == len(tdb.load_leakage()) == 247
        assert manifest["benchmark"]["leakage_sequences_searched"] == 0
        assert json.loads((root / "manifest.json").read_text()) == manifest
        faa = (root / "tcdb.faa").read_text().splitlines()
        assert faa[0] == ">1.A.1.9.2.3|Q39253" and len(faa) == 178
        assert (root / "tcdb_benchmark.faa").read_bytes() == (root / "tcdb.faa").read_bytes()
        refs = tdb.TcdbSearch(root).references({"2.A.1.3.79|OWY53006.1"})
        assert refs["2.A.1.3.79|OWY53006.1"]["tc_subfamily"] == "2.A.1.3" and refs["2.A.1.3.79|OWY53006.1"]["organism"] == "Alternaria alternata"
        health = tdb.check_tcdb_health()
        assert health["ready"] and health["entries"] == 89 and health["errors"] == [] and health["snapshot_date"] == "2026-11-04"
        database = tdb.TcdbSearch(root).database()
        assert (database.snapshot, database.benchmark, database.dmnd.name, database.fasta_pin_sha256) == ("2026-11-04", False, "tcdb.dmnd", tdb.FASTA.sha256)
        assert tdb.TcdbSearch(root, benchmark=True).database().dmnd.name == "tcdb_benchmark.dmnd"

    def test_benchmark_mode_leaves_out_the_leakage_proteins_and_their_neighbours(self, tmp_path, monkeypatch, fake_diamond):
        """Spec §5 rule 5: a TCDB protein the gold set's leakage list names (by sequence key or accession) and the proteins
        DIAMOND aligns to it at >= 95 % identity are left out of the benchmark copy, each with its reason."""
        references = {r.ref_id: r for r in tdb.parse_fasta(FASTA.read_text(encoding="utf-8").splitlines(), *_tables())[0]}
        leakage = (
            LeakageEntry(sequence_key(references["3.A.1.201.10|B0Y3B6"].sequence), "", "", "BGC0000000", "positive"),
            LeakageEntry("0" * 64, "XP_000000000.1", "P78577", "", "negative"),  # named by its UniProt accession
        )
        monkeypatch.setattr(tdb, "load_leakage", lambda: leakage)
        searched: list[str] = []

        def neighbours(dmnd: Path, query: Path, out: Path, threads: int) -> list[dict[str, Any]]:
            searched.extend(line[1:] for line in query.read_text().splitlines() if line.startswith(">"))
            hit = {"qseqid": searched[0], "length": 1, "qlen": 1, "slen": 1, "qstart": 1, "qend": 1, "sstart": 1, "send": 1, "evalue": 0.0, "bitscore": 1.0, "qcovhsp": 100.0, "scovhsp": 100.0}
            return [{**hit, "sseqid": "3.A.1.201.27|Q9HGT5", "pident": 96.0}, {**hit, "sseqid": "3.A.1.201.10|B0Y3B6", "pident": 100.0}, {**hit, "sseqid": "2.A.1.3.79|OWY53006.1", "pident": 94.9}]

        monkeypatch.setattr(tdb, "_neighbours", neighbours)
        root = tmp_path / "tcdb"
        monkeypatch.setenv("FUNSUITE_TCDB_DIR", str(root))
        manifest = tdb.build_database(root, fetch=fake_diamond, threads=2)
        assert len(searched) == 2  # the two leakage proteins found, by sequence
        benchmark = manifest["benchmark"]
        assert (benchmark["entries"], benchmark["excluded_leakage"], benchmark["excluded_neighbours"]) == (86, 2, 1)
        assert benchmark["leakage_not_found"] == [] and benchmark["leakage_sequences_searched"] == 2
        excluded = (root / "benchmark_excluded.tsv").read_text().splitlines()
        assert excluded[0] == "reference_id\treason" and [line.split("\t")[0] for line in excluded[1:]] == [
            "3.A.1.201.10|B0Y3B6",
            "3.A.1.201.27|Q9HGT5",
            "3.A.1.205.7|P78577",
        ]
        assert "neighbour at 96.0 % identity" in excluded[2] and "accession P78577" in excluded[3]
        kept = [line[1:] for line in (root / "tcdb_benchmark.faa").read_text().splitlines() if line.startswith(">")]
        assert "3.A.1.201.10|B0Y3B6" not in kept and "2.A.1.3.79|OWY53006.1" in kept and len(kept) == 86

    def test_bootstrap_builds_once_and_keeps_a_complete_installation(self, tmp_path, monkeypatch, fake_diamond, capsys):
        root = tmp_path / "tcdb"
        monkeypatch.setenv("FUNSUITE_TCDB_DIR", str(root))
        built: list[Path] = []
        real_build = tdb.build_database

        def build(root: Path, reporter=None) -> dict[str, Any]:
            built.append(root)
            return real_build(root, fetch=fake_diamond, threads=1)

        monkeypatch.setattr(tdb, "build_database", build)
        assert tdb.bootstrap_tcdb() == root and len(built) == 1
        assert "89 TCDB proteins of 13 families" in capsys.readouterr().out
        assert tdb.bootstrap_tcdb() == root and len(built) == 1
        assert "present in" in capsys.readouterr().out

    @pytest.mark.parametrize(
        ("which", "old", "new"),
        [
            ("tcdb.fasta", b"MFS general substrate transporter", b"MFS transporter"),
            ("families.tsv", b"(MFS)", b"(MFS) "),
            ("substrates.tsv", b"CHEBI:15377;water", b"CHEBI:15377;ice"),
            ("browse.html", b"Channels/Pores", b"Pores"),
        ],
    )
    def test_a_download_that_is_not_the_pinned_snapshot_installs_nothing(self, tmp_path, monkeypatch, fake_diamond, which, old, new):
        root = tmp_path / "tcdb"
        root.mkdir()
        (root / "keep.txt").write_text("the user's")

        def changed(url: str, target: Path) -> tuple[int, str]:
            size, digest = fake_diamond(url, target)
            if target.name == which:  # TCDB changed what FunSuite reads
                data = target.read_bytes()
                assert old in data
                target.write_bytes(data.replace(old, new, 1))
            return size, digest

        with pytest.raises(tdb.PinMismatch, match="TCDB changed since 2026-11-04"):
            tdb.build_database(root, fetch=changed, threads=2)
        assert sorted(p.name for p in root.iterdir()) == ["keep.txt"]

    @staticmethod
    def _with_record(monkeypatch, fake_diamond, record_bytes=None):
        """The fixture's pins with a stand-in Zenodo URL each (T673) and a download in which tcdb.org answers 404 for the FASTA and other
        bytes for the family table (a family TCDB added, as on 2026-11-06), while the record serves the pinned bytes (or ``record_bytes``)."""
        pins = tuple(dataclasses.replace(pin, fallback_url=f"https://zenodo.invalid/{pin.name}") for pin in tdb.PINNED_FILES)
        for attribute, pin in zip(("FASTA", "FAMILIES", "SUBSTRATES", "SYSTEM_PAGE"), pins, strict=True):
            monkeypatch.setattr(tdb, attribute, pin)
        monkeypatch.setattr(tdb, "PINNED_FILES", pins)
        archived = {pin.fallback_url: pin.url for pin in pins}
        asked: list[str] = []

        def served(url: str, target: Path) -> tuple[int, str]:
            asked.append(url)
            if url in archived:
                if record_bytes is not None:
                    target.write_bytes(record_bytes)
                    return len(record_bytes), hashlib.sha256(record_bytes).hexdigest()
                return fake_diamond(archived[url], target)
            if target.name == "tcdb.fasta":
                raise RuntimeError(f"Failed to download {url}: HTTP Error 404: Not Found")
            size, digest = fake_diamond(url, target)
            if target.name == "families.tsv":
                target.write_bytes(target.read_bytes() + b"1.D.423\tA family TCDB added\n")
            return size, digest

        return pins, served, asked

    def test_a_file_tcdb_org_no_longer_serves_as_pinned_is_read_from_the_zenodo_record(self, tmp_path, monkeypatch, fake_diamond, capsys):
        """T673: the record serves the pinned bytes, the build succeeds, the manifest says which source served each file, and its pins are unchanged."""
        pins, served, asked = self._with_record(monkeypatch, fake_diamond)
        root = tmp_path / "tcdb"
        manifest = tdb.build_database(root, fetch=served, threads=2)
        assert manifest["entries"] == 89 and sorted(p.name for p in root.iterdir()) == INSTALLED
        sources = {item["name"]: (item["source"], item["url"]) for item in manifest["downloaded"]}
        assert sources == {
            "tcdb.fasta": (pinned_data_record.TCDB.source, "https://zenodo.invalid/tcdb.fasta"),
            "families.tsv": (pinned_data_record.TCDB.source, "https://zenodo.invalid/families.tsv"),
            "substrates.tsv": ("tcdb.org", tdb.SUBSTRATES.url),
            "browse.html": ("tcdb.org", tdb.SYSTEM_PAGE.url),
        }
        assert asked == [pins[0].url, pins[0].fallback_url, pins[1].url, pins[1].fallback_url, pins[2].url, pins[3].url]
        assert manifest["files"] == [pin.record() for pin in pins]  # what the pre-flight compares: the pins, never the source
        out = capsys.readouterr().out
        assert out.count("tcdb.org did not serve the pinned file") == 2 and "HTTP Error 404" in out and "TCDB changed since 2026-11-04" in out

    def test_neither_tcdb_org_nor_the_record_serving_the_pinned_bytes_installs_nothing_and_names_both(self, tmp_path, monkeypatch, fake_diamond):
        _pins, served, _asked = self._with_record(monkeypatch, fake_diamond, record_bytes=b"not the pinned snapshot\n")
        root = tmp_path / "tcdb"
        root.mkdir()
        (root / "keep.txt").write_text("the user's")
        with pytest.raises(RuntimeError) as caught:
            tdb.build_database(root, fetch=served, threads=2)
        message = str(caught.value)
        assert isinstance(caught.value, tdb.PinMismatch)
        assert "neither https://example.invalid/tcdb.fasta nor the Zenodo record" in message and "https://zenodo.invalid/tcdb.fasta" in message
        assert "HTTP Error 404" in message and pinned_data_record.TCDB.doi in message
        assert sorted(p.name for p in root.iterdir()) == ["keep.txt"]

    def test_tables_in_another_order_or_a_page_with_other_families_are_the_pinned_snapshot(self, tmp_path, monkeypatch, fake_diamond):
        """The substrate script writes its lines in another order at each request, and the TC-System page lists every
        family, which the family table pins already: neither changes what is pinned."""
        root = tmp_path / "tcdb"

        def reordered(url: str, target: Path) -> tuple[int, str]:
            size, digest = fake_diamond(url, target)
            if target.name == "substrates.tsv":
                target.write_bytes(b"".join(reversed(target.read_bytes().splitlines(keepends=True))))
            if target.name == "browse.html":
                target.write_bytes(target.read_bytes() + b'<div class="tcid name">&nbsp;9.B.999:&nbsp;A New Family</div>\n')
            return size, digest

        assert tdb.build_database(root, fetch=reordered, threads=2)["entries"] == 89

    def test_nothing_installed_or_no_diamond_is_a_preflight_failure(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_TCDB_DIR", str(tmp_path / "none"))
        health = tdb.check_tcdb_health()
        assert not health["ready"] and "funsuite setup --tools tcdb" in " ".join(health["errors"])
        assert "FUNSUITE_TCDB_DIR names this directory" in " ".join(health["errors"])  # a wrong override is named
        monkeypatch.setattr(tdb, "resolve_binary", lambda name: None)
        monkeypatch.delenv("FUNSUITE_MIBIG_BLAST_ENV", raising=False)
        health = tdb.check_tcdb_health()
        assert health["binaries"]["diamond"] is False and "funsuite-mibig-blast" in " ".join(health["errors"])

    def test_a_runtime_diamond_other_than_the_one_that_built_the_database_is_refused(self, tmp_path, monkeypatch, fake_diamond):
        """T487 (row A17): the manifest's ``diamond_version`` must be the version the runtime prints."""
        root = tmp_path / "tcdb"
        monkeypatch.setenv("FUNSUITE_TCDB_DIR", str(root))
        manifest = tdb.build_database(root, fetch=fake_diamond, threads=2)
        assert manifest["diamond_version"] == "2.2.8" and tdb.check_tcdb_health()["ready"]
        monkeypatch.setattr(tdb, "diamond_version", lambda limit: "2.2.9")
        health = tdb.check_tcdb_health()
        error = next(e for e in health["errors"] if "DIAMOND" in e)
        assert not health["ready"] and "built with DIAMOND 2.2.8" in error and "is 2.2.9" in error and "funsuite setup --tools tcdb" in error
        monkeypatch.setattr(tdb, "diamond_version", lambda limit: "2.2.8")
        (root / "manifest.json").write_text(json.dumps({k: v for k, v in manifest.items() if k != "diamond_version"}))
        assert "record no DIAMOND version" in " ".join(tdb.check_tcdb_health()["errors"])

    def test_an_installation_of_other_pins_files_or_leakage_is_refused(self, tmp_path, monkeypatch, fake_diamond):
        root = tmp_path / "tcdb"
        monkeypatch.setenv("FUNSUITE_TCDB_DIR", str(root))
        tdb.build_database(root, fetch=fake_diamond, threads=2)
        manifest = json.loads((root / "manifest.json").read_text())
        (root / "tcdb.refs.tsv").write_text("truncated\n")
        assert "tcdb.refs.tsv is not the file its manifest records" in " ".join(tdb.check_tcdb_health()["errors"])
        for change in ({"builder_version": "0"}, {"snapshot_date": "2026-01-01"}, {"files": []}, {"benchmark": {"leakage_sha256": "0"}}):
            (root / "manifest.json").write_text(json.dumps({**manifest, **change}))
            assert not tdb.check_tcdb_health()["ready"], change
        (root / "manifest.json").write_text("{not json")
        assert "cannot be read" in " ".join(tdb.check_tcdb_health()["errors"])

    def test_the_setup_step_and_the_wiring(self):
        from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL

        assert "tcdb" in KNOWN_TOOLS and SETUP_STEP_BY_TOOL["tcdb"].helpers == ("mibig_blast",)
        assert SETUP_STEP_BY_TOOL["tcdb"].requires == () and SETUP_STEP_BY_TOOL["tcdb"].env is None
        assert TOOL_TIMEOUTS_MIN["tcdb"] == 1440


# --------------------------------------------------------------------------------------------------------------------
# The rows


class TestTheRows:
    def test_each_level_from_the_best_hit_at_its_own_thresholds(self, annotated):
        sample, _report = annotated
        table = _table(sample)
        assert sorted({r["locus_tag"] for r in table}) == sorted([GLIA, MDR_BGC, AQUAPORIN, WEAK_MFS, CDF, P450, FKBP, ATRB, DHA1, FUM19, MDR1])
        assert len(table) == 33
        family, subfamily = _rows(sample, GLIA)
        assert (family["feature_type"], family["feature_id"], family["feature_label"]) == ("transporter_tc", "2.A.1", "2.A.1 The Major Facilitator Superfamily (MFS)")
        assert (subfamily["feature_id"], subfamily["feature_label"]) == ("2.A.1.3", "2.A.1.3, a subfamily of 2.A.1 The Major Facilitator Superfamily (MFS)")
        assert (family["tool"], family["tool_version"], family["method"]) == ("DIAMOND", "2.2.8", "upstream:diamond@2.2.8")
        assert (family["db_name"], family["db_version"], family["evidence_class"], family["level_hint"]) == ("TCDB", "2026-11-04", "sequence_similarity", "E3")
        assert (family["identity"], family["q_coverage"], family["t_coverage"], family["score"], family["score_kind"]) == ("0.472", "0.934", "0.935", "456.0", "bitscore")
        assert (family["q_start"], family["q_end"], family["evalue"]) == ("27", "532", "2.74e-156")
        q = family["qualifiers"]
        assert (q["tc_level"], q["tc_id"], q["accession"], q["name"], q["organism"]) == (
            "family", "2.A.1.3.79", "OWY53006.1", "MFS general substrate transporter", "Alternaria alternata"
        )
        assert (q["tc_class"], q["tc_class_name"], q["tc_subclass"], q["tc_subclass_name"]) == (
            "2", "Electrochemical Potential-driven Transporters", "2.A", "Porters (uniporters, symporters, antiporters)"
        )
        assert (q["tc_family"], q["tc_family_name"], q["tc_subfamily"], q["levels_reached"]) == (
            "2.A.1", "The Major Facilitator Superfamily (MFS)", "2.A.1.3", ["family", "subfamily"]
        )
        assert q["second_best"]["tc_id"] == "2.A.1.3.65" and q["second_best"]["same_subfamily"] is True
        assert (q["targets"], q["families_hit"], q["other_family_hit"]) == (10, ["2.A.1"], False)
        # the substrates TCDB gives the best hit's system, named apart: GliA reaches no substrate level (0.472 < 0.60)
        assert q["hit_system_substrates"] == [
            {"chebi_id": "CHEBI:73175", "name": "2,3,5-triiodobenzoic acid"},
            {"chebi_id": "CHEBI:27333", "name": "xenobiotic"},
        ]
        assert not [r for r in _rows(sample, GLIA) if r["feature_type"] == "transporter_substrate"]
        assert q["thresholds"] == thresholds() and "identity >= 0.2, query coverage >= 0.4 and target coverage >= 0.4" in q["level_rule"]
        assert subfamily["qualifiers"]["tc_level"] == "subfamily" and "0.4" in subfamily["qualifiers"]["level_rule"]
        assert "substrates" not in q  # the hit's system's substrates are named apart from a transfer

    def test_a_substrate_row_per_chebi_id_only_at_the_substrate_thresholds(self, annotated):
        sample, _report = annotated
        rows = _rows(sample, AQUAPORIN)
        assert [(r["feature_type"], r["feature_id"], r["feature_label"], r["level_hint"]) for r in rows] == [
            ("transporter_substrate", "CHEBI:15377", "water", "E4"),
            ("transporter_tc", "1.A.8", "1.A.8 The Major Intrinsic Protein (MIP) Family", "E3"),
            ("transporter_tc", "1.A.8.9", "1.A.8.9, a subfamily of 1.A.8 The Major Intrinsic Protein (MIP) Family", "E3"),
        ]
        assert rows[0]["qualifiers"]["transferred_from"] == "1.A.8.9.18" and rows[0]["qualifiers"]["tc_level"] == "substrate"
        assert (rows[0]["identity"], rows[0]["q_coverage"], rows[0]["t_coverage"]) == ("0.775", "0.821", "0.91")
        atrb = _rows(sample, ATRB)
        assert [r["feature_id"] for r in atrb if r["feature_type"] == "transporter_tc"] == ["3.A.1", "3.A.1.205"]
        assert len([r for r in atrb if r["feature_type"] == "transporter_substrate"]) == 9
        assert {r["feature_id"] for r in _rows(sample, MDR1)} == {"3.A.1", "3.A.1.201", "CHEBI:315019", "CHEBI:23888"}
        assert {r["feature_id"] for r in _rows(sample, DHA1)} == {"2.A.1", "2.A.1.2", "CHEBI:18401", "CHEBI:8075"}
        # FUM19 of the fumonisin cluster at 41.1 %: an ABC-C subfamily, its substrates not transferred
        fum19 = _rows(sample, FUM19)
        assert [r["feature_id"] for r in fum19] == ["3.A.1", "3.A.1.208"] and fum19[0]["qualifiers"]["levels_reached"] == ["family", "subfamily"]
        # the Mdr1 of the BGC at 43.9 %: a subfamily, not the substrates of the system its best hit is in
        assert [r["feature_id"] for r in _rows(sample, MDR_BGC)] == ["3.A.1", "3.A.1.201"]
        assert _rows(sample, MDR_BGC)[0]["qualifiers"]["hit_system_substrates"] == [
            {"chebi_id": "CHEBI:315019", "name": "cilofungin"},
            {"chebi_id": "CHEBI:23888", "name": "drug"},
        ]

    def test_a_family_alone_just_above_its_identity_and_none_under_its_query_coverage(self, annotated):
        sample, _report = annotated
        (row,) = _rows(sample, WEAK_MFS)
        assert row["feature_id"] == "2.A.1" and row["identity"] == "0.252" and row["qualifiers"]["levels_reached"] == ["family"]
        # the cation-efflux protein's best hit (CDF, 38.8 %) covers 54.7 % of it: under the 0.60 of before T538, no row; since the
        # floors were calibrated (T538: identity 0.20, query coverage 0.40) it has its family, and no subfamily (identity under 0.40)
        (cdf,) = _rows(sample, CDF)
        assert cdf["feature_id"] == "2.A.4" and cdf["identity"] == "0.388" and cdf["q_coverage"] == "0.547"
        assert cdf["qualifiers"]["levels_reached"] == ["family"] and cdf["qualifiers"]["thresholds"]["family_min_q_coverage"] == 0.40

    def test_what_the_card_thresholds_let_through_is_recorded_as_tcdb_gives_it(self, annotated):
        """A P450 with no transmembrane helix aligns to the P450 part of a TCDB fusion entry of the ENT family, and an FKBP
        to TCDB's accessory immunophilins (class 8): the rows say so, the reconciliation's P7 compares them with the
        topology (spec §21)."""
        sample, _report = annotated
        (p450,) = _rows(sample, P450)
        assert (p450["feature_id"], p450["q_coverage"], p450["t_coverage"]) == ("2.A.57", "0.935", "0.568")
        assert p450["qualifiers"]["tc_id"] == "2.A.57.3.3" and p450["qualifiers"]["second_best"] is None
        fkbp = _rows(sample, FKBP)
        assert [r["feature_id"] for r in fkbp] == ["8.A.11", "8.A.11.1"]
        assert fkbp[0]["qualifiers"]["tc_class_name"] == "Accessory Factors Involved in Transport"
        assert fkbp[0]["qualifiers"]["families_hit"] == ["3.D.1", "8.A.11"] and fkbp[0]["qualifiers"]["other_family_hit"] is True

    def test_a_protein_with_no_hit_is_searched_and_has_no_row(self, annotated):
        sample, report = annotated
        assert _rows(sample, GLIZ) == []
        (run,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert run.keys_searched == 12 and run.keys_with_rows == 11
        assert [(db.name, db.version, db.version_source) for db in run.databases] == [("TCDB", "2026-11-04", "pinned")]
        assert run.databases[0].sha256 == tdb.FASTA.sha256

    @pytest.mark.parametrize(
        ("identity", "q", "t", "reached"),
        [
            (0.20, 0.40, 0.40, ["family"]),  # the floors T538 calibrated
            (0.20, 0.40, 0.3999, []),  # T485: the subject-coverage floor
            (0.29, 0.99, 0.0, []),  # under the identity of the waiver (T539)
            (0.1999, 0.99, 0.99, []),
            (0.2499, 0.99, 0.99, ["family"]),  # under the 0.25 of before T538
            (0.30, 0.3999, 0.99, []),
            (0.99, 0.5999, 0.99, ["family"]),  # under the 0.60 of before T538
            (0.40, 0.70, 0.70, ["family", "subfamily"]),
            (0.40, 0.99, 0.6999, ["family"]),
            (0.60, 0.80, 0.80, ["family", "subfamily", "substrate"]),
            (0.60, 0.80, 0.7999, ["family", "subfamily"]),
            (0.5999, 0.99, 0.99, ["family", "subfamily"]),
        ],
    )
    def test_the_levels_at_their_thresholds(self, identity, q, t, reached, monkeypatch):
        """The thresholds of every level, the identity waiver of the coverage floors (T539) off: it is tested below."""
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "tcdb_family_coverage_waiver", False)
        assert thresholds()["family_coverage_waiver_min_identity"] is None
        assert levels_reached(identity, q, t, thresholds()) == reached

    @pytest.mark.parametrize(
        ("identity", "q", "t", "reached", "waived"),
        [
            (0.709, 0.803, 0.346, ["family"], True),  # Af293's AFUA_5G10140: an MFS transporter over 80 % of itself, 34.6 % of a long TCDB entry
            (0.30, 0.0, 0.0, ["family"], True),  # the waiver lifts both coverage floors, at its identity
            (0.2999, 0.0, 0.0, [], False),
            (0.19, 0.0, 0.0, [], False),  # the family's own identity floor is never waived
            (0.50, 0.99, 0.99, ["family", "subfamily"], False),  # a hit that reaches the floors needs no waiver
            (0.50, 0.99, 0.20, ["family"], True),  # the subfamily keeps its own coverage (0.70), so a waived hit gets no subfamily
            (0.80, 0.30, 0.99, ["family"], True),
            (0.60, 0.80, 0.30, ["family"], True),  # ... nor the substrates
        ],
    )
    def test_the_identity_waiver_of_the_coverage_floors(self, identity, q, t, reached, waived):
        """T539 (the user's decision of 2026-10-29, option B): a best hit at an identity of at least the waiver's gets its TC family
        whatever its coverages; only the family, and only above the family's identity floor."""
        limits = thresholds()
        assert limits["family_coverage_waiver_min_identity"] == 0.30
        assert levels_reached(identity, q, t, limits) == reached and family_floors_waived(identity, q, t, limits) is waived

    def test_the_waiver_switch_and_its_identity_are_in_the_thresholds(self, monkeypatch):
        section = TOOL_DEFAULTS["bgc_annotate"]
        monkeypatch.setitem(section, "tcdb_family_coverage_waiver", False)
        assert thresholds()["family_coverage_waiver_min_identity"] is None
        monkeypatch.setitem(section, "tcdb_family_coverage_waiver", True)
        monkeypatch.setitem(section, "tcdb_family_coverage_waiver_min_identity", 0.5)
        assert thresholds()["family_coverage_waiver_min_identity"] == 0.5 and levels_reached(0.45, 0.1, 0.1, thresholds()) == []

    def test_a_row_that_rests_on_the_waiver_says_so_in_its_rule_and_its_flag(self):
        refs = _references()
        hit = {"qseqid": "q", "sseqid": "2.A.1.3.79|OWY53006.1", "pident": 70.9, "length": 400, "qlen": 500, "slen": 1157, "qstart": 1,
               "qend": 400, "sstart": 1, "send": 400, "evalue": 1e-100, "bitscore": 300.0, "qcovhsp": 80.3, "scovhsp": 34.6}
        (family,) = protein_rows([hit], refs, "2.2.8", "2026-10-21")
        q = family["qualifiers"]
        assert q["family_floors_waived"] is True and q["levels_reached"] == ["family"] and q["thresholds"]["family_coverage_waiver_min_identity"] == 0.30
        assert "or at identity >= 0.3 whatever its coverages" in q["level_rule"] and "T539" not in q["level_rule"]
        plain = protein_rows([{**hit, "qcovhsp": 80.3, "scovhsp": 80.0}], refs, "2.2.8", "2026-10-21")  # reaches the floors (and the subfamily's)
        assert {r["qualifiers"]["family_floors_waived"] for r in plain} == {False} and [r["qualifiers"]["tc_level"] for r in plain][:2] == ["family", "subfamily"]

    def test_a_family_needs_the_target_coverage_floor_and_the_row_says_it(self, tmp_path, fixture_search, monkeypatch):
        """T485 (comparison row B13): the TC family needs both coverages. A hit that covers 39.9 % of a long TCDB entry is no family;
        the rows of one that covers 40 % say the floor in their level rule and thresholds. The P450 AFUA_6G09760 aligns to 56.8 % of its
        TCDB fusion entry, so the card's floor of 0.40 leaves its 2.A.57 row (reconciliation's P7 gives it no transport role);
        the row goes only with a floor above 0.568."""
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "tcdb_family_coverage_waiver", False)  # T539's waiver would give the 39.9 % hit its family
        refs = _references()
        hit = {"qseqid": "q", "sseqid": "2.A.1.3.79|OWY53006.1", "pident": 47.2, "length": 506, "qlen": 560, "slen": 1000, "qstart": 27,
               "qend": 532, "sstart": 1, "send": 506, "evalue": 1e-100, "bitscore": 300.0, "qcovhsp": 90.0}
        assert protein_rows([{**hit, "scovhsp": 39.9}], refs, "2.2.8", "2026-10-21") == []
        (family,) = protein_rows([{**hit, "scovhsp": 40.0}], refs, "2.2.8", "2026-10-21")
        assert family["qualifiers"]["thresholds"]["family_min_t_coverage"] == 0.40 and "target coverage >= 0.4" in family["qualifiers"]["level_rule"]
        first = _tree(tmp_path / "card")
        _run(first)
        assert [r["feature_id"] for r in _rows(first, P450)] == ["2.A.57"]
        monkeypatch.setitem(TOOL_DEFAULTS["bgc_annotate"], "tcdb_family_min_t_coverage", 0.60)
        stricter = _tree(tmp_path / "stricter")
        _run(stricter)
        assert _rows(stricter, P450) == []
        assert {r["locus_tag"] for r in _table(stricter)} == {r["locus_tag"] for r in _table(first)} - {P450}

    def test_the_best_hit_is_the_highest_bit_score_then_the_lowest_evalue_then_the_id(self):
        refs = _references()
        hit = {"qseqid": "q", "pident": 50.0, "length": 100, "qlen": 120, "slen": 120, "qstart": 1, "qend": 100, "sstart": 1, "send": 100, "qcovhsp": 83.3, "scovhsp": 83.3}
        hits = [
            {**hit, "sseqid": "2.A.1.3.79|OWY53006.1", "evalue": 1e-20, "bitscore": 100.0},
            {**hit, "sseqid": "2.A.1.3.65|H2E274", "evalue": 1e-20, "bitscore": 100.0},
            {**hit, "sseqid": "3.A.1.201.10|B0Y3B6", "evalue": 1e-30, "bitscore": 100.0},
        ]
        rows = protein_rows(hits, refs, "2.2.8", "2026-10-21")
        assert rows[0]["qualifiers"]["tc_id"] == "3.A.1.201.10" and rows[0]["feature_id"] == "3.A.1"
        assert rows[0]["qualifiers"]["second_best"]["tc_id"] == "2.A.1.3.65" and rows[0]["qualifiers"]["second_best"]["same_family"] is False
        assert rows[0]["qualifiers"]["families_hit"] == ["2.A.1", "3.A.1"] and rows[0]["qualifiers"]["other_family_hit"] is True
        assert protein_rows([], refs, "2.2.8", "2026-10-21") == []

    def test_a_subject_with_no_metadata_fails_the_chunk(self):
        hit = {"qseqid": "q", "sseqid": "9.Z.9.9.9|X", "pident": 50.0, "length": 1, "qlen": 1, "slen": 1, "qstart": 1, "qend": 1, "sstart": 1, "send": 1, "evalue": 1e-9, "bitscore": 40.0, "qcovhsp": 100.0, "scovhsp": 100.0}
        with pytest.raises(ValueError, match="9.Z.9.9.9"):
            protein_rows([hit], _references(), "2.2.8", "2026-10-21")


class TestTheAnnotator:
    def test_the_summary_counts_classes_families_subfamilies_and_substrates(self, annotated):
        _sample, report = annotated
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["genes"] == 12 and summary["genes_with_row"] == 11
        assert summary["rows"] == {"gene_rows": 33, "genes": 11, "by_feature_type": {"transporter_substrate": 14, "transporter_tc": 19}}
        assert summary["genes_by_family"] == {"1.A.8": 1, "2.A.1": 3, "2.A.4": 1, "2.A.57": 1, "3.A.1": 4, "8.A.11": 1}
        assert summary["genes_by_subfamily"] == {"1.A.8.9": 1, "2.A.1.2": 1, "2.A.1.3": 1, "3.A.1.201": 2, "3.A.1.205": 1, "3.A.1.208": 1, "8.A.11.1": 1}
        assert summary["genes_by_class"]["2 Electrochemical Potential-driven Transporters"] == 5
        assert summary["genes_by_subclass"]["8.A Auxiliary transport proteins"] == 1
        assert summary["family_names"]["3.A.1"] == "The ATP-binding Cassette (ABC) Superfamily"
        assert summary["genes_with_substrate_row"] == 4 and summary["genes_by_substrate"]["CHEBI:15377 water"] == 1
        assert summary["genes_with_another_family_among_targets"] == [FKBP]
        assert summary["level_hints"] == {"transporter_tc": "E3", "transporter_substrate": "E4"}
        diamond = summary["diamond"]
        assert (diamond["proteins_searched_now"], diamond["hits_now"], diamond["proteins_with_hits_now"]) == (12, 93, 11)
        assert diamond["proteins_with_hits_below_the_family_thresholds_now"] == 0 and diamond["benchmark"] is False
        assert diamond["options"] == list(tdb.search_options()) and diamond["snapshot_date"] == "2026-11-04"

    def test_a_rerun_reads_the_cache_and_writes_the_same_bytes(self, annotated):
        sample, _report = annotated
        table = sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)
        first = table.read_bytes()
        raw = sorted(p.name for p in (sample / "bgc_annotate" / "raw" / ANNOTATOR).glob("*/*"))
        assert raw == ["diamond_tcdb.tsv"]
        report = _run(sample)
        assert FixtureSearch.calls == [12] and table.read_bytes() == first
        assert report.metadata["annotator_summaries"][ANNOTATOR]["diamond"]["proteins_from_cache"] == 12

    def test_chunks_give_the_rows_one_search_gives(self, tmp_path, fixture_search, monkeypatch):
        whole = _tree(tmp_path / "one")
        _run(whole)
        monkeypatch.setattr(Tcdb, "chunk_size", 5)
        split = _tree(tmp_path / "three")
        _run(split, cpus=1)
        assert sorted(FixtureSearch.calls) == [2, 5, 5, 12]
        read = lambda s: (s / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes()  # noqa: E731
        assert read(whole) == read(split)

    @pytest.mark.parametrize(("section", "key", "value"), [("tcdb", "max_target_seqs", 25), ("bgc_annotate", "tcdb_family_min_identity", 0.3), ("bgc_annotate", "tcdb_family_min_t_coverage", 0.5), ("bgc_annotate", "tcdb_family_coverage_waiver", False), ("bgc_annotate", "tcdb_family_coverage_waiver_min_identity", 0.5)])
    def test_the_options_and_the_thresholds_are_part_of_the_cache_key(self, tmp_path, fixture_search, monkeypatch, section, key, value):
        sample = _tree(tmp_path)
        _run(sample)
        manifest = sample / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json"
        cache_key = json.loads(manifest.read_text())["cache_key"]
        monkeypatch.setitem(TOOL_DEFAULTS[section], key, value)
        _run(sample)
        assert json.loads(manifest.read_text())["cache_key"] != cache_key and FixtureSearch.calls == [12, 12]

    def test_benchmark_mode_searches_the_benchmark_copy(self, tmp_path, fixture_search):
        sample = _tree(tmp_path)
        tcdb = Tcdb()
        tcdb.benchmark = True
        report = _run(sample, tcdb=tcdb)
        (run,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert [db.name for db in run.databases] == ["TCDB_benchmark"]
        assert "<tcdb>/tcdb_benchmark.dmnd" in run.command and report.metadata["annotator_summaries"][ANNOTATOR]["diamond"]["benchmark"] is True
        assert Tcdb.benchmark is False  # the step itself never sets it (T282 drives it)


# --------------------------------------------------------------------------------------------------------------------
# The standalone command and the adapter


def test_funsuite_tcdb_writes_its_table_and_record(tmp_path):
    proteins = [(sequence_key(seq), seq) for seq in _proteins().values()]
    identities = {sequence_key(seq): ((tag,), ("BGC_X",)) for tag, seq in _proteins().items()}
    record = run_tcdb(proteins, tmp_path / "out", 2, fresh_limit(), identities=identities, search=FixtureSearch())
    assert (record["queries"], record["queries_with_hit"], record["queries_with_family"], record["hits"]) == (12, 11, 11, 93)
    assert (record["queries_with_subfamily"], record["queries_with_substrate"]) == (8, 4)
    assert record["method"] == "upstream:diamond@2.2.8" and record["snapshot_date"] == "2026-11-04" and record["database"] == "TCDB"
    assert record["fasta"]["url"] == "https://www.tcdb.org/public/tcdb" and record["families"]["3.A.1"] == 4
    rows = list(csv.DictReader((tmp_path / "out" / annotator.STANDALONE_TABLE).open(), delimiter="\t"))
    assert len(rows) == 11 and list(rows[0]) == list(annotator.STANDALONE_COLUMNS)
    glia = next(r for r in rows if r["locus_tags"] == GLIA)
    assert (glia["tc_family"], glia["tc_subfamily"], glia["tc_id"], glia["levels_reached"], glia["second_best_tc_id"]) == (
        "2.A.1", "2.A.1.3", "2.A.1.3.79", "family;subfamily", "2.A.1.3.65"
    )
    weak = next(r for r in rows if r["locus_tags"] == WEAK_MFS)
    assert weak["tc_subfamily"] == "" and weak["levels_reached"] == "family"  # its best hit's subfamily is not transferred
    assert next(r for r in rows if r["locus_tags"] == AQUAPORIN)["substrates"] == "CHEBI:15377 water"
    assert [p.name for p in (tmp_path / "out" / "raw").iterdir()] == ["diamond_tcdb.tsv"]
    assert json.loads((tmp_path / "out" / annotator.STANDALONE_RECORD).read_text()) == record


def test_funsuite_tcdb_on_a_sample_names_the_locus_tags_and_bgcs(tmp_path, fixture_search, monkeypatch, capsys):
    from funsuite_bgc_np.cli import main

    sample = _tree(tmp_path)
    monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *args, **kwargs: None)
    monkeypatch.setattr(tdb, "TcdbSearch", FixtureSearch)
    assert main(["tcdb", str(sample), "--cpus", "2", "--log-dir", str(tmp_path / "logs")]) in (0, None)
    rows = list(csv.DictReader((sample / tdb.TCDB_DIR / annotator.STANDALONE_TABLE).open(), delimiter="\t"))
    atrb = next(r for r in rows if r["query"] == _key(ATRB))
    assert atrb["locus_tags"] == ATRB and atrb["bgc_ids"] == "BGC_GENOME" and atrb["tc_subfamily"] == "3.A.1.205"
    assert "11 of 12 protein(s) with a TC family, 8 with a subfamily, 4 with substrates" in capsys.readouterr().out
    assert main(["tcdb", str(sample), "--benchmark", "--log-dir", str(tmp_path / "logs-benchmark")]) in (0, None)
    assert json.loads((sample / tdb.TCDB_DIR / annotator.STANDALONE_RECORD).read_text())["database"] == "TCDB_benchmark"


@pytest.mark.parametrize(
    "argv, says",
    [
        (["tcdb"], "one of the two"),
        (["tcdb", "results/S", "--fasta", "x.faa"], "one of the two"),
        (["tcdb", "--fasta", "x.faa"], "--fasta needs --output"),
    ],
)
def test_the_command_asks_for_one_input(argv, says, capsys):
    from funsuite_bgc_np.cli import main

    with pytest.raises(SystemExit) as stop:
        main(argv)
    assert stop.value.code == 2 and says in capsys.readouterr().err


def test_the_command_verifies_the_tool_before_any_work(tmp_path, monkeypatch):
    from funsuite_bgc_np.cli import main

    sample = _tree(tmp_path)
    monkeypatch.setenv("FUNSUITE_TCDB_DIR", str(tmp_path / "no-data"))
    with pytest.raises(RuntimeError, match="Tool 'tcdb' failed pre-flight verification") as stop:
        main(["tcdb", str(sample), "--log-dir", str(tmp_path / "logs")])
    assert "funsuite setup --tools tcdb" in str(stop.value)
    assert not (sample / tdb.TCDB_DIR).exists()


def test_the_adapter_runs_the_command(tmp_path, monkeypatch):
    sys.path.insert(0, str(REPO_ROOT / "workflow" / "scripts"))
    try:
        from factory import ToolAdapterFactory
    finally:
        sys.path.remove(str(REPO_ROOT / "workflow" / "scripts"))
    adapter = ToolAdapterFactory.get_adapter("tcdb", timeout_min=30)
    seen: list[list[str]] = []
    monkeypatch.setattr(adapter, "_execute_command", lambda cmd, log_file=None: seen.append(cmd))
    assert adapter.run(tmp_path / "S1", tmp_path / "out", threads=3).name == "tcdb.json"
    assert adapter.run(tmp_path / "p.faa", tmp_path / "out", config={"benchmark": True}, threads=3)
    assert seen[0][:3] == ["funsuite", "tcdb", str(tmp_path / "S1")] and "--benchmark" not in seen[0]
    assert seen[1][:4] == ["funsuite", "tcdb", "--fasta", str(tmp_path / "p.faa")] and "--benchmark" in seen[1]
    assert seen[1][seen[1].index("--output") + 1] == str(tmp_path / "out")
    assert seen[1][seen[1].index("--cpus") + 1] == "3" and seen[1][seen[1].index("--timeout-min") + 1] == "30"


# --------------------------------------------------------------------------------------------------------------------
# The wiring


def test_the_annotator_is_a_default_that_needs_the_tcdb_database():
    assert ANNOTATORS[ANNOTATOR] is Tcdb and ANNOTATOR in default_annotator_names()
    assert default_annotator_names().index("tcdb") == default_annotator_names().index("merops") + 1
    assert Tcdb.reads_bgc_mining_tools == () and Tcdb.reads_runs == () and Tcdb.provides_run is None
    assert ANNOTATOR in annotators_for_bgc_mining(["funbgcex"]) and "tcdb" in annotator_tools(None)
    assert Tcdb.required_tools == ("tcdb",) and Tcdb.chunk_size == 500 and Tcdb.cpus_per_chunk is None
    for config in ("config/config.yaml", ".tests/integration/config/config.yaml"):
        text = (REPO_ROOT / config).read_text(encoding="utf-8")
        assert '    - "tcdb"' in text


# --------------------------------------------------------------------------------------------------------------------
# Integration: the real DIAMOND


def _diamond_or_skip() -> None:
    if tdb.diamond_problem():
        pytest.skip(f"DIAMOND is not reachable: {tdb.diamond_problem()}")


@pytest.mark.integration
def test_the_real_build_and_search_on_the_fixture_records(tmp_path, monkeypatch):
    """DIAMOND (``FUNSUITE_MIBIG_BLAST_ENV``) builds the database from the fixture's records and finds, for every protein,
    the best hit the installed database gave (the E-values differ: the fixture's database is smaller)."""
    _diamond_or_skip()
    fetch = _fixture_pins(monkeypatch)
    root = tmp_path / "tcdb"
    monkeypatch.setenv("FUNSUITE_TCDB_DIR", str(root))
    tdb.build_database(root, fetch=fetch, threads=2)
    assert tdb.check_tcdb_health()["ready"]
    proteins = [(sequence_key(seq), seq) for seq in _proteins().values()]
    run_tcdb(proteins, tmp_path / "out", 2, fresh_limit(), search=tdb.TcdbSearch(root))
    found = {r["query"]: r["tc_id"] for r in csv.DictReader((tmp_path / "out" / annotator.STANDALONE_TABLE).open(), delimiter="\t")}
    best: dict[str, str] = {}
    for hit in sorted(parse_hits((FIXTURE / "diamond_tcdb.tsv").read_text(encoding="utf-8")), key=lambda h: (-h["bitscore"], h["evalue"], h["sseqid"])):
        best.setdefault(hit["qseqid"], hit["sseqid"].split("|")[0])
    assert len(found) == 10 and found == {query: best[query] for query in found}


@pytest.mark.integration
def test_the_installed_database_answers_like_the_fixture(tmp_path):
    """With ``funsuite setup --tools tcdb`` run and DIAMOND reachable, the real search of the fixture's proteins gives the
    fixture's table."""
    health = tdb.check_tcdb_health()
    if not health["ready"]:
        pytest.skip("the TCDB database is not installed: " + "; ".join(health["errors"]))
    query = tmp_path / "query.faa"
    query.write_text("".join(f">{sequence_key(seq)}\n{seq}\n" for seq in _proteins().values()), encoding="utf-8")
    hits, _ = tdb.TcdbSearch().search(query, tmp_path, 2, fresh_limit())
    key = lambda h: (h["qseqid"], h["sseqid"])  # noqa: E731
    assert sorted(hits, key=key) == sorted(parse_hits((FIXTURE / "diamond_tcdb.tsv").read_text(encoding="utf-8")), key=key)
