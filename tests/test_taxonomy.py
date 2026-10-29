"""The pinned NCBI Taxonomy: the index, its reader and its setup tool (T458; development plan 2026-10-27 §7 Q4).

``funsuite setup --tools taxdump`` (:mod:`funsuite_bgc_np.taxdump_db`) downloads one dated archive of NCBI's taxdump archive,
pinned by size and sha256, and builds the compact index :mod:`funsuite_bgc_np.taxonomy` reads: lineages, ranks, names, merged
and deleted taxids. The unit tier reads no network and no real dump: a tiny SYNTHETIC dump (invented taxa, ``Fict...``, in
NCBI's line format: ``\\t|\\t`` between fields, ``\\t|\\n`` at the end, the 13 fields of ``nodes.dmp``) stands in for the
archive, and the integration test at the end reads the real installed index when there is one. The real dump's numbers
(3,016,750 taxa, 3,652,254 indexed names, 101,411 merged and 777,620 deleted taxids on 2026-10-01) were cross-checked against an
independent naive reader in the card's live check (outcome in ``docs/remediation/tasks/T458-pinned-ncbi-taxdump-in-setup.md``).
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import sqlite3
import threading
import zipfile
from contextlib import closing
from pathlib import Path
from typing import IO

import pytest

from funsuite_bgc_np import setup_tools
from funsuite_bgc_np import taxdump_db as tdb
from funsuite_bgc_np import taxonomy as tx
from funsuite_bgc_np.pipeline_steps import STEPS
from funsuite_bgc_np.refhits_db import PinMismatch, PinnedFile

# --------------------------------------------------------------------------------------------------------------------
# A synthetic dump in NCBI's line format


def node(taxid: int, parent: int, rank: str, comments: str = "") -> str:
    """One ``nodes.dmp`` line (13 fields: the ids, the rank, then ten fields this reader does not read)."""
    return f"{taxid}\t|\t{parent}\t|\t{rank}\t|\t\t|\t4\t|\t1\t|\t1\t|\t1\t|\t0\t|\t1\t|\t1\t|\t0\t|\t{comments}\t|\n"


def name(taxid: int, text: str, name_class: str, unique: str = "") -> str:
    """One ``names.dmp`` line."""
    return f"{taxid}\t|\t{text}\t|\t{unique}\t|\t{name_class}\t|\n"


# The tree: root > domain > clade > kingdom > phylum > class > (order > family > genus > ...) with a lineage that skips order and
# family (Orphanomyces), a strain below a species, a sibling species straight under the genus, and a repeated "no rank".
NODES = [
    (1, 1, "no rank"),
    (10, 1, "domain"),
    (11, 10, "clade"),
    (12, 11, "kingdom"),
    (13, 12, "phylum"),
    (14, 13, "class"),
    (15, 14, "order"),
    (16, 15, "family"),
    (17, 16, "genus"),
    (18, 17, "subgenus"),
    (19, 18, "species"),
    (20, 19, "strain"),
    (21, 17, "species"),
    (22, 21, "varietas"),
    (23, 17, "no rank"),
    (24, 23, "no rank"),
    (25, 24, "species"),
    (30, 14, "genus"),
    (31, 30, "species"),
    (32, 31, "strain"),
]
SCIENTIFIC = {
    1: "root",
    10: "Imaginaria",
    11: "Opisthofictum",
    12: "Fictifungi",
    13: "Ascofictia",
    14: "Fictomycetes",
    15: "Fictomycetales",
    16: "Fictomycetaceae",
    17: "Fictomyces",
    18: "Fictomyces subgen. Alpha",
    19: "Fictomyces alpha",
    20: "Fictomyces alpha X1",
    21: "Fictomyces beta",
    22: "Fictomyces beta var. gamma",
    23: "unclassified Fictomyces",
    24: "Fictomyces sp. group",
    25: "Fictomyces sp. Q1",
    30: "Doublename",
    31: "Orphanomyces solo",
    32: "Orphanomyces solo Z9",
}
OTHER_NAMES = [
    (19, "Teleofictum alpha", "synonym"),
    (19, "Fictomyces alpha Smith, 1900", "authority"),
    (19, "blue fictum", "common name"),
    (20, "Teleofictum alpha X1", "equivalent name"),
    (20, "strain X1", "type material"),
    (21, "Fictomyces sp. Q9", "includes"),
    (21, "old name", "synonym"),
    (21, "Old  Name", "synonym"),  # the same key as the line before, for the same taxon and class: the one that sorts first is kept
    (17, "Doublename", "synonym"),  # a homonym: the scientific name of 30
    (17, "FICT", "acronym"),
    (31, "Orphanomyces solus", "in-part"),
]
MERGED = [(100, 19), (101, 21)]
DELETED = [200, 201, 202]


def dump_files(**changes: str) -> dict[str, str]:
    """The four files of the synthetic dump as text; ``changes`` replaces a whole file (a test's corruption)."""
    nodes = "".join(node(taxid, parent, rank) for taxid, parent, rank in NODES)
    names = "".join(name(taxid, text, "scientific name", "Doublename <Orphanomyces>" if taxid == 30 else "") for taxid, text in SCIENTIFIC.items())
    names += "".join(name(taxid, text, name_class) for taxid, text, name_class in OTHER_NAMES)
    files = {
        tx.NODES_FILE: nodes,
        tx.NAMES_FILE: names,
        tx.MERGED_FILE: "".join(f"{old}\t|\t{new}\t|\n" for old, new in MERGED),
        tx.DELNODES_FILE: "".join(f"{taxid}\t|\n" for taxid in DELETED),
    }
    files.update(changes)
    return files


def sql(path: Path, statement: str, *params: object) -> None:
    """One statement run on a copy of an index, committed and closed."""
    with closing(sqlite3.connect(path)) as connection:
        connection.execute(statement, params)
        connection.commit()


def write_dump(directory: Path, files: dict[str, str] | None = None) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for file_name, text in (files or dump_files()).items():
        (directory / file_name).write_bytes(text.encode("utf-8"))
    return directory


def opener(directory: Path):
    def open_member(file_name: str) -> IO[bytes]:
        return (directory / file_name).open("rb")

    return open_member


def build(tmp_path: Path, files: dict[str, str] | None = None, name_: str = "index") -> tuple[Path, dict]:
    source = write_dump(tmp_path / f"dump-{name_}", files)
    work = tmp_path / f"work-{name_}"
    work.mkdir()
    target = tmp_path / f"{name_}.sqlite"
    stats = tx.build_index(opener(source), target, meta={"source_sha256": "f" * 64, "snapshot_date": "2000-01-01"}, work_dir=work)
    return target, stats


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict]:
    return build(tmp_path_factory.mktemp("taxonomy"))


