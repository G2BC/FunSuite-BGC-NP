"""A small SYNTHETIC NCBI taxonomy for the unit tier (T437): invented taxa (``Fict...``, ``Other...``) in NCBI's own line format, built with
``taxonomy.build_index``, and an installer that points ``FUNSUITE_TAXDUMP_DIR`` at it (as ``enzyme_testkit`` does for ENZYME).

The tree (taxid in brackets)::

    root (1) > Imaginaria (10) > Fictifungi (12) > Fictomycetes (14)
        > Fictomycetales (15, order)
            > Fictomycetaceae (16, family) > Fictomyces (17, genus)
                > Fictomyces alpha (19, species) > Fictomyces alpha X1 (20, strain), Fictomyces alpha X2 (26, strain)
                > Fictomyces beta (21, species)
              > Tertius (53, genus, same family) > Tertius epsilon (54, species)
            > Secundaceae (50, family) > Secundus (51, genus) > Secundus delta (52, species)
        > Otherales (40, order) > Otheraceae (41) > Otherus (42) > Otherus gamma (43, species)
    Fictomyces alpha has the synonym "Teleofictum alpha"; Penicillium-like pair: Fictomyces rubens (60) and Fictomyces chryso (61), two species taxa
    that a reviewed synonym row calls one species.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from funsuite_bgc_np import taxonomy as tx

NODES = [
    (1, 1, "no rank"),
    (10, 1, "domain"),
    (12, 10, "kingdom"),
    (14, 12, "class"),
    (15, 14, "order"),
    (16, 15, "family"),
    (17, 16, "genus"),
    (19, 17, "species"),
    (20, 19, "strain"),
    (26, 19, "strain"),
    (21, 17, "species"),
    (50, 15, "family"),
    (51, 50, "genus"),
    (52, 51, "species"),
    (40, 14, "order"),
    (41, 40, "family"),
    (42, 41, "genus"),
    (43, 42, "species"),
    (60, 17, "species"),
    (61, 17, "species"),
    (53, 16, "genus"),
    (54, 53, "species"),
]
SCIENTIFIC = {
    1: "root",
    10: "Imaginaria",
    12: "Fictifungi",
    14: "Fictomycetes",
    15: "Fictomycetales",
    16: "Fictomycetaceae",
    17: "Fictomyces",
    19: "Fictomyces alpha",
    20: "Fictomyces alpha X1",
    26: "Fictomyces alpha X2",
    21: "Fictomyces beta",
    50: "Secundaceae",
    51: "Secundus",
    52: "Secundus delta",
    40: "Otherales",
    41: "Otheraceae",
    42: "Otherus",
    43: "Otherus gamma",
    60: "Fictomyces rubens",
    61: "Fictomyces chryso",
    53: "Tertius",
    54: "Tertius epsilon",
}
OTHER_NAMES = [(19, "Teleofictum alpha", "synonym")]
#: Taxids of the synthetic taxonomy by what the tests call them.
STRAIN_X1, STRAIN_X2, SPECIES_ALPHA, SPECIES_BETA, SPECIES_DELTA, SPECIES_GAMMA = 20, 26, 19, 21, 52, 43
SPECIES_RUBENS, SPECIES_CHRYSO, SPECIES_EPSILON = 60, 61, 54


def _node(taxid: int, parent: int, rank: str) -> str:
    return f"{taxid}\t|\t{parent}\t|\t{rank}\t|\t\t|\t4\t|\t1\t|\t1\t|\t1\t|\t0\t|\t1\t|\t1\t|\t0\t|\t\t|\n"


def _name(taxid: int, text: str, name_class: str) -> str:
    return f"{taxid}\t|\t{text}\t|\t\t|\t{name_class}\t|\n"


def dump_files(extra: tuple[tuple[int, int, str, str], ...] = ()) -> dict[str, str]:
    """The four files; ``extra`` adds taxa as ``(taxid, parent, rank, scientific name)`` (a test's own organisms, under any parent above)."""
    names = "".join(_name(taxid, text, "scientific name") for taxid, text in SCIENTIFIC.items())
    names += "".join(_name(taxid, text, "scientific name") for taxid, _parent, _rank, text in extra)
    names += "".join(_name(taxid, text, name_class) for taxid, text, name_class in OTHER_NAMES)
    return {
        tx.NODES_FILE: "".join(_node(*row) for row in (*NODES, *((t, p, r) for t, p, r, _ in extra))),
        tx.NAMES_FILE: names,
        tx.MERGED_FILE: "100\t|\t19\t|\n",
        tx.DELNODES_FILE: "200\t|\n",
    }


def write_taxonomy(directory: Path, extra: tuple[tuple[int, int, str, str], ...] = ()) -> Path:
    """Build the synthetic index in ``directory`` (``taxonomy.sqlite``) and return the directory (what ``FUNSUITE_TAXDUMP_DIR`` names)."""
    directory.mkdir(parents=True, exist_ok=True)
    source = directory / "dump"
    source.mkdir()
    for file_name, text in dump_files(extra).items():
        (source / file_name).write_bytes(text.encode("utf-8"))
    work = directory / "work"
    work.mkdir()
    tx.build_index(
        lambda name: (source / name).open("rb"),
        directory / tx.INDEX_FILE,
        meta={"source_sha256": "f" * 64, "snapshot_date": "2000-01-01", "source_name": "synthetic", "database": "NCBI Taxonomy (synthetic)"},
        work_dir=work,
    )
    return directory


def install_for_unit_tests(monkeypatch: pytest.MonkeyPatch, directory: Path, extra: tuple[tuple[int, int, str, str], ...] = ()) -> Path:
    """Point ``FUNSUITE_TAXDUMP_DIR`` at a synthetic index built in ``directory`` (with the ``extra`` taxa)."""
    root = write_taxonomy(directory, extra)
    monkeypatch.setenv("FUNSUITE_TAXDUMP_DIR", str(root))
    return root
