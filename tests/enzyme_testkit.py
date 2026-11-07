"""A synthetic ENZYME release for the unit tests (T489): the same file formats as ExPASy's ``enzyme.dat`` and ``enzclass.txt``, small
enough to read, with one entry for each case the normaliser must tell apart. Nothing here is a copy of ENZYME data beyond the
names of a handful of entries (an EC number and its accepted name are facts, not the database)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

RELEASE = "2026-11-04"
RELEASE_LABEL = "04-Nov-2026"

HEADER = """CC   -----------------------------------------------------------------------
CC
CC   ENZYME nomenclature database
CC
CC   -----------------------------------------------------------------------
CC   Release of 04-Nov-2026
CC   -----------------------------------------------------------------------
CC
CC   Copyrighted by the SIB Swiss Institute of Bioinformatics and
CC   distributed under the Creative Commons Attribution (CC BY 4.0) License
CC   -----------------------------------------------------------------------
//
"""

#: (EC, DE lines). Every other line type is there too, as in the real file, to prove it is skipped.
ENTRIES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("1.1.1.1", ("alcohol dehydrogenase.",)),  # active
    ("1.1.1.5", ("Transferred entry: 1.1.1.303 and 1.1.1.304.",)),  # several targets
    ("1.1.1.32", ("Transferred entry: 1.1.1.1.",)),  # one target
    ("1.1.1.33", ("Transferred entry: 1.1.1.32.",)),  # a chain of single targets
    ("1.1.1.74", ("Deleted entry.",)),
    ("1.1.1.161", ("Transferred entry: 1.1.1.74.",)),  # to a deleted entry
    ("1.1.1.303", ("(R,R)-butanediol dehydrogenase.",)),
    ("1.1.1.304", ("diacetyl reductase [(S)-acetoin forming].",)),
    ("1.1.1.n1", ("preliminary example dehydrogenase.",)),  # preliminary
    ("1.1.1.n2", ("Transferred entry: 1.1.1.303.",)),  # a preliminary number that was made official
    ("1.1.2.7", ("Transferred entry: 1.1.2.99.",)),  # to an entry the release does not hold
    ("1.14.11.8", ("3,4-dihydroxy-9,10-secoandrosta-1,3,5(10)-triene-9,17-dione 4,5-", "dioxygenase.")),  # a wrapped hyphen
    ("1.14.99.1", ("[1-hydroxy-2-(trimethylamino)ethyl]phosphonate dioxygenase (glycine-", "betaine-forming).")),
    ("2.3.1.161", ("lovastatin nonaketide synthase.",)),
    ("2.7.1.37", ("Transferred entry: 2.7.11.1, 2.7.11.8", "and 2.7.12.1.")),  # three targets, the DE wrapped as the real file wraps it
    ("3.2.1.15", ("endo-polygalacturonase.",)),
    ("3.2.1.153", ("fructan beta-(2,1)-fructosidase.",)),
    ("3.5.1.n3", ("4-deoxy-4-formamido-L-arabinose-phosphoundecaprenol deformylase.",)),
    ("9.9.9.1", ("Transferred entry: 9.9.9.2.",)),  # a loop (never in the real file; the reader must not hang on one)
    ("9.9.9.2", ("Transferred entry: 9.9.9.1.",)),
)

CLASSES = """----------------------------------------------------------------------------
        ENZYME nomenclature database
----------------------------------------------------------------------------

Description: Definition of enzyme classes, subclasses and sub-subclasses
Name:        enzclass.txt
Release:     04-Nov-2026

----------------------------------------------------------------------------