@pytest.fixture
def taxonomy(built: tuple[Path, dict]):
    with tx.Taxonomy(built[0]) as reader:
        yield reader


# --------------------------------------------------------------------------------------------------------------------
# The pin


class TestThePin:
    def test_the_pin_is_one_dated_monthly_archive_of_ncbis_taxdump_archive(self):
        assert re.fullmatch(r"\d{4}-\d{2}-01", tdb.SNAPSHOT_DATE), "the archive is a monthly one (the first of the month)"
        assert tdb.ARCHIVE.name == f"taxdmp_{tdb.SNAPSHOT_DATE}.zip"
        assert tdb.ARCHIVE.url == f"https://ftp.ncbi.nlm.nih.gov/pub/taxonomy/taxdump_archive/{tdb.ARCHIVE.name}"
        assert re.fullmatch(r"[0-9a-f]{64}", tdb.ARCHIVE.sha256) and re.fullmatch(r"[0-9a-f]{32}", tdb.ARCHIVE_MD5)
        assert tdb.ARCHIVE.size > 50_000_000, "the classic dump (the new_taxdump twin is twice the size and is not the pin)"

    def test_the_four_files_the_index_is_built_from(self):
        assert tx.SOURCE_MEMBERS == ("nodes.dmp", "names.dmp", "merged.dmp", "delnodes.dmp")

    def test_the_refresh_procedure_and_the_licence_statement_are_in_the_module(self):
        doc = tdb.__doc__ or ""
        for needle in ("Refreshing the pin", "taxdmp_<date>.zip", "shasum -a 256", "Molecular Data", "places no restrictions"):
            assert needle in doc


# --------------------------------------------------------------------------------------------------------------------
# What the build records


class TestTheBuild:
    def test_counts_and_name_classes(self, built):
        _, stats = built
        counts = stats["counts"]
        assert counts["nodes"] == len(NODES) and counts["merged"] == 2 and counts["deleted"] == 3
        # 20 scientific names + 9 other indexed names; authority and type material are left out; one duplicate key is dropped
        assert stats["name_classes_indexed"] == {
            "acronym": 1,
            "common name": 1,
            "equivalent name": 1,
            "in-part": 1,
            "includes": 1,
            "scientific name": 20,
            "synonym": 4,
        }
        assert stats["name_classes_not_indexed"] == {"authority": 1, "type material": 1}
        assert counts["names_read_indexed"] == 29 and counts["names"] == 28 and counts["names_duplicate_keys"] == 1
        assert "domain" in stats["ranks"] and "no rank" in stats["ranks"]

    def test_every_member_is_recorded_with_its_size_sha256_and_lines(self, tmp_path, built):
        _, stats = built
        files = dump_files()
        for file_name, text in files.items():
            raw = text.encode("utf-8")
            assert stats["members"][file_name] == {"size": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "lines": text.count("\n")}

    def test_the_index_records_its_provenance_and_counts(self, built):
        meta = tx.read_index_meta(built[0])
        assert meta["index_format"] == str(tx.INDEX_FORMAT) and meta["source_sha256"] == "f" * 64 and meta["snapshot_date"] == "2000-01-01"
        assert (meta["nodes"], meta["names"], meta["merged"], meta["deleted"]) == ("20", "28", "2", "3")

    def test_the_build_is_deterministic_and_leaves_only_the_index(self, tmp_path):
        first, _ = build(tmp_path, name_="a")
        second, _ = build(tmp_path, name_="b")
        assert first.read_bytes() == second.read_bytes()
        for directory in ("work-a", "work-b"):
            assert list((tmp_path / directory).iterdir()) == [], "the temporary database is removed"
        assert not list(tmp_path.glob("*.part"))


# --------------------------------------------------------------------------------------------------------------------
# Lineages


