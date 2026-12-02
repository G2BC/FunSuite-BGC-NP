"""BGC Annotate: peptidase families from MEROPS with DIAMOND (T273; ``docs/bgc_annotate.md`` §3, §4.1, §5, §7, §8, §9
and §20).

``funsuite setup --tools merops`` (:mod:`funsuite_bgc_np.merops_db`) downloads two pinned files of MEROPS 12.5
(``meropsscan.lib``, the peptidase and inhibitor units of the family type examples and holotypes, and the family table
``family.sql``), parses the library's FASTA headers, joins each unit to its family's clan and builds one DIAMOND database;
the annotator ``merops`` (:mod:`funsuite_bgc_np.bgc_annotate.merops`) searches every protein of the consolidated BGCs
against it and writes one ``peptidase_family`` row per protein from its best hit.

These tests read real data (``tests/fixtures/annotation/merops/``, README there): records of the pinned library and
statements of the pinned family table, and DIAMOND 2.2.8's real table for nine A. fumigatus Af293 proteins against the
installed database. The unit tier runs no DIAMOND: the build's ``makedb`` is a stand-in, and the search answers with the
fixture's real table (``FixtureSearch``); the integration tests at the end run the real DIAMOND.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from Bio import SeqIO
from Bio.Seq import Seq
from Bio.SeqFeature import FeatureLocation, SeqFeature
from Bio.SeqRecord import SeqRecord

from funsuite_bgc_np import merops_db as mdb
from funsuite_bgc_np import step_reports
from funsuite_bgc_np.annotation_contract import sequence_key
from funsuite_bgc_np.bgc_annotate import (
    ANNOTATORS,
    annotator_tools,
    annotators_for_bgc_mining,
    default_annotator_names,
    load_scope,
    run_bgc_annotate,
)
from funsuite_bgc_np.bgc_annotate import merops as annotator
from funsuite_bgc_np.bgc_annotate.merops import ANNOTATOR, Merops, protein_row, run_merops
from funsuite_bgc_np.consolidation.models import BgcAnnotateReport
from funsuite_bgc_np.defaults import FIXED_SECTIONS, TOOL_DEFAULTS, TOOL_TIMEOUTS_MIN
from funsuite_bgc_np.refhits_db import PinnedFile, parse_hits
from funsuite_bgc_np.reporting import TimeLimit

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "annotation" / "merops"
LIBRARY = FIXTURE / "meropsscan.sample.lib"
FAMILY_SQL = FIXTURE / "family.sample.sql"
SAMPLE = "NC_007199.1"


def fresh_limit() -> TimeLimit:
    """A ten-minute limit that starts now. A limit made when the module is imported starts at collection, so it
    ends ten minutes into the test session whatever the test does."""
    return TimeLimit.fixed("test", 600, "test")


#: The consolidated BGCs of the fixture's chromosome 6 proteins, and one test BGC holding two proteins of the rest of the
#: genome (README.md says what each protein shows).
BGCS: dict[str, list[str]] = {
    **json.loads((FIXTURE / "bgcs.json").read_text(encoding="utf-8")),
    "BGC_GENOME": ["AFUA_3G14940", "AFUA_4G12970"],
}
GLIJ, S10, MIP, M20, WEAK_S09, GLIZ, ANKYRIN = (
    "AFUA_6G09650",
    "AFUA_6G00310",
    "AFUA_6G08640",
    "AFUA_6G09600",
    "AFUA_6G09520",
    "AFUA_6G09630",
    "AFUA_6G09800",
)
INHIBITOR, KEXIN = "AFUA_3G14940", "AFUA_4G12970"
#: The three proteins whose best hit is a MEROPS non-peptidase homologue (T477): an epoxide hydrolase (S33.971, over 29.5 % of
#: its unit), an FGAM synthase (C56.972, 97 %) and an acetylcholinesterase (S09.979, 94.6 %). BGC proteins of Af293's other
#: chromosomes, searched in T477's whole-genome run (README.md).
EPOXIDE_HYDROLASE, FGAM_SYNTHASE, ACETYLCHOLINESTERASE = "AFUA_4G03270", "AFUA_5G02720", "AFUA_7G01180"
HOMOLOGUES = {
    EPOXIDE_HYDROLASE: ("S33", "S33.971", "MER0000432", "epoxide hydrolase"),
    FGAM_SYNTHASE: ("C56", "C56.972", "MER0042827", "phosphoribosylformylglycinamidine synthase"),
    ACETYLCHOLINESTERASE: ("S09", "S09.979", "MER0033188", "acetylcholinesterase"),
}


def _proteins() -> dict[str, str]:
    return {r.id: str(r.seq) for r in SeqIO.parse(str(FIXTURE / "proteins.fasta"), "fasta")}


def _key(tag: str) -> str:
    return sequence_key(_proteins()[tag])


def _families() -> dict[str, dict[str, str | None]]:
    with FAMILY_SQL.open(encoding=mdb.LIBRARY_ENCODING) as handle:
        return mdb.parse_family_table(handle)


def _references() -> dict[str, dict[str, Any]]:
    with LIBRARY.open(encoding=mdb.LIBRARY_ENCODING) as handle:
        references, _stats = mdb.parse_library(handle, _families())
    return {r.mernum: dict(r.meta) for r in references}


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


class FixtureSearch(mdb.MeropsSearch):
    """A stand-in for DIAMOND: it answers a search with the fixture's real DIAMOND 2.2.8 table (the rows of the queries
    asked) and reads the references from the fixture's real library; it keeps the table in the chunk's directory as the
    real search does and counts its calls."""

    calls: list[int] = []

    def __init__(self, root: Path | None = None) -> None:
        super().__init__(root=FIXTURE)
        self._manifest = {"builder_version": mdb.BUILDER_VERSION, "release": mdb.RELEASE, "fasta_sha256": "f" * 64, "refs_sha256": "e" * 64, "entries": 44}

    def version(self, limit: TimeLimit) -> str:
        return "2.2.8"

    def search(self, query: Path, workdir: Path, threads: int, limit: TimeLimit):
        keys = {line[1:].strip() for line in query.read_text(encoding="utf-8").splitlines() if line.startswith(">")}
        lines = [line for line in (FIXTURE / "diamond_merops.tsv").read_text(encoding="utf-8").splitlines(keepends=True) if line.split("\t")[0] in keys]
        (workdir / "diamond_merops.tsv").write_text("".join(lines), encoding="utf-8")
        type(self).calls.append(len(keys))
        return parse_hits("".join(lines)), mdb.display_command(threads)

    def references(self, ids):
        wanted = set(ids)
        return {key: value for key, value in _references().items() if key in wanted}


@pytest.fixture
def fixture_search(monkeypatch: pytest.MonkeyPatch):
    FixtureSearch.calls = []
    monkeypatch.setattr(Merops, "search_class", FixtureSearch)
    return FixtureSearch


def _run(sample: Path, cpus: int = 2) -> BgcAnnotateReport:
    scope = load_scope(sample / step_reports.BGC_MINING_REPORT)
    return run_bgc_annotate(scope, sample / step_reports.BGC_ANNOTATE_REPORT, [Merops()], cpus=cpus)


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
# The pins and the parsers (on real lines of the pinned files)


class TestThePins:
    def test_the_newest_scan_library_and_the_family_table_are_pinned(self):
        assert mdb.RELEASE == "12.5" and mdb.DB_NAME == "MEROPS"
        assert mdb.LIBRARY.url == "https://ftp.ebi.ac.uk/pub/databases/merops/current_release/meropsscan.lib"
        assert (mdb.LIBRARY.size, mdb.LIBRARY.sha256[:12]) == (1996257, "300ef75b1732")
        assert mdb.FAMILY_TABLE.url.endswith("/current_release/database_files/family.sql")
        assert (mdb.FAMILY_TABLE.size, mdb.FAMILY_TABLE.sha256[:12]) == (108782, "5283ba2a6cf0")
        assert mdb.PINNED_FILES == (mdb.LIBRARY, mdb.FAMILY_TABLE)
        assert "GNU Library General Public License" in mdb.LICENCE and "doi:10.1093/nar/gkx1134" in mdb.CITATION

    def test_the_search_options_are_the_cards_and_a_constant(self):
        assert mdb.search_options() == ("--sensitive", "--evalue", "1e-05", "--max-target-seqs", "5", "--max-hsps", "1")
        assert TOOL_DEFAULTS["merops"] == {"sensitivity": "sensitive", "evalue": 1e-5, "max_target_seqs": 5, "max_hsps": 1}
        assert "merops" in FIXED_SECTIONS and annotator.options() == TOOL_DEFAULTS["merops"]
        assert annotator.options() is not TOOL_DEFAULTS["merops"]
        command = mdb.display_command(4)
        assert command[:3] == ["diamond", "blastp", "--db"] and command[3] == "<merops>/merops.dmnd"
        assert command[command.index("--threads") + 1] == "4" and "--sensitive" in command


class TestTheHeaders:
    def test_a_plain_header(self):
        header = mdb.parse_header(">MER0001944 - carboxypeptidase O (Aspergillus saitoi) [S10.014]#S10#{peptidase unit: 68-512}~source PEPS_ASPSA~")
        assert header == mdb.MeropsHeader(
            mernum="MER0001944",
            name="carboxypeptidase O",
            organism="Aspergillus saitoi",
            merops_id="S10.014",
            family="S10",
            subfamily="S10",
            unit_kind="peptidase",
            unit_text="68-512",
            unit_ranges=((68, 512),),
            source_accession="PEPS_ASPSA",
        )

    @pytest.mark.parametrize(
        "line, name, organism, merops_id, family, subfamily, kind, ranges",
        [
            # parentheses inside the name: the organism is the last group
            (
                ">MER0018320 - peptidase B inhibitor (fungus) (Saccharomyces cerevisiae) [I09.003]#I09#{inhibitor unit: 2-75}~source IPB2_YEAST~",
                "peptidase B inhibitor (fungus)",
                "Saccharomyces cerevisiae",
                "I09.003",
                "I09",
                "I09",
                "inhibitor",
                ((2, 75),),
            ),
            # brackets inside the name: the MEROPS identifier is the last bracketed word before '#'
            (
                ">MER0030140 - ubiquitin-specific peptidase 43 [misleading] (Homo sapiens) [C19.108]#C19#{peptidase unit: 63-721}~source UBP43_HUMAN~",
                "ubiquitin-specific peptidase 43 [misleading]",
                "Homo sapiens",
                "C19.108",
                "C19",
                "C19",
                "peptidase",
                ((63, 721),),
            ),
            # an empty organism
            (">MER0000269 - togavirin () [S03.001]#S03#{peptidase unit: 1-264}~source POLS_SINDV~", "togavirin", None, "S03.001", "S03", "S03", "peptidase", ((1, 264),)),
            # a unit of two ranges, a subfamily, a name holding braces
            (
                ">MER0000321 - peptidase Vpr ({Bacillus}-type) (Bacillus subtilis) [S08.114]#S08A#{peptidase unit: 79-330, 468-570}~source SUBV_BACSU~",
                "peptidase Vpr ({Bacillus}-type)",
                "Bacillus subtilis",
                "S08.114",
                "S08",
                "S08A",
                "peptidase",
                ((79, 330), (468, 570)),
            ),
            # MEROPS's own '690--727'
            (
                ">MER0002627 - ubiquitin-specific peptidase 13 (Homo sapiens) [C19.012]#C19#{peptidase unit: 298-652, 690--727, 765-863}~source UBP13_HUMAN~",
                "ubiquitin-specific peptidase 13",
                "Homo sapiens",
                "C19.012",
                "C19",
                "C19",
                "peptidase",
                ((298, 652), (690, 727), (765, 863)),
            ),
            # an unsequenced peptidase's code (MEROPS glossary: catalytic type, 9, kind of activity)
            (
                ">MER0134112 - antigen Epi p 1 ({Epicoccum purpurascens}) (Epicoccum nigrum) [S9G.113]#Z99#{peptidase unit: 1-18}~source EPIP1_EPIPU~",
                "antigen Epi p 1 ({Epicoccum purpurascens})",
                "Epicoccum nigrum",
                "S9G.113",
                "S9G",
                "Z99",
                "peptidase",
                ((1, 18),),
            ),
            # a four-character family
            (
                ">MER0694553 - stanniocalcin-1 (Homo sapiens) [I100.001]#I100#{inhibitor unit: 34–247}~source NP_003146~",
                "stanniocalcin-1",
                "Homo sapiens",
                "I100.001",
                "I100",
                "I100",
                "inhibitor",
                ((34, 247),),
            ),
        ],
    )
    def test_real_headers_of_every_shape(self, line, name, organism, merops_id, family, subfamily, kind, ranges):
        header = mdb.parse_header(line + "\r\n")
        assert (header.name, header.organism, header.merops_id, header.family, header.subfamily) == (name, organism, merops_id, family, subfamily)
        assert (header.unit_kind, header.unit_ranges) == (kind, ranges)

    @pytest.mark.parametrize(
        "line",
        [
            ">MER0001944 carboxypeptidase O (Aspergillus saitoi) [S10.014]#S10#{peptidase unit: 68-512}~source PEPS_ASPSA~",
            ">MER0001944 - carboxypeptidase O (Aspergillus saitoi) [S10.014]#S10#{unit: 68-512}~source PEPS_ASPSA~",
            ">MER0001944 - carboxypeptidase O (Aspergillus saitoi) [S10]#S10#{peptidase unit: 68-512}~source PEPS_ASPSA~",
            ">MER0001944 - carboxypeptidase O (Aspergillus saitoi) [s10.014]#S10#{peptidase unit: 68-512}~source PEPS_ASPSA~",
            ">sp|P52719|CBPS_ASPSA carboxypeptidase",
        ],
    )
    def test_a_header_of_another_layout_is_refused(self, line):
        with pytest.raises(ValueError, match="not a MEROPS"):
            mdb.parse_header(line)

    def test_a_unit_that_is_no_list_of_ranges_is_kept_as_written(self):
        assert mdb.parse_unit("34247") == () and mdb.parse_unit("1-5, x") == ()
        header = mdb.parse_header(">MER0000001 - x (y) [S01.001]#S01A#{peptidase unit: 34247}~source A~")
        assert header.unit_text == "34247" and header.unit_ranges == ()

    def test_the_catalytic_type_is_the_familys_letter(self):
        assert [mdb.catalytic_type(f) for f in ("A01", "C111", "G01", "M19", "N10", "P01", "S9G", "T01", "U32")] == [
            "aspartic", "cysteine", "glutamic", "metallo", "asparagine", "mixed", "serine", "threonine", "unknown"
        ]
        assert mdb.catalytic_type("I09") is None and mdb.catalytic_type("I100") is None


class TestTheNonPeptidaseHomologueIdentifier:
    """T477: MEROPS's non-peptidase homologues have "a nine as the first digit after the dot" (MEROPS glossary, "Non-peptidase
    homologue", read 2026-10-28; its example is haptoglobin-1, S01.972). The glossary states it for human and mouse; the pinned
    library holds 465 such units of every organism (350 of peptidase families, 115 of inhibitor families: measured on the 5,098
    units), and no unit whose identifier opens with a letter after the dot (an uncharacterized peptidase of a model organism,
    S01.A33) or a zero is one."""

    @pytest.mark.parametrize(
        "merops_id",
        [
            "S01.972",  # the glossary's own example: haptoglobin-1
            "S33.971",  # epoxide hydrolase (Homo sapiens), AFUA_4G03270's best hit
            "C56.972",  # phosphoribosylformylglycinamidine synthase, AFUA_5G02720's
            "S09.979",  # acetylcholinesterase, AFUA_7G01180's
            "S09.951",  # brefeldin A esterase (Bacillus subtilis): an enzyme of another kind
            "C26.957",  # GMP synthase (Saccharomyces cerevisiae)
            "T01.970",  # an archaean proteasome alpha subunit
            "I04.963",  # a family of inhibitors: serine proteinase inhibitor MBM2a
            "M103.950",  # a family with three digits
            "S09.900",
            "S09.999",
        ],
    )
    def test_a_nine_after_the_dot_is_a_homologue(self, merops_id):
        assert mdb.is_non_peptidase_homologue(merops_id) is True

    @pytest.mark.parametrize(
        "merops_id",
        [
            "S09.001",  # prolyl oligopeptidase
            "S10.014",  # carboxypeptidase O, AFUA_6G00310's best hit
            "M19.013",  # GliJ
            "S08.070",  # kexin
            "S01.A33",  # an uncharacterized peptidase of a model organism: a letter after the dot
            "S01.B01",
            "M9A.007",  # an unsequenced peptidase (the glossary's aminopeptidase W): a nine in the family, a zero after the dot
            "A01.P01",  # a pseudogene (the glossary's napsin B pseudogene)
            "S09.99",
            "S09.9999",
            "S09.971 ",
            "S09.971\n",
            "s09.971",
            "S09",
            "",
        ],
    )
    def test_anything_else_is_not(self, merops_id):
        assert mdb.is_non_peptidase_homologue(merops_id) is False

    def test_the_rule_on_the_fixture_library_is_the_first_digit_after_the_dot(self):
        with LIBRARY.open(encoding=mdb.LIBRARY_ENCODING) as handle:
            references, _stats = mdb.parse_library(handle, _families())
        flagged = {r.meta["merops_id"] for r in references if r.meta["non_peptidase_homologue"]}
        assert flagged == {r.meta["merops_id"] for r in references if r.meta["merops_id"].partition(".")[2][:1] == "9"}
        assert {"S33.971", "C56.972", "S09.979", "S09.945"} <= flagged and "M19.013" not in flagged and len(flagged) == 9
        # the real names say what they are: none is the peptidase the family is named for
        names = {r.meta["merops_id"]: r.meta["name"] for r in references if r.meta["non_peptidase_homologue"]}
        assert names["S33.971"] == "epoxide hydrolase" and names["S09.979"] == "acetylcholinesterase"
        assert names["C56.972"] == "phosphoribosylformylglycinamidine synthase"

    def test_the_builder_version_moved_so_an_older_database_is_refused(self):
        assert mdb.BUILDER_VERSION == "2"
        errors = mdb.manifest_problems({"builder_version": "1", "release": mdb.RELEASE}, Path("/nowhere"))
        assert any("builder version 1" in error and "package's is 2" in error for error in errors)
        assert "non_peptidase_homologue" in mdb.METADATA_KEYS


class TestTheFamilyTable:
    def test_real_statements_name_their_columns(self):
        families = _families()
        assert families["S09"] == {
            "family": "S09",
            "name": "prolyl oligopeptidase",
            "clan": "SC",
            "subclan": None,
            "audit_to": None,
            "published": "Biochem.J. 290:205-218 (1993)",
            "for_internet": "Yes",
            "type": "peptidase",
        }
        assert families["M03"]["subclan"] == "MA(E)" and families["I78"]["type"] == "inhibitor"
        # the dump names DEL twice: the last statement (three columns) is kept
        assert families["DEL"] == {"family": "DEL", "clan": "RM", "for_internet": "No"}

    def test_quotes_escapes_and_the_crlf_of_the_dump_are_read(self):
        lines = [
            "INSERT INTO family (family, name, clan) Values ('X01', 'O\\'Neil''s peptidase, the (first)', NULL)\r\n",
            "INSERT INTO family (family, clan, for_internet) VALUES ('X02', 'XA', 'No');\r\n",
            "\r\n",
        ]
        families = mdb.parse_family_table(lines)
        assert families["X01"] == {"family": "X01", "name": "O'Neil's peptidase, the (first)", "clan": None}
        assert families["X02"]["clan"] == "XA"

    @pytest.mark.parametrize(
        "line",
        [
            "INSERT INTO clan VALUES ('A-', NULL, 'x', NULL, NULL, 'peptidase', 'Yes')",
            "INSERT INTO family (family, name) Values ('X01')",
            "INSERT INTO family (family, name) Values ('X01', 'unterminated)",
            "DROP TABLE family;",
        ],
    )
    def test_a_statement_in_another_form_is_refused(self, line):
        with pytest.raises(ValueError):
            mdb.parse_family_table([line])


class TestTheLibrary:
    def test_the_sample_records_join_their_families(self):
        with LIBRARY.open(encoding=mdb.LIBRARY_ENCODING) as handle:
            references, stats = mdb.parse_library(handle, _families())
        assert stats.records == stats.kept == len(references) == 44 and stats.left_out == {}
        assert [r.mernum for r in references] == sorted(r.mernum for r in references)
        assert stats.families_not_in_table == ["S9G"] and stats.unit_text_not_ranges == []
        meta = {r.mernum: r.meta for r in references}
        assert tuple(meta["MER0032370"]) == mdb.METADATA_KEYS  # GliJ
        assert {k: meta["MER0032370"][k] for k in ("merops_id", "family", "clan", "family_name", "catalytic_type", "inhibitor", "non_peptidase_homologue")} == {
            "merops_id": "M19.013",
            "family": "M19",
            "clan": "MJ",
            "family_name": "membrane dipeptidase",
            "catalytic_type": "metallo",
            "inhibitor": False,
            "non_peptidase_homologue": False,
        }
        assert meta["MER0032370"]["subfamily"] is None  # "#M19#": no subfamily of its own
        assert meta["MER0000364"]["subfamily"] == "S08B" and meta["MER0000364"]["family_name"] == "subtilisin"
        assert meta["MER0059865"]["inhibitor"] is True and meta["MER0059865"]["catalytic_type"] is None and meta["MER0059865"]["clan"] == "I-"
        assert meta["MER0134112"]["family_in_table"] is False and meta["MER0134112"]["clan"] is None
        # the Windows-1252 en dash of the pinned library
        assert meta["MER0694553"]["unit_text"] == "34–247" and meta["MER0694553"]["unit_ranges"] == [[34, 247]]

    def test_the_crlf_of_the_pinned_library_reads_the_same(self, tmp_path):
        crlf = tmp_path / "crlf.lib"
        crlf.write_bytes(LIBRARY.read_bytes().replace(b"\n", b"\r\n"))
        with crlf.open(encoding=mdb.LIBRARY_ENCODING, newline="") as handle:
            references, _ = mdb.parse_library(handle, _families())
        with LIBRARY.open(encoding=mdb.LIBRARY_ENCODING) as handle:
            expected, _ = mdb.parse_library(handle, _families())
        assert references == expected

    def test_a_unit_named_twice_is_refused_and_an_unusable_one_is_counted(self):
        record = ">MER0000002 - chymotrypsin A (Bos taurus) [S01.001]#S01A#{peptidase unit: 1-3}~source X~\nMKV\n"
        with pytest.raises(ValueError, match="MER0000002 is named twice"):
            mdb.parse_library((record + record).splitlines(keepends=True), {})
        bad = ">MER0000003 - x (y) [S01.002]#S01A#{peptidase unit: 1-3}~source X~\nMK*V\n"
        references, stats = mdb.parse_library((record + bad).splitlines(keepends=True), {})
        assert [r.mernum for r in references] == ["MER0000002"] and sum(stats.left_out.values()) == 1


# --------------------------------------------------------------------------------------------------------------------
# Setup and the pre-flight


def _fixture_pins(monkeypatch: pytest.MonkeyPatch):
    """The pins moved to the fixture's two files, and the download that serves them."""
    library = PinnedFile("meropsscan.lib", "https://example.invalid/meropsscan.lib", LIBRARY.stat().st_size, hashlib.sha256(LIBRARY.read_bytes()).hexdigest())
    table = PinnedFile("family.sql", "https://example.invalid/family.sql", FAMILY_SQL.stat().st_size, hashlib.sha256(FAMILY_SQL.read_bytes()).hexdigest())
    monkeypatch.setattr(mdb, "LIBRARY", library)
    monkeypatch.setattr(mdb, "FAMILY_TABLE", table)
    monkeypatch.setattr(mdb, "PINNED_FILES", (library, table))
    served = {library.url: LIBRARY, table.url: FAMILY_SQL}

    def fetch(url: str, target: Path) -> tuple[int, str]:
        data = served[url].read_bytes()
        target.write_bytes(data)
        return len(data), hashlib.sha256(data).hexdigest()

    return fetch


