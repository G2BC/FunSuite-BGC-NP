"""The Fungi-only DIAMOND database of eggNOG-mapper's search (T594, ``funsuite_bgc_np.eggnog_fungi``).

The real derivation reads the 23 GB eggNOG 7 database, so the unit tier runs it on a tiny one: a ``protein_names`` table and a
``species`` table in SQLite files, and a stand-in ``diamond`` (a Python script that answers ``getseq`` with a FASTA of six
proteins titled by their integer ids and ``makedb`` with a file). The pins are the code's own constants; the integration test at
the end checks them against the installed eggNOG 7 data (it skips, naming what is missing, without them).
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
import sys
from pathlib import Path

import pytest

from funsuite_bgc_np import eggnog as eg
from funsuite_bgc_np import eggnog_fungi as fungi
from funsuite_bgc_np.defaults import TOOL_DEFAULTS

#: Six proteins of a made-up eggNOG: ids 0 to 5, the taxids of ``protein_names`` below, and their sequences (two lines for the long one).
PROTEINS = {
    0: ("MKV", 5052),  # Aspergillus: under Fungi
    1: ("MAAAAAAAAA", 9606),  # human
    2: ("MGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGG", 4751),  # Fungi itself
    3: ("MST", 5052),
    4: ("MLLLL", 2),  # a bacterium
    5: ("MQ", 4751),
}
TAXA = {  # taxid -> lineage as eggNOG's ``species.track``
    1: "1",
    2: "1,131567,2",
    4751: "1,131567,2759,33154,4751",
    5052: "1,131567,2759,33154,4751,4890,5052",
    9606: "1,131567,2759,33154,33208,9606",
}
FUNGAL = [0, 2, 3, 5]


def _fasta_line_wrap(sequence: str) -> list[str]:
    return [sequence[i : i + 80] for i in range(0, len(sequence), 80)]


def _getseq_output() -> bytes:
    lines = []
    for protein, (sequence, _taxid) in PROTEINS.items():
        lines.append(f">{protein}")
        lines.extend(_fasta_line_wrap(sequence))
    return ("\n".join(lines) + "\n").encode()


def _expected(ids: list[int] = FUNGAL) -> dict[str, object]:
    kept = b"".join(
        (f">{p}\n" + "".join(f"{line}\n" for line in _fasta_line_wrap(PROTEINS[p][0]))).encode() for p in ids
    )
    database = b"DMND" + kept  # what the stand-in ``diamond makedb`` writes
    return {
        "taxa": 2,
        "proteins": len(ids),
        "letters": sum(len(PROTEINS[p][0]) for p in ids),
        "fasta_sha256": hashlib.sha256(kept).hexdigest(),
        "size": len(database),
        "sha256": hashlib.sha256(database).hexdigest(),
    }


def _install(root: Path) -> Path:
    """A data directory with the three source files (the two SQLite databases real, the DIAMOND database a placeholder) and a
    stand-in ``diamond`` in ``root/bin``; returns the stand-in."""
    root.mkdir(parents=True, exist_ok=True)
    taxa = sqlite3.connect(root / "eggnog.taxa.db")
    taxa.execute("CREATE TABLE species (taxid INT PRIMARY KEY, parent INT, spname TEXT, common TEXT, rank TEXT, track TEXT)")
    taxa.executemany("INSERT INTO species VALUES (?, NULL, '', '', '', ?)", sorted(TAXA.items()))
    taxa.commit()
    taxa.close()
    names = sqlite3.connect(root / "eggnog.db")
    names.execute("CREATE TABLE protein_names (id INTEGER PRIMARY KEY, name TEXT NOT NULL, taxid INTEGER NOT NULL)")
    names.executemany("INSERT INTO protein_names VALUES (?, ?, ?)", [(p, f"{t}.P{p}", t) for p, (_s, t) in PROTEINS.items()])
    names.commit()
    names.close()
    (root / "eggnog_proteins.dmnd").write_bytes(b"the whole database")
    (root / "bin").mkdir(exist_ok=True)
    diamond = root / "bin" / "diamond"
    diamond.write_text(
        f"#!{sys.executable}\n"
        "import sys\n"
        "command = sys.argv[1]\n"
        "if command == 'getseq':\n"
        f"    sys.stdout.buffer.write({_getseq_output()!r})\n"
        "elif command == 'makedb':\n"
        "    args = sys.argv[2:]\n"
        "    source = open(args[args.index('--in') + 1], 'rb').read()\n"
        "    open(args[args.index('--db') + 1] + '.dmnd', 'wb').write(b'DMND' + source)\n"
        "elif command == 'dbinfo':\n"  # the counts DIAMOND reads in the database, in its own layout
        "    lines = open(sys.argv[sys.argv.index('--db') + 1], 'rb').read()[4:].decode().splitlines()\n"
        "    print('Database format version  3')\n"
        "    print('          Diamond build  178')\n"
        "    print('              Sequences  %d' % sum(line.startswith('>') for line in lines))\n"
        "    print('                Letters  %d' % sum(len(line) for line in lines if not line.startswith('>')))\n"
        "else:\n"
        "    sys.exit(2)\n",
        encoding="utf-8",
    )
    diamond.chmod(0o755)
    return diamond


SOURCE = {name: {"size": 1, "sha256": "a" * 64} for name in fungi.SOURCE_FILES}


def _build(root: Path, diamond: Path, **overrides):
    return fungi.build_database(
        root,
        diamond,
        "2.1.24",
        SOURCE,
        threads=2,
        say=lambda message: None,
        expected={**fungi.pins(), **_expected(), **overrides},
    )


class TestTheSelection:
    def test_the_fungi_are_the_taxa_whose_lineage_holds_4751_and_their_proteins(self, tmp_path):
        _install(tmp_path)
        assert fungi.fungal_taxids(tmp_path / "eggnog.taxa.db") == [4751, 5052]  # the taxon itself and its descendants, no other
        flags, count = fungi.fungal_protein_flags(tmp_path / "eggnog.db", [4751, 5052])
        assert count == 4 and [i for i, flag in enumerate(flags) if flag] == FUNGAL and len(flags) == 6
        # the databases are read, never written
        before = (tmp_path / "eggnog.db").read_bytes()
        fungi.fungal_protein_flags(tmp_path / "eggnog.db", [4751])
        assert (tmp_path / "eggnog.db").read_bytes() == before

    def test_a_lineage_is_matched_by_its_whole_taxid_never_by_a_prefix(self, tmp_path):
        """4751 is a taxid and ``47510`` is not it: the lineage is split at the commas."""
        _install(tmp_path)
        taxa = sqlite3.connect(tmp_path / "eggnog.taxa.db")
        taxa.execute("INSERT INTO species VALUES (47510, NULL, '', '', '', '1,47510')")
        taxa.execute("INSERT INTO species VALUES (14751, NULL, '', '', '', '1,14751')")
        taxa.commit()
        taxa.close()
        assert fungi.fungal_taxids(tmp_path / "eggnog.taxa.db") == [4751, 5052]

    def test_an_unreadable_database_is_a_named_error(self, tmp_path):
        with pytest.raises(fungi.FungiDatabaseError, match="eggNOG's taxonomy cannot be read"):
            fungi.fungal_taxids(tmp_path / "missing.db")
        with pytest.raises(fungi.FungiDatabaseError, match="its protein table cannot be read"):
            fungi.fungal_protein_flags(tmp_path / "missing.db", [4751])


class TestTheBuild:
    def test_the_fungal_proteins_are_kept_in_diamonds_order_hashed_counted_and_made_into_a_database(self, tmp_path):
        diamond = _install(tmp_path)
        block = _build(tmp_path, diamond)
        expected = _expected()
        assert (block["proteins"], block["letters"], block["fasta_sha256"]) == (expected["proteins"], expected["letters"], expected["fasta_sha256"])
        assert block["scope"] == "fungi" and block["taxid"] == 4751 and block["method"] == "funsuite-heuristic:eggnog-fungi-subset"
        database = tmp_path / fungi.DATABASE_FILE
        assert database.is_file() and block["size"] == database.stat().st_size and block["sha256"] == fungi.sha256_of(database)
        # the stand-in makedb wrote what it was given: the FASTA of the Fungi, the titles the integer ids (so emapper reads them as before)
        content = database.read_bytes()[4:].decode()
        assert re.findall(r"^>(\d+)$", content, flags=re.MULTILINE) == ["0", "2", "3", "5"]
        assert ">1" not in content and ">4" not in content
        assert block["source"] == SOURCE and block["diamond_version"] == "2.1.24"
        # the build leaves no temporary directory behind and the intermediate FASTA is not kept
        assert sorted(path.name for path in tmp_path.iterdir() if path.name.startswith(".")) == []
        assert not list(tmp_path.glob("*.faa"))

    @pytest.mark.parametrize(
        ("override", "message"),
        [
            ({"taxa": 4}, "places 2 taxa under 4751, not the pinned 4"),
            ({"proteins": 5}, "gives 4 proteins to those taxa, not the pinned 5"),
            ({"letters": 1}, r"letters \d+, not the pinned 1"),
            ({"fasta_sha256": "0" * 64}, "fasta_sha256 .* not the pinned 0{64}"),
            ({"size": 1}, r"makedb made a database of \d+ bytes with 4 sequences and \d+ letters \(diamond dbinfo\), not the pinned 1 bytes"),
        ],
    )
    def test_a_difference_from_any_pin_installs_nothing(self, tmp_path, override, message):
        diamond = _install(tmp_path)
        with pytest.raises(fungi.FungiDatabaseError, match=message):
            _build(tmp_path, diamond, **override)
        assert not (tmp_path / fungi.DATABASE_FILE).exists()

    def test_a_database_diamond_reads_other_counts_in_installs_nothing(self, tmp_path, monkeypatch):
        diamond = _install(tmp_path)
        monkeypatch.setattr(fungi, "database_info", lambda _diamond, _db: {"sequences": 3, "letters": 1, "format_version": 3, "build": 178})
        with pytest.raises(fungi.FungiDatabaseError, match=r"with 3 sequences and 1 letters \(diamond dbinfo\), not the pinned \d+ bytes, 4 sequences"):
            _build(tmp_path, diamond)
        assert not (tmp_path / fungi.DATABASE_FILE).exists()

    def test_another_build_of_diamond_writing_other_bytes_installs_the_same_content_and_records_its_own_hash(self, tmp_path):
        # T664: the linux-64 DIAMOND 2.1.24 wrote other bytes than the macOS one for the same FASTA (same size): the content is
        # what is pinned, and the hash recorded is the file this host built, never the other host's.
        diamond = _install(tmp_path)
        block = _build(tmp_path, diamond, sha256="0" * 64)  # the pin of another host's bytes, as the package carried before T664
        database = tmp_path / fungi.DATABASE_FILE
        assert block["sha256"] == fungi.sha256_of(database) != "0" * 64
        assert block["sha256_basis"] == fungi.SHA256_BASIS and "this host's diamond makedb" in block["sha256_basis"]
        assert block["dbinfo"] == {"format_version": 3, "build": 178, "sequences": 4, "letters": _expected()["letters"]}
        assert "sha256" not in fungi.pins()  # no host's bytes are a pin

    def test_dbinfo_is_read_in_diamonds_own_layout(self, tmp_path):
        diamond = _install(tmp_path)
        _build(tmp_path, diamond)
        info = fungi.database_info(diamond, tmp_path / fungi.DATABASE_FILE)
        assert info == {"format_version": 3, "build": 178, "sequences": 4, "letters": _expected()["letters"]}
        assert sorted(path.name for path in tmp_path.iterdir() if path.name.startswith(".")) == []

    def test_a_missing_source_file_and_a_failing_diamond_are_named(self, tmp_path):
        diamond = _install(tmp_path)
        (tmp_path / "eggnog_proteins.dmnd").unlink()
        with pytest.raises(fungi.FungiDatabaseError, match="eggnog_proteins.dmnd is missing"):
            _build(tmp_path, diamond)
        (tmp_path / "eggnog_proteins.dmnd").write_bytes(b"x")
        diamond.write_text(f"#!{sys.executable}\nimport sys\nsys.stderr.write('no such database')\nsys.exit(3)\n", encoding="utf-8")
        with pytest.raises(fungi.FungiDatabaseError, match="'diamond getseq' of .* exited with 3: no such database"):
            _build(tmp_path, diamond)
        assert not (tmp_path / fungi.DATABASE_FILE).exists()

    def test_a_title_that_is_not_an_integer_id_is_refused(self, tmp_path):
        diamond = _install(tmp_path)
        text = diamond.read_text(encoding="utf-8").replace("b'>0\\n", "b'>0 extra\\n")
        diamond.write_text(text, encoding="utf-8")
        with pytest.raises(fungi.FungiDatabaseError, match="not an integer protein id"):
            _build(tmp_path, diamond)


class TestThePins:
    def test_the_derivation_is_pinned_and_says_what_it_is(self):
        assert (fungi.FUNGI_TAXID, fungi.SCOPE) == (4751, "fungi") == (TOOL_DEFAULTS["eggnog_mapper"]["database_taxid"], TOOL_DEFAULTS["eggnog_mapper"]["database_scope"])
        assert fungi.METHOD.startswith("funsuite-heuristic:")  # a FunSuite derivation, never an upstream result
        assert (fungi.FUNGI_TAXA, fungi.FUNGI_PROTEINS, fungi.FUNGI_LETTERS) == (1748, 7_004_677, 3_152_019_864)
        assert re.fullmatch(r"[0-9a-f]{64}", fungi.FUNGI_FASTA_SHA256) and re.fullmatch(r"[0-9a-f]{64}", fungi.DMND_SHA256)
        assert fungi.DMND_SIZE == 3_340_030_774 and round(fungi.DMND_SIZE / eg.DATA_FILES["eggnog_proteins.dmnd"][0], 2) == 0.14  # 3.3 GB of 23.2
        assert fungi.WHOLE_PROTEINS == 59_389_145 and round(fungi.FUNGI_PROTEINS / fungi.WHOLE_PROTEINS, 3) == 0.118
        assert fungi.DATABASE_FILE == eg.SEARCH_DB and fungi.DATABASE_FILE != eg.DIAMOND_DB  # the whole database is never the searched one
        assert set(fungi.SOURCE_FILES) <= set(eg.DATA_FILES)
        # the whole database is the one file only setup reads (to derive the subset): setup deletes it and no pre-flight asks for it
        assert eg.SETUP_ONLY_FILES == (eg.DIAMOND_DB,) and set(eg.SETUP_ONLY_FILES) <= set(fungi.SOURCE_FILES)
        assert sorted(eg.installed_files()) == sorted(set(eg.DATA_FILES) - {eg.DIAMOND_DB})
        assert round(sum(size for size, _ in eg.installed_files().values()) / 1e9, 1) == 23.3  # kept, of the 46.4 GB downloaded
        assert set(fungi.pins()) == {
            "scope", "taxid", "builder_version", "method", "file", "taxa", "proteins", "letters", "fasta_sha256", "size",
            "whole_database_proteins",
        }

    def test_the_note_states_the_cost_with_the_measurement(self):
        for words in (
            "Fungi-only DIAMOND database",
            "taxid 4751",
            "not the whole one",
            "function that eggNOG would transfer from a non-fungal ortholog is not found",
            "1 of 22 proteins of SSB000029.1",
            "9 KEGG orthologs and 24 GO terms",
            "the 1,065 BGC proteins of Af293 lost none",
            "E-value is that of the smaller database",
        ):
            assert words in fungi.SCOPE_NOTE, words

    def test_the_block_check_accepts_what_the_build_returns_and_names_what_is_not_the_pinned_database(self, tmp_path, monkeypatch):
        diamond = _install(tmp_path)
        expected = _expected()
        block = _build(tmp_path, diamond)
        source = dict(SOURCE)
        # the stand-in is not the real database: with its own counts as the pins, the block is the pinned one
        for key, constant in (("taxa", "FUNGI_TAXA"), ("proteins", "FUNGI_PROTEINS"), ("letters", "FUNGI_LETTERS"), ("fasta_sha256", "FUNGI_FASTA_SHA256"), ("size", "DMND_SIZE")):
            monkeypatch.setattr(fungi, constant, expected[key])
        assert fungi.block_problems(block, tmp_path, source) == []
        assert fungi.block_problems(None, tmp_path, source) == [f"the Fungi-only database {fungi.DATABASE_FILE} is not built"]
        # with the real pins it is another database: each pin is named
        monkeypatch.undo()
        problems = fungi.block_problems(block, tmp_path, source)
        for key in ("proteins", "letters", "fasta sha256", "size"):
            assert any(f"another {key} than this package pins" in problem for problem in problems), key
        # a file that is not the size recorded
        (tmp_path / fungi.DATABASE_FILE).write_bytes(b"x")
        assert any("has 1 bytes, not the" in problem for problem in fungi.block_problems(block, tmp_path, source))


@pytest.mark.integration
def test_the_pins_are_what_the_installed_eggnog_7_data_yield():
    """The installed data (a ``funsuite setup --tools eggnog`` made after T594) hold the pinned Fungi-only database: its manifest
    block is the pins, and the taxa and protein counts are those of the data's own tables. Skips naming what is missing."""
    root = eg.eggnog_root()
    if eg.asset_problems(root):
        pytest.skip(f"the eggNOG 7 data and the Fungi-only database are not installed ({root}): funsuite setup --tools eggnog")
    block = eg.fungi_database_record(root)
    assert {key: block[key] for key in fungi.pins()} == fungi.pins()
    taxids = fungi.fungal_taxids(root / eg.TAXA_DB)
    assert len(taxids) == fungi.FUNGI_TAXA
    _flags, count = fungi.fungal_protein_flags(root / eg.ANNOTATION_DB, taxids)
    assert count == fungi.FUNGI_PROTEINS