class TestLineages:
    def test_a_strain_has_its_lineage_root_first(self, taxonomy):
        lineage = taxonomy.lineage(20)
        assert lineage.found and lineage.status == tx.CURRENT and lineage.requested == 20 and lineage.taxid == 20
        assert [n.taxid for n in lineage.nodes] == [1, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20]
        assert lineage.taxon == tx.TaxNode(20, 19, "strain", "Fictomyces alpha X1")
        assert lineage.ranked() == (
            ("domain", "Imaginaria"),
            ("clade", "Opisthofictum"),
            ("kingdom", "Fictifungi"),
            ("phylum", "Ascofictia"),
            ("class", "Fictomycetes"),
            ("order", "Fictomycetales"),
            ("family", "Fictomycetaceae"),
            ("genus", "Fictomyces"),
            ("subgenus", "Fictomyces subgen. Alpha"),
            ("species", "Fictomyces alpha"),
            ("strain", "Fictomyces alpha X1"),
        )

    def test_species_genus_family_order_of_a_strain(self, taxonomy):
        for getter in (taxonomy.species, taxonomy.genus, taxonomy.family, taxonomy.order):
            assert getter("20") == getter(20), "a taxid may be given as a string of digits"
        assert taxonomy.species(20).taxid == 19 and taxonomy.genus(20).name == "Fictomyces"
        assert taxonomy.family(20).name == "Fictomycetaceae" and taxonomy.order(20).name == "Fictomycetales"
        # the species of a species is itself; of a genus, nothing
        assert taxonomy.species(19).taxid == 19 and taxonomy.species(17) is None
        assert taxonomy.lineage(22).species.taxid == 21 and taxonomy.lineage(22).genus.taxid == 17

    def test_a_rank_the_lineage_lacks_is_none_never_inferred(self, taxonomy):
        lineage = taxonomy.lineage(32)  # Orphanomyces: class > genus, no order and no family
        assert (lineage.species.taxid, lineage.genus.taxid) == (31, 30)
        assert lineage.family is None and lineage.order is None
        assert lineage.at_rank("class").name == "Fictomycetes" and lineage.at_rank("tribe") is None

    def test_a_rank_that_repeats_gives_the_node_nearest_the_taxon(self, taxonomy):
        lineage = taxonomy.lineage(25)  # genus > no rank > no rank > species
        assert [n.rank for n in lineage.nodes[-4:]] == ["genus", "no rank", "no rank", "species"]
        assert lineage.at_rank("no rank").taxid == 24
        assert ("no rank", "root") not in lineage.ranked()

    def test_the_root_is_its_own_parent_and_ends_the_walk(self, taxonomy):
        lineage = taxonomy.lineage(1)
        assert [n.taxid for n in lineage.nodes] == [1] and lineage.nodes[0].parent == 1
        assert taxonomy.node(1) == tx.TaxNode(1, 1, "no rank", "root")

    def test_node_is_the_exact_taxid_only(self, taxonomy):
        assert taxonomy.node(100) is None and taxonomy.node(200) is None and taxonomy.node(999) is None

    def test_a_lineage_is_remembered_and_equal(self, taxonomy):
        assert taxonomy.lineage(20) is taxonomy.lineage(20)


class TestMergedAndDeletedTaxids:
    def test_a_merged_taxid_resolves_and_says_so(self, taxonomy):
        resolution = taxonomy.resolve(100)
        assert resolution == tx.Resolution(requested=100, taxid=19, status=tx.MERGED)
        lineage = taxonomy.lineage(100)
        assert (lineage.requested, lineage.taxid, lineage.status) == (100, 19, "merged")
        assert lineage.taxon.name == "Fictomyces alpha" and lineage.species.taxid == 19
        assert taxonomy.species("101").taxid == 21

    def test_a_deleted_taxid_is_reported_and_has_no_lineage(self, taxonomy):
        assert taxonomy.resolve(200) == tx.Resolution(200, None, tx.DELETED)
        lineage = taxonomy.lineage(200)
        assert not lineage.found and lineage.status == "deleted" and lineage.nodes == () and lineage.taxon is None
        assert (lineage.species, lineage.genus, lineage.family, lineage.order) == (None, None, None, None)

    def test_a_taxid_the_dump_never_had_is_unknown_not_deleted(self, taxonomy):
        assert taxonomy.resolve(999_999) == tx.Resolution(999_999, None, tx.UNKNOWN)
        assert taxonomy.lineage(999_999).status == "unknown"

    def test_a_current_taxid_resolves_to_itself(self, taxonomy):
        assert taxonomy.resolve(19) == tx.Resolution(19, 19, tx.CURRENT)

    @pytest.mark.parametrize("bad", [True, 1.5, None, "abc", "", "-3", "٣", "12 13", [12]])
    def test_what_is_not_a_taxid_is_refused(self, taxonomy, bad):
        with pytest.raises(ValueError, match="not a taxid"):
            taxonomy.resolve(bad)

    def test_a_taxid_in_text_is_read(self):
        assert tx.as_taxid(" 330879 ") == 330879 and tx.as_taxid(7) == 7


# --------------------------------------------------------------------------------------------------------------------
# Names


class TestNames:
    def test_a_scientific_name_finds_its_taxon_whatever_the_case_or_white_space(self, taxonomy):
        for query in ("Fictomyces alpha", "fictomyces ALPHA", "  Fictomyces   alpha\t"):
            lookup = taxonomy.find(query)
            assert lookup.status == "unique" and lookup.taxids == (19,)
            assert lookup.unique == tx.NameMatch(19, "scientific name", "Fictomyces alpha", "Fictomyces alpha", "species")

    def test_a_synonym_and_an_equivalent_name_find_the_taxon_with_the_class_ncbi_gives_them(self, taxonomy):
        synonym = taxonomy.find("Teleofictum alpha").unique
        assert (synonym.taxid, synonym.name_class, synonym.name, synonym.scientific_name) == (19, "synonym", "Teleofictum alpha", "Fictomyces alpha")
        equivalent = taxonomy.find("teleofictum alpha x1").unique
        assert (equivalent.taxid, equivalent.name_class, equivalent.scientific_name, equivalent.rank) == (20, "equivalent name", "Fictomyces alpha X1", "strain")
        assert taxonomy.find("Fictomyces sp. Q9").unique.name_class == "includes"

    def test_a_name_that_is_a_scientific_name_and_a_synonym_lists_both_scientific_first(self, taxonomy):
        lookup = taxonomy.find("Doublename")
        assert lookup.status == "ambiguous" and lookup.unique is None
        assert [(m.taxid, m.name_class) for m in lookup.matches] == [(30, "scientific name"), (17, "synonym")]
        assert lookup.taxids == (30, 17) and [m.taxid for m in lookup.scientific] == [30]

    def test_authority_and_type_material_are_not_names(self, taxonomy):
        for text in ("Fictomyces alpha Smith, 1900", "strain X1"):
            assert taxonomy.find(text).status == "not_found"
            assert taxonomy.find(text, classes=None).status == "not_found"

    def test_the_other_classes_are_found_when_asked_for(self, taxonomy):
        for text, name_class, taxid in (("blue fictum", "common name", 19), ("FICT", "acronym", 17), ("Orphanomyces solus", "in-part", 31)):
            assert taxonomy.find(text).status == "not_found", "not a name of the taxon"
            assert taxonomy.find(text, classes=[name_class]).unique.taxid == taxid
            assert taxonomy.find(text, classes=None).unique.name_class == name_class

    def test_the_same_key_of_the_same_class_and_taxon_is_kept_once_deterministically(self, taxonomy):
        lookup = taxonomy.find("old name")
        assert lookup.status == "unique" and lookup.unique.name == "Old  Name"

    def test_a_name_that_is_not_there(self, taxonomy):
        lookup = taxonomy.find("Nothingus nowhere")
        assert (lookup.status, lookup.taxids, lookup.matches, lookup.unique) == ("not_found", (), (), None)

    def test_the_unique_name_of_ncbi_is_not_matched(self, taxonomy):
        assert taxonomy.find("Doublename <Orphanomyces>").status == "not_found"

    def test_normalise_name(self):
        assert tx.normalise_name("  Ünï   ÇASE\t") == "ünï çase" and tx.normalise_name("ß") == "ss"