1. -. -.-  Oxidoreductases.
1. 1. -.-   Acting on the CH-OH group of donors.
1. 1. 1.-    With NAD(+) or NADP(+) as acceptor.
1. 1. 2.-    With a cytochrome as acceptor.
1.14. -.-   Acting on paired donors, with incorporation or reduction of molecular oxygen.
1.14.11.-    With 2-oxoglutarate as one donor, and incorporation of one atom each of oxygen into both donors.
2. -. -.-  Transferases.
2. 3. -.-   Acyltransferases.
2. 3. 1.-    Transferring groups other than amino-acyl groups.
3. -. -.-  Hydrolases.
3. 2. -.-   Glycosylases.
3. 2. 1.-    Glycosidases, i.e. enzymes hydrolyzing O- and S-glycosyl compounds.
3. 5. -.-   Acting on carbon-nitrogen bonds, other than peptide bonds.
3. 5. 1.-    In linear amides.

----------------------------------------------------------------------------
Copyrighted by the SIB Swiss Institute of Bioinformatics and
distributed under the Creative Commons Attribution (CC BY 4.0) License
----------------------------------------------------------------------------
"""


def entries_text(entries: tuple[tuple[str, tuple[str, ...]], ...] = ENTRIES, header: str = HEADER) -> str:
    """An ``enzyme.dat`` of ``entries``, each with an ``AN``, ``CA``, ``CC`` and ``DR`` line beside its ``ID`` and ``DE``."""
    parts = [header]
    for ec, de in entries:
        lines = [f"ID   {ec}", *(f"DE   {line}" for line in de)]
        if not de[0].startswith(("Transferred", "Deleted")):
            lines += ["AN   an alternative name.", "CA   A + B = C + D.", "CC   -!- A comment line that is skipped.", "DR   P00330, ADH1_YEAST;  P00331, ADH2_YEAST;"]
        parts.append("\n".join(lines) + "\n//\n")
    return "".join(parts)


def write_release(root: Path) -> Path:
    """The two files in ``root`` (made if need be). Returns ``root``."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "enzyme.dat").write_text(entries_text(), encoding="utf-8")
    (root / "enzclass.txt").write_text(CLASSES, encoding="utf-8")
    return root


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_manifest_for(root: Path, enzyme_db) -> None:
    """A manifest that says what ``enzyme_db``'s pins (patched to this release by the caller) say, so ``check_enzyme_health`` is
    ready for the files of :func:`write_release`."""
    manifest = {
        "tool": "enzyme",
        "builder_version": enzyme_db.BUILDER_VERSION,
        "release": enzyme_db.RELEASE,
        "release_label": enzyme_db.RELEASE_LABEL,
        "files": [enzyme_db.source_record(pin) for pin in enzyme_db.FILES],
        "counts": {"entries": len(ENTRIES)},
    }
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def install_for_unit_tests(monkeypatch, root: Path) -> Path:
    """Point ``FUNSUITE_ENZYME_DIR`` at a synthetic release in ``root``, with the pins of ``funsuite_bgc_np.enzyme_db`` patched to it
    and the manifest written, so the pre-flight (:func:`funsuite_bgc_np.enzyme_db.check_enzyme_health`) is ready and a
    run reads the synthetic release. Returns ``root``."""
    import funsuite_bgc_np.enzyme_db as enzyme_db

    write_release(root)
    monkeypatch.setenv("FUNSUITE_ENZYME_DIR", str(root))
    monkeypatch.setattr(enzyme_db, "ENTRIES", enzyme_db.PinnedFile("enzyme.dat", enzyme_db.ENTRIES.url, (root / "enzyme.dat").stat().st_size, sha256_text((root / "enzyme.dat").read_text(encoding="utf-8"))))
    monkeypatch.setattr(enzyme_db, "CLASSES", enzyme_db.PinnedFile("enzclass.txt", enzyme_db.CLASSES.url, (root / "enzclass.txt").stat().st_size, sha256_text((root / "enzclass.txt").read_text(encoding="utf-8"))))
    monkeypatch.setattr(enzyme_db, "FILES", (enzyme_db.ENTRIES, enzyme_db.CLASSES))
    write_manifest_for(root, enzyme_db)
    return root