@pytest.fixture
def fake_diamond(monkeypatch: pytest.MonkeyPatch):
    """The fixture's pins (:func:`_fixture_pins`) and a stand-in DIAMOND."""
    fetch = _fixture_pins(monkeypatch)
    monkeypatch.setattr(mdb, "diamond_problem", lambda: None)
    monkeypatch.setattr(mdb, "diamond_binary", lambda: "/bin/diamond")
    monkeypatch.setattr(mdb, "diamond_version", lambda limit: "2.2.8")
    monkeypatch.setattr(mdb, "_makedb", lambda faa, prefix, threads: prefix.with_suffix(".dmnd").write_bytes(b"dmnd:" + faa.read_bytes()[:64]))
    return fetch


class TestSetup:
    def test_the_build_writes_the_database_its_metadata_and_a_manifest(self, tmp_path, monkeypatch, fake_diamond):
        root = tmp_path / "merops"
        monkeypatch.setenv("FUNSUITE_MEROPS_DIR", str(root))
        manifest = mdb.build_database(root, fetch=fake_diamond, threads=2)
        assert sorted(p.name for p in root.iterdir()) == ["manifest.json", "merops.dmnd", "merops.faa", "merops.refs.tsv"]
        assert manifest["entries"] == 44 and manifest["families"] == 14 and manifest["inhibitor_units"] == 3
        # T477: the units of MEROPS identifier X.9nn (the fixture's nine, none of an inhibitor family), counted with their rule
        assert manifest["non_peptidase_homologue_units"] == {
            "rule": mdb.NON_PEPTIDASE_HOMOLOGUE_RULE,
            "peptidase_families": 9,
            "inhibitor_families": 0,
        }
        assert manifest["release"] == "12.5" and manifest["builder_version"] == mdb.BUILDER_VERSION
        assert manifest["parse"]["families_not_in_table"] == ["S9G"] and manifest["family_table_families"] == 14
        assert manifest["units_by_catalytic_type"]["inhibitor"] == 3 and manifest["search_options"] == list(mdb.search_options())
        assert json.loads((root / "manifest.json").read_text()) == manifest
        faa = (root / "merops.faa").read_text().splitlines()
        assert faa[0] == ">MER0000269" and len(faa) == 88
        refs = mdb.MeropsSearch(root).references({"MER0000364"})
        assert refs["MER0000364"]["merops_id"] == "S08.070" and refs["MER0000364"]["clan"] == "SB"
        health = mdb.check_merops_health()
        assert health["ready"] and health["entries"] == 44 and health["errors"] == []
        assert mdb.MeropsSearch(root).database().library_sha256 == mdb.LIBRARY.sha256

    def test_bootstrap_builds_once_and_keeps_a_complete_installation(self, tmp_path, monkeypatch, fake_diamond, capsys):
        root = tmp_path / "merops"
        monkeypatch.setenv("FUNSUITE_MEROPS_DIR", str(root))
        built: list[Path] = []
        real_build = mdb.build_database

        def build(root: Path, reporter=None) -> dict[str, Any]:
            built.append(root)
            return real_build(root, fetch=fake_diamond, threads=1)

        monkeypatch.setattr(mdb, "build_database", build)
        assert mdb.bootstrap_merops() == root and len(built) == 1
        assert "44 MEROPS units of" in capsys.readouterr().out
        assert mdb.bootstrap_merops() == root and len(built) == 1
        assert "present in" in capsys.readouterr().out

    def test_a_download_that_is_not_the_pinned_file_installs_nothing(self, tmp_path, monkeypatch, fake_diamond):
        root = tmp_path / "merops"
        root.mkdir()
        (root / "keep.txt").write_text("the user's")

        def corrupt(url: str, target: Path) -> tuple[int, str]:
            size, digest = fake_diamond(url, target)
            return size, "0" * 64

        with pytest.raises(mdb.PinMismatch):
            mdb.build_database(root, fetch=corrupt, threads=2)
        assert sorted(p.name for p in root.iterdir()) == ["keep.txt"]

    def test_nothing_installed_or_no_diamond_is_a_preflight_failure(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_MEROPS_DIR", str(tmp_path / "none"))
        health = mdb.check_merops_health()
        assert not health["ready"] and "funsuite setup --tools merops" in " ".join(health["errors"])
        assert "FUNSUITE_MEROPS_DIR names this directory" in " ".join(health["errors"])  # a wrong override is named
        monkeypatch.setattr(mdb, "resolve_binary", lambda name: None)
        monkeypatch.delenv("FUNSUITE_MIBIG_BLAST_ENV", raising=False)
        health = mdb.check_merops_health()
        assert health["binaries"]["diamond"] is False and "funsuite-mibig-blast" in " ".join(health["errors"])

    def test_a_runtime_diamond_other_than_the_one_that_built_the_database_is_refused(self, tmp_path, monkeypatch, fake_diamond):
        """T487 (row A17): the manifest's ``diamond_version`` must be the version the runtime prints."""
        root = tmp_path / "merops"
        monkeypatch.setenv("FUNSUITE_MEROPS_DIR", str(root))
        manifest = mdb.build_database(root, fetch=fake_diamond, threads=2)
        assert manifest["diamond_version"] == "2.2.8" and mdb.check_merops_health()["ready"]
        monkeypatch.setattr(mdb, "diamond_version", lambda limit: "2.2.9")
        health = mdb.check_merops_health()
        error = next(e for e in health["errors"] if "DIAMOND" in e)
        assert not health["ready"] and "built with DIAMOND 2.2.8" in error and "is 2.2.9" in error and "funsuite setup --tools merops" in error
        monkeypatch.setattr(mdb, "diamond_version", lambda limit: "2.2.8")
        (root / "manifest.json").write_text(json.dumps({k: v for k, v in manifest.items() if k != "diamond_version"}))
        assert "record no DIAMOND version" in " ".join(mdb.check_merops_health()["errors"])

    def test_an_installation_of_other_pins_or_files_is_refused(self, tmp_path, monkeypatch, fake_diamond):
        root = tmp_path / "merops"
        monkeypatch.setenv("FUNSUITE_MEROPS_DIR", str(root))
        mdb.build_database(root, fetch=fake_diamond, threads=2)
        manifest = json.loads((root / "manifest.json").read_text())
        (root / "merops.refs.tsv").write_text("truncated\n")
        assert "merops.refs.tsv is not the file its manifest records" in " ".join(mdb.check_merops_health()["errors"])
        for change in ({"builder_version": "0"}, {"release": "12.4"}, {"files": []}):
            (root / "manifest.json").write_text(json.dumps({**manifest, **change}))
            assert not mdb.check_merops_health()["ready"], change
        (root / "manifest.json").write_text("{not json")
        assert "cannot be read" in " ".join(mdb.check_merops_health()["errors"])

    def test_the_setup_step_and_the_wiring(self):
        from funsuite_bgc_np.setup_tools import KNOWN_TOOLS, SETUP_STEP_BY_TOOL

        assert "merops" in KNOWN_TOOLS and SETUP_STEP_BY_TOOL["merops"].helpers == ("mibig_blast",)
        assert SETUP_STEP_BY_TOOL["merops"].requires == () and SETUP_STEP_BY_TOOL["merops"].env is None
        assert TOOL_TIMEOUTS_MIN["merops"] == 1440


# --------------------------------------------------------------------------------------------------------------------
# The rows


class TestTheRows:
    def test_one_row_per_protein_from_its_best_hit(self, annotated):
        sample, _report = annotated
        table = _table(sample)
        assert sorted(r["locus_tag"] for r in table) == sorted([GLIJ, S10, MIP, M20, WEAK_S09, INHIBITOR, KEXIN, *HOMOLOGUES])
        (row,) = _rows(sample, GLIJ)
        assert (row["feature_type"], row["feature_id"], row["feature_label"]) == ("peptidase_family", "M19", "M19 membrane dipeptidase")
        assert (row["tool"], row["tool_version"], row["method"]) == ("DIAMOND", "2.2.8", "upstream:diamond@2.2.8")
        assert (row["db_name"], row["db_version"], row["evidence_class"], row["level_hint"]) == ("MEROPS", "12.5", "sequence_similarity", "E3")
        assert row["qualifiers"]["non_peptidase_homologue"] is False  # a peptidase unit: M19.013 is no X.9nn
        assert (row["identity"], row["q_coverage"], row["t_coverage"], row["score"], row["score_kind"]) == ("0.974", "0.889", "1.0", "677.0", "bitscore")
        assert (row["q_start"], row["q_end"], row["evalue"]) == ("18", "362", "1.82e-249")
        q = row["qualifiers"]
        assert (q["mernum"], q["merops_id"], q["name"], q["organism"], q["source_accession"]) == (
            "MER0032370", "M19.013", "GliJ g.p. ({Aspergillus fumigatus})", "Aspergillus fumigatus", "Q5MBT8"
        )
        assert (q["clan"], q["catalytic_type"], q["inhibitor"], q["targets"], q["families_hit"], q["other_family_hit"]) == (
            "MJ", "metallo", False, 5, ["M19"], False
        )
        assert q["second_best"]["merops_id"] == "M19.001" and q["second_best"]["same_family"] is True
        assert q["second_best"]["name"] == "membrane dipeptidase" and q["second_best"]["organism"] == "Homo sapiens"
        assert q["unit_ranges"] == [[18, 366]] and q["s_start"] == 1 and q["rank"] == 1 and "T277" not in q["level_rule"] and "catalytic_integrity annotator" in q["level_rule"]

    def test_the_kexin_and_an_inhibitor(self, annotated):
        sample, _report = annotated
        (kexin,) = _rows(sample, KEXIN)
        assert kexin["feature_id"] == "S08" and kexin["qualifiers"]["merops_id"] == "S08.070" and kexin["qualifiers"]["name"] == "kexin"
        assert kexin["qualifiers"]["subfamily"] == "S08B" and kexin["qualifiers"]["clan"] == "SB"
        assert kexin["qualifiers"]["catalytic_type"] == "serine" and kexin["feature_label"] == "S08 subtilisin"
        (inhibitor,) = _rows(sample, INHIBITOR)
        assert inhibitor["feature_id"] == "I78" and inhibitor["qualifiers"]["inhibitor"] is True
        assert inhibitor["qualifiers"]["catalytic_type"] is None and inhibitor["qualifiers"]["second_best"] is None
        assert inhibitor["qualifiers"]["unit_kind"] == "inhibitor" and inhibitor["feature_label"] == "I78"

    @pytest.mark.parametrize("tag", sorted(HOMOLOGUES))
    def test_a_non_peptidase_homologue_is_labelled_so_and_hinted_e4(self, annotated, tag):
        """T477 (comparison row B08): the best hit's identifier is X.9nn, so the protein is placed in the family and is not a
        peptidase: the row says so in its label and qualifier and carries the E4 hint (a peptidase unit's family is E3)."""
        sample, _report = annotated
        family, merops_id, mernum, name = HOMOLOGUES[tag]
        (row,) = _rows(sample, tag)
        assert (row["feature_type"], row["feature_id"], row["feature_label"]) == ("peptidase_family", family, f"{family} non-peptidase homologue")
        assert row["level_hint"] == "E4" and row["evidence_class"] == "sequence_similarity"
        q = row["qualifiers"]
        assert (q["merops_id"], q["mernum"], q["name"]) == (merops_id, mernum, name)
        assert q["non_peptidase_homologue"] is True and q["inhibitor"] is False and q["family"] == family
        assert q["level_rule"].startswith("E4: DIAMOND's best hit is a MEROPS non-peptidase homologue") and "T477" not in q["level_rule"] and "never an E2 source" in q["level_rule"]
        assert (q["rank"], q["catalytic_type"]) == (1, mdb.catalytic_type(family))  # the family's own type is still recorded
        # the unit is the real X.9nn one of the pinned library
        assert _references()[mernum]["merops_id"] == merops_id and _references()[mernum]["non_peptidase_homologue"] is True

    def test_the_homologue_flag_is_the_best_hit_s_and_the_second_best_has_its_own(self, annotated):
        """AFUA_6G09520's best hit is a peptidase unit and its second best, S09.945, a homologue: the row is the best hit's."""
        sample, _report = annotated
        (row,) = _rows(sample, WEAK_S09)
        assert row["qualifiers"]["non_peptidase_homologue"] is False and row["level_hint"] == "E3"
        assert row["qualifiers"]["second_best"]["merops_id"] == "S09.945" and row["qualifiers"]["second_best"]["non_peptidase_homologue"] is True

    def test_a_weak_partial_hit_is_kept_with_its_coverage(self, annotated):
        """AFUA_6G09520, an alpha/beta-hydrolase: its best hit covers 7.3 % of it and 22.9 % of the S09 unit (E 3.39e-8);
        the row is the family DIAMOND's best hit gives, its coverages say how little of either it covers (spec §20)."""
        sample, _report = annotated
        (row,) = _rows(sample, WEAK_S09)
        assert row["feature_id"] == "S09" and (row["q_coverage"], row["t_coverage"]) == ("0.073", "0.229")
        assert row["qualifiers"]["second_best"]["merops_id"] == "S09.945" and row["qualifiers"]["second_best"]["same_family"] is True

    def test_reconciliation_counts_the_weak_partial_hit_at_most_e4(self, annotated):
        """Decision 42 (card T340): reconciliation counts a MEROPS family from a hit under half of its unit at most E4, so
        it gives no role; the row keeps its E3 hint. Of the fixture's seven rows only AFUA_6G09520's is under the floor."""
        sample, report = annotated
        assert TOOL_DEFAULTS["bgc_annotate"]["reconcile_merops_min_unit_coverage"] == 0.5
        genes = {gene.locus_tag: gene for gene in report.genes}
        weak = genes[WEAK_S09]
        # T477 (comparison row B11): the capped family is a row of the level and names no class
        assert (weak.level, weak.role, weak.protein_class, weak.subclass) == ("E4", "unknown_conserved", None, None)
        assert "MEROPS family S09 counts at most E4: its best hit covers 22.9 % of its MEROPS unit, under the floor of 0.5." in weak.summary
        assert _rows(sample, WEAK_S09)[0]["level_hint"] == "E3"
        for tag in (GLIJ, S10, MIP, M20, KEXIN):
            assert (genes[tag].level, genes[tag].role, genes[tag].protein_class) == ("E3", "other_enzymatic", "peptidase")
            assert "T340" not in genes[tag].summary
        assert (genes[INHIBITOR].level, genes[INHIBITOR].role) == ("E3", "unknown_conserved")
        # T477 (comparison rows B08, B12): the three homologues are E4 family evidence and no peptidase, and say why
        for tag, (_family, merops_id, _mernum, name) in HOMOLOGUES.items():
            gene = genes[tag]
            assert (gene.level, gene.role, gene.protein_class, gene.subclass) == ("E4", "unknown_conserved", None, None), tag
            assert f"MEROPS {merops_id} ({name}) is a non-peptidase homologue" in gene.summary and "T340" not in gene.summary, tag

    def test_a_protein_with_no_hit_is_searched_and_has_no_row(self, annotated):
        sample, report = annotated
        assert _rows(sample, GLIZ) == [] and _rows(sample, ANKYRIN) == []
        (run,) = [r for r in report.tool_runs if r.annotator == ANNOTATOR]
        assert run.keys_searched == 12 and run.keys_with_rows == 10
        assert [(db.name, db.version, db.version_source) for db in run.databases] == [("MEROPS", "12.5", "pinned")]
        assert run.databases[0].sha256 == mdb.LIBRARY.sha256

    def test_the_best_hit_is_the_highest_bit_score_then_the_lowest_evalue_then_the_mernum(self):
        refs = _references()
        hit = {"qseqid": "q", "pident": 50.0, "length": 100, "qlen": 300, "slen": 200, "qstart": 1, "qend": 100, "sstart": 1, "send": 100, "qcovhsp": 33.3, "scovhsp": 50.0}
        hits = [
            {**hit, "sseqid": "MER0001946", "evalue": 1e-20, "bitscore": 100.0},
            {**hit, "sseqid": "MER0001944", "evalue": 1e-20, "bitscore": 100.0},
            {**hit, "sseqid": "MER0000364", "evalue": 1e-30, "bitscore": 100.0},
        ]
        row = protein_row(hits, refs, "2.2.8", "12.5")
        assert row is not None and row["qualifiers"]["mernum"] == "MER0000364" and row["feature_id"] == "S08"
        assert row["qualifiers"]["second_best"]["mernum"] == "MER0001944" and row["qualifiers"]["second_best"]["same_family"] is False
        assert row["qualifiers"]["families_hit"] == ["S08", "S10"] and row["qualifiers"]["other_family_hit"] is True
        assert protein_row([], refs, "2.2.8", "12.5") is None

    def test_a_subject_with_no_metadata_fails_the_chunk(self):
        hit = {"qseqid": "q", "sseqid": "MER9999999", "pident": 50.0, "length": 1, "qlen": 1, "slen": 1, "qstart": 1, "qend": 1, "sstart": 1, "send": 1, "evalue": 1e-9, "bitscore": 40.0, "qcovhsp": 1.0, "scovhsp": 1.0}
        with pytest.raises(ValueError, match="MER9999999"):
            protein_row([hit], _references(), "2.2.8", "12.5")


class TestTheAnnotator:
    def test_the_summary_counts_families_clans_and_catalytic_types(self, annotated):
        _sample, report = annotated
        summary = report.metadata["annotator_summaries"][ANNOTATOR]
        assert summary["genes"] == 12 and summary["genes_with_row"] == 10 and summary["rows"] == {"gene_rows": 10, "genes": 10}
        assert summary["genes_by_family"] == {"C56": 1, "I78": 1, "M03": 1, "M19": 1, "M20": 1, "S08": 1, "S09": 2, "S10": 1, "S33": 1}
        assert summary["genes_by_clan"] == {"I-": 1, "MA": 1, "MH": 1, "MJ": 1, "PC": 1, "SB": 1, "SC": 4}
        assert summary["genes_by_catalytic_type"] == {"cysteine": 1, "inhibitor": 1, "metallo": 3, "serine": 5}
        assert summary["genes_with_inhibitor_unit"] == 1 and summary["genes_with_another_family_among_targets"] == []
        assert summary["genes_with_non_peptidase_homologue_hit"] == sorted(HOMOLOGUES)  # T477
        assert summary["diamond"]["proteins_searched_now"] == 12 and summary["diamond"]["hits_now"] == 37
        assert summary["diamond"]["options"] == list(mdb.search_options()) and summary["diamond"]["release"] == "12.5"

    def test_a_rerun_reads_the_cache_and_writes_the_same_bytes(self, annotated):
        sample, _report = annotated
        table = sample / step_reports.bgc_annotate_evidence_table(ANNOTATOR)
        first = table.read_bytes()
        raw = sorted(p.name for p in (sample / "bgc_annotate" / "raw" / ANNOTATOR).glob("*/*"))
        assert raw == ["diamond_merops.tsv"]
        report = _run(sample)
        assert FixtureSearch.calls == [12] and table.read_bytes() == first
        assert report.metadata["annotator_summaries"][ANNOTATOR]["diamond"]["proteins_from_cache"] == 12

    def test_chunks_give_the_rows_one_search_gives(self, tmp_path, fixture_search, monkeypatch):
        whole = _tree(tmp_path / "one")
        _run(whole)
        monkeypatch.setattr(Merops, "chunk_size", 4)
        split = _tree(tmp_path / "three")
        _run(split, cpus=1)
        assert sorted(FixtureSearch.calls) == [4, 4, 4, 12]
        read = lambda s: (s / step_reports.bgc_annotate_evidence_table(ANNOTATOR)).read_bytes()  # noqa: E731
        assert read(whole) == read(split)

    def test_the_options_and_the_database_are_part_of_the_cache_key(self, tmp_path, fixture_search, monkeypatch):
        sample = _tree(tmp_path)
        _run(sample)
        manifest = sample / "bgc_annotate" / "cache" / ANNOTATOR / "manifest.json"
        key = json.loads(manifest.read_text())["cache_key"]
        monkeypatch.setitem(TOOL_DEFAULTS["merops"], "max_target_seqs", 10)
        _run(sample)
        assert json.loads(manifest.read_text())["cache_key"] != key and FixtureSearch.calls == [12, 12]


# --------------------------------------------------------------------------------------------------------------------
# The standalone command and the adapter


def test_funsuite_merops_writes_its_table_and_record(tmp_path):
    proteins = [(sequence_key(seq), seq) for seq in _proteins().values()]
    identities = {sequence_key(seq): ((tag,), ("BGC_X",)) for tag, seq in _proteins().items()}
    record = run_merops(proteins, tmp_path / "out", 2, fresh_limit(), identities=identities, search=FixtureSearch())
    assert record["queries"] == 12 and record["queries_with_family"] == 10 and record["hits"] == 37
    assert record["method"] == "upstream:diamond@2.2.8" and record["release"] == "12.5" and record["database"] == "MEROPS"
    assert record["library"]["name"] == "meropsscan.lib" and record["families"]["S08"] == 1
    rows = list(csv.DictReader((tmp_path / "out" / annotator.STANDALONE_TABLE).open(), delimiter="\t"))
    assert len(rows) == 10 and list(rows[0]) == list(annotator.STANDALONE_COLUMNS)
    homologue = next(r for r in rows if r["locus_tags"] == ACETYLCHOLINESTERASE)
    assert (homologue["family"], homologue["merops_id"], homologue["non_peptidase_homologue"]) == ("S09", "S09.979", "true")
    glij = next(r for r in rows if r["locus_tags"] == GLIJ)
    assert (glij["family"], glij["clan"], glij["catalytic_type"], glij["inhibitor"], glij["second_best_merops_id"]) == ("M19", "MJ", "metallo", "false", "M19.001")
    assert glij["non_peptidase_homologue"] == "false"
    assert [p.name for p in (tmp_path / "out" / "raw").iterdir()] == ["diamond_merops.tsv"]
    assert json.loads((tmp_path / "out" / annotator.STANDALONE_RECORD).read_text()) == record


def test_funsuite_merops_on_a_sample_names_the_locus_tags_and_bgcs(tmp_path, fixture_search, monkeypatch, capsys):
    from funsuite_bgc_np.cli import main

    sample = _tree(tmp_path)
    monkeypatch.setattr("funsuite_bgc_np.cli.ensure_tool_ready", lambda *args, **kwargs: None)
    monkeypatch.setattr(mdb, "MeropsSearch", FixtureSearch)
    assert main(["merops", str(sample), "--cpus", "2", "--log-dir", str(tmp_path / "logs")]) in (0, None)
    rows = list(csv.DictReader((sample / mdb.MEROPS_DIR / annotator.STANDALONE_TABLE).open(), delimiter="\t"))
    kexin = next(r for r in rows if r["query"] == _key(KEXIN))
    assert kexin["locus_tags"] == KEXIN and kexin["bgc_ids"] == "BGC_GENOME" and kexin["family"] == "S08"
    assert "10 of 12 protein(s) with a MEROPS family" in capsys.readouterr().out


@pytest.mark.parametrize(
    "argv, says",
    [
        (["merops"], "one of the two"),
        (["merops", "results/S", "--fasta", "x.faa"], "one of the two"),
        (["merops", "--fasta", "x.faa"], "--fasta needs --output"),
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
    monkeypatch.setenv("FUNSUITE_MEROPS_DIR", str(tmp_path / "no-data"))
    with pytest.raises(RuntimeError, match="Tool 'merops' failed pre-flight verification") as stop:
        main(["merops", str(sample), "--log-dir", str(tmp_path / "logs")])
    assert "funsuite setup --tools merops" in str(stop.value)
    assert not (sample / mdb.MEROPS_DIR).exists()


def test_the_adapter_runs_the_command(tmp_path, monkeypatch):
    sys.path.insert(0, str(REPO_ROOT / "workflow" / "scripts"))
    try:
        from factory import ToolAdapterFactory
    finally:
        sys.path.remove(str(REPO_ROOT / "workflow" / "scripts"))
    adapter = ToolAdapterFactory.get_adapter("merops", timeout_min=30)
    seen: list[list[str]] = []
    monkeypatch.setattr(adapter, "_execute_command", lambda cmd, log_file=None: seen.append(cmd))
    assert adapter.run(tmp_path / "S1", tmp_path / "out", threads=3).name == "merops.json"
    assert adapter.run(tmp_path / "p.faa", tmp_path / "out", threads=3)
    assert seen[0][:3] == ["funsuite", "merops", str(tmp_path / "S1")]
    assert seen[1][:4] == ["funsuite", "merops", "--fasta", str(tmp_path / "p.faa")]
    assert seen[1][seen[1].index("--output") + 1] == str(tmp_path / "out")
    assert seen[1][seen[1].index("--cpus") + 1] == "3" and seen[1][seen[1].index("--timeout-min") + 1] == "30"


# --------------------------------------------------------------------------------------------------------------------
# The wiring


def test_the_annotator_is_a_default_that_needs_the_merops_database():
    assert ANNOTATORS[ANNOTATOR] is Merops and ANNOTATOR in default_annotator_names()
    assert Merops.reads_bgc_mining_tools == () and Merops.reads_runs == () and Merops.provides_run is None
    assert ANNOTATOR in annotators_for_bgc_mining(["funbgcex"]) and "merops" in annotator_tools(None)
    assert Merops.required_tools == ("merops",) and Merops.chunk_size == 500 and Merops.cpus_per_chunk is None
    for config in ("config/config.yaml", ".tests/integration/config/config.yaml"):
        text = (REPO_ROOT / config).read_text(encoding="utf-8")
        assert '    - "merops"' in text


# --------------------------------------------------------------------------------------------------------------------
# Integration: the real DIAMOND


def _diamond_or_skip() -> None:
    if mdb.diamond_problem():
        pytest.skip(f"DIAMOND is not reachable: {mdb.diamond_problem()}")


@pytest.mark.integration
def test_the_real_build_and_search_on_the_fixture_library(tmp_path, monkeypatch):
    """DIAMOND (``FUNSUITE_MIBIG_BLAST_ENV``) builds the database from the fixture's library and finds, for every protein,
    the best hit the installed database gave (the E-values differ: the fixture's library is smaller)."""
    _diamond_or_skip()
    fetch = _fixture_pins(monkeypatch)
    root = tmp_path / "merops"
    monkeypatch.setenv("FUNSUITE_MEROPS_DIR", str(root))
    mdb.build_database(root, fetch=fetch, threads=2)
    assert mdb.check_merops_health()["ready"]
    proteins = [(sequence_key(seq), seq) for seq in _proteins().values()]
    run_merops(proteins, tmp_path / "out", 2, fresh_limit(), search=mdb.MeropsSearch(root))
    found = {r["query"]: r["mernum"] for r in csv.DictReader((tmp_path / "out" / annotator.STANDALONE_TABLE).open(), delimiter="\t")}
    expected: dict[str, str] = {}
    for hit in sorted(parse_hits((FIXTURE / "diamond_merops.tsv").read_text(encoding="utf-8")), key=lambda h: (-h["bitscore"], h["evalue"], h["sseqid"])):
        expected.setdefault(hit["qseqid"], hit["sseqid"])
    assert found == expected


@pytest.mark.integration
def test_the_installed_database_answers_like_the_fixture(tmp_path):
    """With ``funsuite setup --tools merops`` run and DIAMOND reachable, the real search of the fixture's proteins gives
    the fixture's table."""
    health = mdb.check_merops_health()
    if not health["ready"]:
        pytest.skip("the MEROPS database is not installed: " + "; ".join(health["errors"]))
    query = tmp_path / "query.faa"
    query.write_text("".join(f">{sequence_key(seq)}\n{seq}\n" for seq in _proteins().values()), encoding="utf-8")
    hits, _ = mdb.MeropsSearch().search(query, tmp_path, 2, fresh_limit())
    key = lambda h: (h["qseqid"], h["sseqid"])  # noqa: E731
    assert sorted(hits, key=key) == sorted(parse_hits((FIXTURE / "diamond_merops.tsv").read_text(encoding="utf-8")), key=key)