# --------------------------------------------------------------------------------------------------------------------
# The reader is read-only, thread-safe and strict about what it opens


class TestTheReader:
    def test_reading_changes_nothing_and_leaves_no_journal(self, built):
        path = built[0]
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        with tx.Taxonomy(path) as reader:
            reader.lineage(20)
            reader.find("Doublename")
            reader.resolve(100)
        assert hashlib.sha256(path.read_bytes()).hexdigest() == before
        assert sorted(p.name for p in path.parent.glob(f"{path.name}*")) == [path.name]

    def test_a_reader_is_shared_by_threads(self, built):
        with tx.Taxonomy(built[0]) as reader:
            expected = {t: reader.lineage(t).ranked() for t in (19, 20, 22, 25, 32, 100)}
            reader._lineages.clear()
            reader._nodes.clear()
            failures: list[BaseException] = []

            def work() -> None:
                try:
                    for _ in range(50):
                        for taxid, ranked in expected.items():
                            assert reader.lineage(taxid).ranked() == ranked
                        assert reader.find("Doublename").taxids == (30, 17)
                        reader._lineages.clear()
                except BaseException as exc:  # noqa: BLE001 - reported by the test
                    failures.append(exc)

            threads = [threading.Thread(target=work) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            assert failures == []

    def test_the_cache_is_bounded(self, built, monkeypatch):
        monkeypatch.setattr(tx, "CACHE_LIMIT", 3)
        with tx.Taxonomy(built[0]) as reader:
            for taxid in (19, 20, 21, 22, 25, 31):
                reader.lineage(taxid)
            assert len(reader._lineages) <= 3 and len(reader._nodes) <= 3

    def test_a_missing_file_is_not_installed_and_names_setup(self, tmp_path):
        with pytest.raises(tx.TaxonomyNotInstalled, match="funsuite setup --tools taxdump"):
            tx.Taxonomy(tmp_path / "nothing.sqlite")

    def test_a_file_that_is_not_an_index_is_refused(self, tmp_path):
        path = tmp_path / "taxonomy.sqlite"
        path.write_bytes(b"not a database" * 100)
        with pytest.raises(tx.TaxonomyNotInstalled, match="funsuite setup --tools taxdump"):
            tx.Taxonomy(path)
        other = tmp_path / "other.sqlite"
        sql(other, "CREATE TABLE unrelated(x)")
        with pytest.raises(tx.TaxonomyNotInstalled, match="not a taxonomy index"):
            tx.Taxonomy(other)

    def test_an_index_of_another_format_is_refused(self, built, tmp_path, monkeypatch):
        copy = tmp_path / "copy.sqlite"
        copy.write_bytes(built[0].read_bytes())
        monkeypatch.setattr(tx, "INDEX_FORMAT", tx.INDEX_FORMAT + 1)
        with pytest.raises(tx.TaxonomyNotInstalled, match="index format 1"):
            tx.Taxonomy(copy)

    def test_open_installed_reads_the_asset_root_and_a_named_directory_is_strict(self, built, tmp_path, monkeypatch):
        root = tmp_path / "taxdump"
        root.mkdir()
        (root / tx.INDEX_FILE).write_bytes(built[0].read_bytes())
        monkeypatch.setenv("FUNSUITE_TAXDUMP_DIR", str(root))
        with tx.Taxonomy.open_installed() as reader:
            assert reader.provenance()["snapshot_date"] == "2000-01-01"
        monkeypatch.setenv("FUNSUITE_TAXDUMP_DIR", str(tmp_path / "elsewhere"))
        with pytest.raises(tx.TaxonomyNotInstalled, match="FUNSUITE_TAXDUMP_DIR names this directory"):
            tx.Taxonomy.open_installed()

    def test_a_walk_that_never_ends_is_a_damaged_index_not_a_hang(self, built, tmp_path):
        copy = tmp_path / "cycle.sqlite"
        copy.write_bytes(built[0].read_bytes())
        sql(copy, "UPDATE nodes SET parent = 20 WHERE taxid = 19")  # 20 -> 19 -> 20 ...
        with tx.Taxonomy(copy) as reader, pytest.raises(tx.TaxonomyFormatError, match="deeper than"):
            reader.lineage(20)
        sql(copy, "UPDATE nodes SET parent = 4242 WHERE taxid = 21")
        with tx.Taxonomy(copy) as reader, pytest.raises(tx.TaxonomyFormatError, match="parent 4242"):
            reader.lineage(21)


# --------------------------------------------------------------------------------------------------------------------
# A build refuses what it would have to guess at


def _replace_line(text: str, startswith: str, new: str) -> str:
    lines = text.splitlines(keepends=True)
    index = next(i for i, line in enumerate(lines) if line.startswith(startswith))
    lines[index] = new
    return "".join(lines)


NODES_TEXT = dump_files()[tx.NODES_FILE]
NAMES_TEXT = dump_files()[tx.NAMES_FILE]
MERGED_TEXT = dump_files()[tx.MERGED_FILE]
DELNODES_TEXT = dump_files()[tx.DELNODES_FILE]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({tx.NODES_FILE: NODES_TEXT.replace("\t|\n", "\n", 1)}, r"nodes\.dmp:1: a record does not end"),
        ({tx.NODES_FILE: NODES_TEXT + "7\t|\t1\t|\n"}, r"nodes\.dmp:21: 2 field\(s\), at least 3 expected"),
        ({tx.NODES_FILE: _replace_line(NODES_TEXT, "19\t", node(19, 18, "species").replace("19", "xx", 1))}, r"taxid 'xx' is not a taxid"),
        ({tx.NODES_FILE: NODES_TEXT + node(20, 19, "strain")}, r"a taxid is listed twice"),
        ({tx.NODES_FILE: NODES_TEXT + node(77, 1, "species")}, r"1 taxon\(s\) of nodes\.dmp have no scientific name"),
        ({tx.NODES_FILE: _replace_line(NODES_TEXT, "21\t", node(21, 555, "species"))}, r"taxid 21 has the parent 555, which is not a taxon"),
        ({tx.NODES_FILE: _replace_line(NODES_TEXT, "10\t", node(10, 10, "domain"))}, r"2 taxa are their own parent"),
        ({tx.NODES_FILE: _replace_line(NODES_TEXT, "1\t", node(1, 10, "no rank"))}, r"0 taxa are their own parent"),
        ({tx.NAMES_FILE: NAMES_TEXT + name(19, "Fictomyces alpha prime", "scientific name")}, r"more than one scientific name"),
        ({tx.NAMES_FILE: NAMES_TEXT.replace("\t|\tscientific name", "\t|\tsynonym")}, r"has no 'scientific name' line"),
        ({tx.NAMES_FILE: NAMES_TEXT + "19\t|\tx\t|\n"}, r"names\.dmp:\d+: 2 field\(s\), at least 4 expected"),
        ({tx.MERGED_FILE: MERGED_TEXT + "19\t|\t21\t|\n"}, r"both a taxon and merged or deleted"),
        ({tx.MERGED_FILE: MERGED_TEXT + "102\t|\t5000\t|\n"}, r"merged into a taxid that is not a taxon"),
        ({tx.MERGED_FILE: MERGED_TEXT + "102\t|\t100\t|\n"}, r"merged into a taxid that is not a taxon"),
        ({tx.MERGED_FILE: MERGED_TEXT + "100\t|\t21\t|\n"}, r"a taxid is listed twice"),
        ({tx.DELNODES_FILE: DELNODES_TEXT + "20\t|\n"}, r"both a taxon and merged or deleted"),
        ({tx.DELNODES_FILE: DELNODES_TEXT + "x\t|\n"}, r"delnodes\.dmp:\d+: taxid 'x' is not a taxid"),
    ],
)
def test_a_dump_that_is_not_ncbis_is_refused_naming_the_problem(tmp_path, changes, message):
    with pytest.raises(tx.TaxonomyFormatError, match=message):
        build(tmp_path, dump_files(**changes))
    assert not (tmp_path / "index.sqlite").exists() and not list(tmp_path.glob("*.part")), "no index is left behind"
    assert list((tmp_path / "work-index").iterdir()) == [], "nor the temporary database"


