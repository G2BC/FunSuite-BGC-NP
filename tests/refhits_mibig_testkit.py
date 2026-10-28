"""What the tests of the fungal MIBiG 5.0rc1 reference set share (T491): the fixture's paths, a small NCBI Taxonomy index in NCBI's
dump format, and the E-utilities' stand-in that serves the NCBI records of ``tests/fixtures/refhits/``.

Nothing here runs a tool, opens the network or needs ``funsuite setup``; README.md of the fixture says where the data come from.
"""

from __future__ import annotations

from pathlib import Path

from funsuite_bgc_np import taxonomy as tx

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "refhits"
OLD_SOURCES = REPO_ROOT / "tests" / "fixtures" / "annotation" / "reference_homology" / "sources"
JSON5 = FIXTURE / "mibig_json_5.0rc1.tar.bz2"
JSON4 = OLD_SOURCES / "mibig_json_4.0.tar.gz"
FASTA4 = OLD_SOURCES / "mibig_prot_seqs_4.0.fasta"
CONTENT = FIXTURE / "mibig_5.0rc1_fungi.tsv"
ARCHIVE_SHA = "f" * 64

#: (taxid, parent, rank, name): the real taxids and names of the six fixture entries, lineages shortened below the phylum.
TAXA = [
    (1, 1, "no rank", "root"),
    (131567, 1, "cellular root", "cellular organisms"),
    (2759, 131567, "domain", "Eukaryota"),
    (33154, 2759, "clade", "Opisthokonta"),
    (4751, 33154, "kingdom", "Fungi"),
    (451864, 4751, "subkingdom", "Dikarya"),
    (4890, 451864, "phylum", "Ascomycota"),
    (746128, 4890, "species", "Aspergillus fumigatus"),
    (330879, 746128, "strain", "Aspergillus fumigatus Af293"),
    (1888172, 4890, "species", "Trichoderma hypoxylon"),
    (5204, 451864, "phylum", "Basidiomycota"),
    (72120, 5204, "species", "Omphalotus olearius"),
    (2, 131567, "domain", "Bacteria"),
    (1883, 2, "genus", "Streptomyces"),
    (40318, 1883, "species", "Streptomyces nodosus"),
]


def build_taxonomy_index(directory: Path) -> Path:
    """The index of :data:`TAXA` in ``directory`` (one merged taxid, 100 -> 330879, and one deleted, 200), recorded as built from an
    archive with sha256 :data:`ARCHIVE_SHA`."""
    dump = directory / "dump"
    dump.mkdir(parents=True, exist_ok=True)
    nodes = "".join(f"{t}\t|\t{p}\t|\t{r}\t|\t\t|\t4\t|\t1\t|\t1\t|\t1\t|\t0\t|\t1\t|\t1\t|\t0\t|\t\t|\n" for t, p, r, _n in TAXA)
    names = "".join(f"{t}\t|\t{n}\t|\t\t|\tscientific name\t|\n" for t, _p, _r, n in TAXA)
    (dump / tx.NODES_FILE).write_text(nodes, encoding="utf-8")
    (dump / tx.NAMES_FILE).write_text(names, encoding="utf-8")
    (dump / tx.MERGED_FILE).write_text("100\t|\t330879\t|\n", encoding="utf-8")
    (dump / tx.DELNODES_FILE).write_text("200\t|\n", encoding="utf-8")
    work = directory / "work"
    work.mkdir()
    target = directory / "taxonomy.sqlite"
    tx.build_index(lambda name: (dump / name).open("rb"), target, meta={"source_sha256": ARCHIVE_SHA, "snapshot_date": "2000-01-01"}, work_dir=work)
    return target


class Ncbi:
    """The E-utilities' stand-in: it serves the recorded answers by ``(accession, start, stop)`` and remembers what was asked."""

    def __init__(self, extra: dict[tuple[str, int | None, int | None], Path] | None = None) -> None:
        self.records = {
            ("AY838877.1", 1, 27768): FIXTURE / "AY838877.1_1_27768.gb",
            ("PV026309", None, None): FIXTURE / "PV026309_0_0.gb",
            ("PV026309.1", None, None): FIXTURE / "PV026309_0_0.gb",
            **(extra or {}),
        }
        self.asked: list[tuple[str, int | None, int | None]] = []

    def __call__(self, accession: str, start: int | None, stop: int | None) -> str:
        self.asked.append((accession, start, stop))
        return self.records[(accession, start, stop)].read_text(encoding="utf-8")