def test_a_file_that_is_not_utf8_is_refused(tmp_path):
    source = write_dump(tmp_path / "dump")
    (source / tx.NAMES_FILE).write_bytes(b"19\t|\tcaf\xe9\t|\t\t|\tsynonym\t|\n")
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(tx.TaxonomyFormatError, match=r"names\.dmp:1: not UTF-8"):
        tx.build_index(opener(source), tmp_path / "i.sqlite", meta={}, work_dir=work)
    assert list(work.iterdir()) == [] and not (tmp_path / "i.sqlite").exists()


def test_the_unicode_of_a_name_is_kept(tmp_path):
    files = dump_files(**{tx.NAMES_FILE: NAMES_TEXT + name(19, "Fictomyces müllerii", "synonym")})
    path, _ = build(tmp_path, files)
    with tx.Taxonomy(path) as reader:
        match = reader.find("FICTOMYCES MÜLLERII").unique
        assert match.taxid == 19 and match.name == "Fictomyces müllerii"


# --------------------------------------------------------------------------------------------------------------------
# Setup and the pre-flight, on a synthetic archive


def synthetic_archive(extra: dict[str, bytes] | None = None, files: dict[str, str] | None = None) -> bytes:
    """The synthetic dump as a zip with NCBI's other members beside the four that are read."""
    buffer = io.BytesIO()
    members = {file_name: text.encode("utf-8") for file_name, text in (files or dump_files()).items()}
    members.update({"citations.dmp": b"1\t|\tx\t|\n", "readme.txt": b"readme\n", **(extra or {})})
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as bundle:
        for file_name, data in members.items():
            bundle.writestr(zipfile.ZipInfo(file_name, date_time=(2000, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)  # fixed time: the same bytes every call
    return buffer.getvalue()


@pytest.fixture
def pinned(monkeypatch: pytest.MonkeyPatch):
    """The pin moved to a synthetic archive, and the download that serves it. Returns ``(fetch, calls)``."""

    def install(archive: bytes):
        pin = PinnedFile("taxdmp_2000-01-01.zip", "https://example.invalid/taxdmp_2000-01-01.zip", len(archive), hashlib.sha256(archive).hexdigest())
        monkeypatch.setattr(tdb, "ARCHIVE", pin)
        monkeypatch.setattr(tdb, "SNAPSHOT_DATE", "2000-01-01")
        calls: list[str] = []

        def fetch(url: str, target: Path) -> tuple[int, str]:
            calls.append(url)
            assert url == pin.url
            target.write_bytes(archive)
            return len(archive), hashlib.sha256(archive).hexdigest()

        return fetch, calls

    return install


class TestSetup:
    def test_the_build_installs_an_index_and_a_manifest_and_nothing_else(self, tmp_path, pinned, monkeypatch):
        fetch, calls = pinned(synthetic_archive())
        root = tmp_path / "taxdump"
        monkeypatch.setenv("FUNSUITE_TAXDUMP_DIR", str(root))
        manifest = tdb.build_installation(root, fetch=fetch)
        assert calls == ["https://example.invalid/taxdmp_2000-01-01.zip"]
        assert sorted(p.name for p in root.iterdir()) == ["manifest.json", "taxonomy.sqlite"], "no archive, no dump, no temporary directory"
        on_disk = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        assert on_disk == manifest
        assert manifest["tool"] == "taxdump" and manifest["snapshot_date"] == "2000-01-01" and manifest["builder_version"] == tdb.BUILDER_VERSION
        assert manifest["source"]["name"] == "taxdmp_2000-01-01.zip" and manifest["source"]["sha256"] == tdb.ARCHIVE.sha256
        assert manifest["counts"]["nodes"] == 20 and set(manifest["members_read"]) == set(tx.SOURCE_MEMBERS)
        assert manifest["index"] == {"file": "taxonomy.sqlite", "size": (root / "taxonomy.sqlite").stat().st_size, "sha256": tx.sha256_file(root / "taxonomy.sqlite")}
        assert "no restrictions" in manifest["licence"] and "baaa062" in manifest["citation"]
        with tx.Taxonomy.open_installed() as reader:
            provenance = reader.provenance()
            assert provenance["source_sha256"] == tdb.ARCHIVE.sha256 and provenance["source_name"] == "taxdmp_2000-01-01.zip"
            assert reader.species(20).name == "Fictomyces alpha"

    def test_only_the_four_members_are_read_and_nothing_is_ever_extracted(self, tmp_path, pinned, monkeypatch):
        hostile = {"../escape.txt": b"x", "/abs/escape.txt": b"x", "sub/names.dmp": b"junk"}
        fetch, _ = pinned(synthetic_archive(extra=hostile))
        root = tmp_path / "inside" / "taxdump"
        monkeypatch.setenv("FUNSUITE_TAXDUMP_DIR", str(root))
        tdb.build_installation(root, fetch=fetch)
        assert not (tmp_path / "escape.txt").exists() and not (tmp_path / "inside" / "escape.txt").exists()
        assert sorted(p.name for p in root.iterdir()) == ["manifest.json", "taxonomy.sqlite"]

    def test_an_archive_without_a_member_installs_nothing(self, tmp_path, pinned, monkeypatch):
        files = dump_files()
        del files[tx.MERGED_FILE]
        fetch, _ = pinned(synthetic_archive(files=files))
        root = tmp_path / "taxdump"
        monkeypatch.setenv("FUNSUITE_TAXDUMP_DIR", str(root))
        with pytest.raises(PinMismatch, match=r"does not hold merged\.dmp"):
            tdb.build_installation(root, fetch=fetch)
        assert list(root.iterdir()) == []

    def test_a_download_that_is_not_the_pinned_file_installs_nothing(self, tmp_path, pinned, monkeypatch):
        fetch, _ = pinned(synthetic_archive())
        root = tmp_path / "taxdump"
        root.mkdir()
        (root / "keep.txt").write_text("the user's")

        def corrupt(url: str, target: Path) -> tuple[int, str]:
            size, _digest = fetch(url, target)
            return size, "0" * 64

        with pytest.raises(PinMismatch):
            tdb.build_installation(root, fetch=corrupt)
        assert sorted(p.name for p in root.iterdir()) == ["keep.txt"]

    def test_a_failed_build_leaves_an_earlier_installation_as_it_was(self, tmp_path, pinned, monkeypatch):
        fetch, _ = pinned(synthetic_archive())
        root = tmp_path / "taxdump"
        monkeypatch.setenv("FUNSUITE_TAXDUMP_DIR", str(root))
        tdb.build_installation(root, fetch=fetch)
        before = {p.name: p.read_bytes() for p in root.iterdir()}
        broken_fetch, _ = pinned(synthetic_archive(files=dump_files(**{tx.NODES_FILE: NODES_TEXT + node(77, 1, "species")})))
        with pytest.raises(tx.TaxonomyFormatError):
            tdb.build_installation(root, fetch=broken_fetch)
        assert {p.name: p.read_bytes() for p in root.iterdir()} == before

    def test_a_crash_between_the_index_and_the_manifest_leaves_no_installation_not_a_stale_manifest(self, tmp_path, pinned, monkeypatch):
        fetch, _ = pinned(synthetic_archive())
        root = tmp_path / "taxdump"
        monkeypatch.setenv("FUNSUITE_TAXDUMP_DIR", str(root))
        tdb.build_installation(root, fetch=fetch)
        newer, _ = pinned(synthetic_archive(files=dump_files(**{tx.NAMES_FILE: NAMES_TEXT + name(19, "Newname alpha", "synonym")})))
        real_replace = tdb.os.replace

        def crash(source, target):
            if str(target).endswith("manifest.json"):
                raise OSError("disk full")
            return real_replace(source, target)

        monkeypatch.setattr(tdb.os, "replace", crash)
        with pytest.raises(OSError, match="disk full"):
            tdb.build_installation(root, fetch=newer)
        assert not (root / "manifest.json").exists() and not tdb.check_taxdump_health()["ready"]

    def test_bootstrap_builds_once_and_keeps_a_complete_installation(self, tmp_path, pinned, monkeypatch, capsys):
        fetch, calls = pinned(synthetic_archive())
        root = tmp_path / "taxdump"
        monkeypatch.setenv("FUNSUITE_TAXDUMP_DIR", str(root))
        real_build = tdb.build_installation
        monkeypatch.setattr(tdb, "build_installation", lambda r, reporter=None: real_build(r, reporter, fetch=fetch))
        assert tdb.bootstrap_taxdump() == root and len(calls) == 1
        assert "installing the NCBI Taxonomy 2000-01-01" in capsys.readouterr().out
        assert tdb.bootstrap_taxdump() == root and len(calls) == 1, "a complete installation is kept"
        assert "present in" in capsys.readouterr().out

    def test_bootstrap_builds_again_an_index_that_is_not_the_file_its_manifest_records(self, tmp_path, pinned, monkeypatch, capsys):
        fetch, calls = pinned(synthetic_archive())
        root = tmp_path / "taxdump"
        monkeypatch.setenv("FUNSUITE_TAXDUMP_DIR", str(root))
        real_build = tdb.build_installation
        monkeypatch.setattr(tdb, "build_installation", lambda r, reporter=None: real_build(r, reporter, fetch=fetch))
        tdb.bootstrap_taxdump()
        index = root / "taxonomy.sqlite"
        data = bytearray(index.read_bytes())
        data[-1] ^= 0xFF  # the same size, another byte: the pre-flight (sizes) passes, the sha256 does not
        index.write_bytes(bytes(data))
        assert tdb.check_taxdump_health()["ready"]
        tdb.bootstrap_taxdump()
        assert len(calls) == 2 and "building it again" in capsys.readouterr().out
        assert tx.sha256_file(index) == json.loads((root / "manifest.json").read_text())["index"]["sha256"]

    def test_a_newer_pin_replaces_an_installation_of_the_older_archive(self, tmp_path, pinned, monkeypatch):
        root = tmp_path / "taxdump"
        monkeypatch.setenv("FUNSUITE_TAXDUMP_DIR", str(root))
        fetch, _ = pinned(synthetic_archive())
        tdb.build_installation(root, fetch=fetch)
        first = (root / "manifest.json").read_text()
        newer = synthetic_archive(files=dump_files(**{tx.NAMES_FILE: NAMES_TEXT + name(19, "Newname alpha", "synonym")}))
        fetch2, _ = pinned(newer)
        assert not tdb.check_taxdump_health()["ready"], "the installation is of another archive"
        real_build = tdb.build_installation
        monkeypatch.setattr(tdb, "build_installation", lambda r, reporter=None: real_build(r, reporter, fetch=fetch2))
        tdb.bootstrap_taxdump()
        assert (root / "manifest.json").read_text() != first and tdb.check_taxdump_health()["ready"]
        with tx.Taxonomy.open_installed() as reader:
            assert reader.find("Newname alpha").unique.taxid == 19


class TestThePreflight:
    def test_nothing_installed_names_setup_and_a_named_directory(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FUNSUITE_TAXDUMP_DIR", str(tmp_path / "none"))
        health = tdb.check_taxdump_health()
        assert health["ready"] is False and health["assets"]["manifest"] is False
        text = " ".join(health["errors"])
        assert "funsuite setup --tools taxdump" in text and "FUNSUITE_TAXDUMP_DIR names this directory" in text
        monkeypatch.delenv("FUNSUITE_TAXDUMP_DIR")
        assert "FUNSUITE_TAXDUMP_DIR" not in " ".join(tdb.check_taxdump_health()["errors"])

    def test_a_complete_installation_is_ready(self, tmp_path, pinned, monkeypatch):
        fetch, _ = pinned(synthetic_archive())
        root = tmp_path / "taxdump"
        monkeypatch.setenv("FUNSUITE_TAXDUMP_DIR", str(root))
        tdb.build_installation(root, fetch=fetch)
        health = tdb.check_taxdump_health()
        assert health == {
            "name": "taxdump",
            "ready": True,
            "binaries": {},
            "packages": {},
            "assets": {"manifest": True, "index": True},
            "errors": [],
            "snapshot_date": "2000-01-01",
            "nodes": 20,
        }

    @pytest.fixture
    def installed(self, tmp_path, pinned, monkeypatch):
        fetch, _ = pinned(synthetic_archive())
        root = tmp_path / "taxdump"
        monkeypatch.setenv("FUNSUITE_TAXDUMP_DIR", str(root))
        tdb.build_installation(root, fetch=fetch)
        return root

    def test_an_unreadable_manifest(self, installed):
        (installed / "manifest.json").write_text("{not json")
        health = tdb.check_taxdump_health()
        assert not health["ready"] and "cannot be read" in " ".join(health["errors"])

    @pytest.mark.parametrize(
        "change",
        [
            {"builder_version": "0"},
            {"index_format": 0},
            {"source": {"name": "taxdmp_2025-01-01.zip"}},
            {"source": {"name": "taxdmp_2000-01-01.zip", "url": "https://example.invalid/taxdmp_2000-01-01.zip", "size": 1, "sha256": "0" * 64}},
            {"index": {"file": "taxonomy.sqlite", "size": 1}},
        ],
    )
    def test_an_installation_of_other_pins_or_another_builder_is_refused(self, installed, change):
        manifest = json.loads((installed / "manifest.json").read_text())
        (installed / "manifest.json").write_text(json.dumps({**manifest, **change}))
        health = tdb.check_taxdump_health()
        assert not health["ready"] and "funsuite setup --tools taxdump" in " ".join(health["errors"])

    def test_a_missing_or_truncated_index(self, installed):
        index = installed / "taxonomy.sqlite"
        data = index.read_bytes()
        index.write_bytes(data[: len(data) // 2])
        assert "is not the file its manifest records" in " ".join(tdb.check_taxdump_health()["errors"])
        index.unlink()
        health = tdb.check_taxdump_health()
        assert health["assets"]["index"] is False and "is missing" in " ".join(health["errors"])

    def test_an_index_that_is_not_one_or_does_not_name_the_pinned_archive(self, installed):
        index = installed / "taxonomy.sqlite"
        manifest = json.loads((installed / "manifest.json").read_text())
        index.write_bytes(b"x" * index.stat().st_size)  # the size the manifest records, not an index
        assert "not a taxonomy index" in " ".join(tdb.check_taxdump_health()["errors"])
        tdb.build_installation(installed, fetch=lambda url, target: _serve(target))
        sql(index, "UPDATE meta SET value = ? WHERE key = 'source_sha256'", "0" * 64)
        manifest["index"]["size"] = index.stat().st_size
        (installed / "manifest.json").write_text(json.dumps(manifest))
        assert "not built from the pinned archive" in " ".join(tdb.check_taxdump_health()["errors"])
        sql(index, "UPDATE meta SET value = ? WHERE key = 'source_sha256'", tdb.ARCHIVE.sha256)
        sql(index, "UPDATE meta SET value = '19' WHERE key = 'nodes'")
        manifest["index"]["size"] = index.stat().st_size
        (installed / "manifest.json").write_text(json.dumps(manifest))
        assert "does not hold the counts its manifest records" in " ".join(tdb.check_taxdump_health()["errors"])


def _serve(target: Path) -> tuple[int, str]:
    archive = synthetic_archive()
    target.write_bytes(archive)
    return len(archive), hashlib.sha256(archive).hexdigest()


# --------------------------------------------------------------------------------------------------------------------
# The wiring


class TestTheWiring:
    def test_the_setup_step_and_the_known_tool(self):
        step = setup_tools.SETUP_STEP_BY_TOOL["taxdump"]
        assert step.requires == () and step.after == () and step.env is None and step.helpers == () and step.rule_envs == ()
        assert step.licensed is False and "taxdump" in setup_tools.KNOWN_TOOLS
        assert [s.tool for s in setup_tools.setup_plan(["taxdump"])] == ["taxdump"]

    def test_the_health_check_and_the_bootstrap_are_the_modules(self, monkeypatch):
        seen: list[str] = []
        monkeypatch.setattr(tdb, "check_taxdump_health", lambda: seen.append("health") or {"name": "taxdump", "ready": True})
        monkeypatch.setattr(tdb, "bootstrap_taxdump", lambda reporter=None: seen.append("bootstrap"))
        assert setup_tools.check_tool_health("taxdump") == {"name": "taxdump", "ready": True}
        assert setup_tools.bootstrap_tool("taxdump") is True
        assert seen == ["health", "bootstrap"]

    def test_only_bgc_annotate_requires_it_since_t437_reads_it(self):
        """Setup installs it; the one reader is BGC Annotate's reference_homology (T437: the taxon relation of each reference hit), so that is the one
        step whose pre-flight verifies it (T444 will add the MIBiG search's)."""
        for step in STEPS:
            if step.id == "bgc_mining":  # a step with no pre-flight list of its own: consolidation's
                continue
            assert ("taxdump" in setup_tools.required_tools_for_step(step.id)) == (step.id == "bgc_annotate"), step.id
        assert "taxdump" not in setup_tools.required_tools_for_consolidation()

    def test_the_asset_root_is_third_party_taxdump(self, monkeypatch):
        from funsuite_bgc_np.tool_assets import default_asset_root

        monkeypatch.delenv("FUNSUITE_TAXDUMP_DIR")  # the synthetic index of conftest's autouse fixture (T437)

        assert tx.taxdump_root() == default_asset_root("taxdump") and tx.taxdump_root().name == "taxdump"


# --------------------------------------------------------------------------------------------------------------------
# The real installed index (after `funsuite setup --tools taxdump`)


@pytest.mark.integration
def test_the_real_taxonomy_answers_for_the_genomes_the_plan_names():
    health = tdb.check_taxdump_health()
    if not health["ready"]:
        pytest.skip("the taxonomy is not installed: " + " ".join(health["errors"]))
    with tx.Taxonomy.open_installed() as reader:
        provenance = reader.provenance()
        assert provenance["source_sha256"] == tdb.ARCHIVE.sha256
        af293 = reader.lineage(330879)
        assert (af293.taxon.name, af293.taxon.rank) == ("Aspergillus fumigatus Af293", "strain")
        assert [getter(af293).name if getter(af293) else None for getter in (lambda x: x.species, lambda x: x.genus, lambda x: x.family, lambda x: x.order)] == [
            "Aspergillus fumigatus",
            "Aspergillus",
            "Aspergillaceae",
            "Eurotiales",
        ]
        assert reader.find("Neosartorya fumigata").unique.taxid == 746128
        # P. rubens and P. chrysogenum are two species of one genus in NCBI's taxonomy; no name class links them
        rubens, chrysogenum = reader.lineage(1108849), reader.lineage(5076)
        assert rubens.species.taxid != chrysogenum.species.taxid and rubens.genus.taxid == chrysogenum.genus.taxid
        assert reader.find("Penicillium chrysogenum").taxids == (5076,) and reader.find("Penicillium rubens").taxids == (1108849,)
        assert reader.resolve(12) == tx.Resolution(12, 74109, tx.MERGED)
