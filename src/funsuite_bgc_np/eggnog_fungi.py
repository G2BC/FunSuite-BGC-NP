"""The Fungi-only DIAMOND database of eggNOG-mapper's search (T594, the user's decision of 2026-10-30).

eggNOG-mapper's search is DIAMOND of the query proteins against ``eggnog_proteins.dmnd``, the 59,389,145 proteins (21.6 G
letters, 23 GB) of eggNOG 7. T594 measured a search of the Fungi alone against it: the same 1,061 seeds for the 1,065 BGC
proteins of Af293, 5.8 to 6.3 times less CPU and 3.3 GB of database, and one protein of 22 of SSB000029.1 whose best seed in
the whole database is a bacterium losing 9 KEGG orthologs and 24 GO terms. The user decided that the Fungi-only database is
the only one eggNOG-mapper searches (``Fungi DB + default sens``; ``opt-in sensitive mode. DB must be only Fungi``).

Upstream has no tool for it on eggNOG 7: eggNOG-mapper 3.0.0-beta6's ``create_dbs.py`` is the v2 script (it downloads eggNOG
5's ``e5.proteomes.faa`` and ``e5.taxid_info.tsv``, whose protein ids are not the integer ids of eggNOG 7's database) and the
eggNOG 7 data release ships no proteome FASTA or taxid table. So FunSuite derives the subset itself, **at setup, from the
downloaded and pinned eggNOG 7 data** (``funsuite setup --tools eggnog``; nothing is downloaded and nothing is built at run
time), and says so (``method`` :data:`METHOD`, ``funsuite-heuristic:eggnog-fungi-subset``): it is not upstream's output.
Once the subset is installed and recorded, setup deletes the whole ``eggnog_proteins.dmnd`` (23 GB): nothing else reads it
(``funsuite_bgc_np.eggnog.SETUP_ONLY_FILES``), and the manifest keeps its size and sha256 as the record of the source.

* the Fungi are the proteins that ``eggnog.db``'s ``protein_names`` table gives a taxid whose lineage (``track`` of
  ``eggnog.taxa.db``'s ``species`` table, eggNOG's own copy of the NCBI taxonomy) holds :data:`FUNGI_TAXID` (4751, Fungi);
* ``diamond getseq`` of ``eggnog_proteins.dmnd`` prints every protein with its integer id as the title; the proteins of the
  Fungi are kept in the order DIAMOND prints them, and their titles stay eggNOG 7's integer ids, so ``emapper.py --dmnd_db``
  reads and annotates them as before (the annotation phase reads ``eggnog.db``, which is unchanged);
* the kept FASTA is hashed as it is written (:data:`FUNGI_FASTA_SHA256`, pinned: the same installed data and the same DIAMOND
  give the same bytes), counted (:data:`FUNGI_PROTEINS`, :data:`FUNGI_LETTERS`) and given to ``diamond makedb`` of the
  helper env (the DIAMOND eggNOG-mapper searches with), then deleted; the database is :data:`DATABASE_FILE`, 3.3 GB, in the
  eggNOG data directory (about 3 minutes). ``makedb`` writes the same bytes with 3 or 10 threads on one machine (measured, T594), but
  not with every build of DIAMOND 2.1.24: the linux-64 build wrote another file of the same size from the same FASTA (the EBC
  workstation, 2026-11-02; T664). So the database is checked by what ``diamond dbinfo`` reads in it (its sequences and letters, the
  pinned counts) and by its size (:data:`DMND_SIZE`, the same on macOS and Linux); its sha256 is the host's, recorded in the manifest
  (:data:`DMND_SHA256` is macOS arm64's, a record, not a pin). A difference from any pin deletes the file and fails the setup.

Nothing here imports :mod:`funsuite_bgc_np.eggnog`: that module calls this one with the installed files' pins.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
import subprocess
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from .defaults import TOOL_DEFAULTS
from .reporting import TimeLimit, guard_process, run_process

#: The provenance label of the subset: it is a FunSuite derivation of eggNOG's data, never an upstream result.
METHOD = "funsuite-heuristic:eggnog-fungi-subset"
#: The scope the search records (``TOOL_DEFAULTS["eggnog_mapper"]["database_scope"]``) and the taxid it keeps (Fungi).
SCOPE = str(TOOL_DEFAULTS["eggnog_mapper"]["database_scope"])
FUNGI_TAXID = int(TOOL_DEFAULTS["eggnog_mapper"]["database_taxid"])
#: The derived database, beside the files it is derived from, and the key of the installation manifest that records it.
DATABASE_FILE = "eggnog_proteins.fungi.dmnd"
MANIFEST_KEY = "fungi_database"
#: Version of the derivation (what is kept and how): a change makes setup build the database again.
BUILDER_VERSION = "1"
#: The files of the eggNOG 7 data the subset is derived from, by name (``funsuite_bgc_np.eggnog.DATA_FILES`` pins them).
SOURCE_FILES: tuple[str, ...] = ("eggnog_proteins.dmnd", "eggnog.db", "eggnog.taxa.db")

# What the derivation yields from the pinned eggNOG 7 data (measured 2026-10-30 with DIAMOND 2.1.24: eggnog.taxa.db has 1,748
# taxa under 4751, eggnog.db's protein_names gives 7,004,677 proteins to them, 11.8 % of the database's 59,389,145; 3.15 G
# letters, 14.6 %, of the FASTA with the sha256 below, as T594's scratch build and the setup tool's own build both made it). Pinned like the data: a change in any of them means the installed data are not the pinned ones.
FUNGI_TAXA = 1748
FUNGI_PROTEINS = 7_004_677
FUNGI_LETTERS = 3_152_019_864
FUNGI_FASTA_SHA256 = "393b974f160dda6d749f5917e0dccfbfe51ec8973add6a1c809c49e682373bc6"
#: The size of the database ``diamond makedb`` (2.1.24) makes of that FASTA: the same on macOS arm64 (2026-10-30) and linux-64 (2026-11-02).
DMND_SIZE = 3_340_030_774
#: Its sha256 on macOS arm64 (2026-10-30; the same with 3 and with 10 threads). A record, not a pin: the linux-64 build of the same DIAMOND wrote
#: other bytes of the same size (5c703c64987d6ae8..., the EBC workstation, 2026-11-02), so each host records its own (T664).
DMND_SHA256 = "d0626d322761f217b58bfe7ec758ca0f736f5a03715be21dece83c6d0d0626a9"
#: What the manifest's ``sha256`` of the database is.
SHA256_BASIS = (
    "the database this host's diamond makedb wrote: DIAMOND does not write the same bytes with every build, so the content is pinned "
    "by fasta_sha256, proteins, letters and size (diamond dbinfo) and this hash identifies the file built here"
)
#: Proteins in the whole database (``eggnog.db`` ``protein_names``, ids 0 to 59,389,144).
WHOLE_PROTEINS = 59_389_145

#: Words that say what the database is and what it costs: quoted by the command help, the run log, the annotator summary and the
#: documentation. The measurement is T594's (docs/remediation/tasks/T594-eggnog-mapper-sensitivity-and-fungi-database-decision-card.md).
SCOPE_NOTE = (
    "eggNOG-mapper searches the Fungi-only DIAMOND database (the proteins eggNOG 7 places under Fungi, NCBI taxid 4751, derived "
    "from the installed eggNOG 7 database at setup), not the whole one: function that eggNOG would transfer from a non-fungal "
    "ortholog is not found (measured: 1 of 22 proteins of SSB000029.1, whose best seed in the whole database is a "
    "bacterium, lost 9 KEGG orthologs and 24 GO terms; the 1,065 BGC proteins of Af293 lost none), and an E-value is that of the "
    "smaller database, so it is lower"
)


class FungiDatabaseError(RuntimeError):
    """The Fungi-only database could not be derived from the installed eggNOG 7 data, or is not the pinned one."""


def pins() -> dict[str, Any]:
    """What the manifest's :data:`MANIFEST_KEY` block holds of the derivation itself (not of the installed files)."""
    return {
        "scope": SCOPE,
        "taxid": FUNGI_TAXID,
        "builder_version": BUILDER_VERSION,
        "method": METHOD,
        "file": DATABASE_FILE,
        "taxa": FUNGI_TAXA,
        "proteins": FUNGI_PROTEINS,
        "letters": FUNGI_LETTERS,
        "fasta_sha256": FUNGI_FASTA_SHA256,
        "size": DMND_SIZE,
        "whole_database_proteins": WHOLE_PROTEINS,
    }


def fungal_taxids(taxa_db: Path, taxid: int = FUNGI_TAXID) -> list[int]:
    """The taxids of ``eggnog.taxa.db`` whose lineage (``species.track``, comma separated) holds ``taxid`` (``taxid`` itself
    included), read without writing anything."""
    uri = f"{taxa_db.resolve().as_uri()}?mode=ro&immutable=1"
    try:
        connection = sqlite3.connect(uri, uri=True)
        try:
            rows = connection.execute("SELECT taxid, track FROM species").fetchall()
        finally:
            connection.close()
    except sqlite3.Error as exc:
        raise FungiDatabaseError(f"{taxa_db}: eggNOG's taxonomy cannot be read ({exc})") from exc
    wanted = str(taxid)
    return sorted(int(found) for found, track in rows if wanted in str(track).split(","))


def fungal_protein_flags(annotation_db: Path, taxids: list[int]) -> tuple[bytearray, int]:
    """``(flags, count)``: ``flags[i]`` is 1 for each protein id ``i`` that ``eggnog.db``'s ``protein_names`` gives a taxid of
    ``taxids`` (one byte an id: about 60 MB for eggNOG 7), and ``count`` is how many. Read without writing anything."""
    uri = f"{annotation_db.resolve().as_uri()}?mode=ro&immutable=1"
    try:
        connection = sqlite3.connect(uri, uri=True)
        try:
            (highest,) = connection.execute("SELECT MAX(id) FROM protein_names").fetchone()
            flags = bytearray(int(highest) + 1)
            count = 0
            marks = ",".join("?" * len(taxids))
            for (protein,) in connection.execute(f"SELECT id FROM protein_names WHERE taxid IN ({marks})", taxids):
                flags[protein] = 1
                count += 1
        finally:
            connection.close()
    except (sqlite3.Error, TypeError) as exc:
        raise FungiDatabaseError(f"{annotation_db}: its protein table cannot be read ({exc})") from exc
    return flags, count


def _stderr_tail(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()[-400:]
    except OSError:
        return ""


def extract_fasta(
    diamond: Path,
    source_dmnd: Path,
    flags: bytearray,
    destination: Path,
    limit: TimeLimit,
    scratch: Path,
) -> tuple[int, int, str]:
    """Write to ``destination`` the proteins of ``source_dmnd`` that ``flags`` marks, in the order ``diamond getseq`` prints
    them, and return ``(proteins, letters, sha256 of the written bytes)``. The titles are the integer protein ids; one that is
    not an integer is an error (the subset is selected by id)."""
    command = [str(diamond), "getseq", "-d", str(source_dmnd), "--quiet"]
    stderr_file = scratch / "getseq.stderr"
    digest = hashlib.sha256()
    proteins = letters = 0
    keep = False
    size = len(flags)
    with stderr_file.open("wb") as errors, destination.open("wb") as out:
        proc = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=errors,
            start_new_session=True,
        )
        with proc:
            assert proc.stdout is not None
            with guard_process(proc, limit, command):
                for line in proc.stdout:
                    if line[:1] == b">":
                        title = line[1:].strip()
                        if not title.isdigit():
                            raise FungiDatabaseError(f"diamond getseq printed the title {title[:40]!r}, not an integer protein id")
                        number = int(title)
                        keep = number < size and flags[number] == 1
                        proteins += keep
                    elif keep:
                        letters += len(line.rstrip(b"\r\n"))
                    if keep:
                        out.write(line)
                        digest.update(line)
                returncode = proc.wait()
    if returncode != 0:
        raise FungiDatabaseError(f"'diamond getseq' of {source_dmnd} exited with {returncode}: {_stderr_tail(stderr_file)}")
    return proteins, letters, digest.hexdigest()


def sha256_of(path: Path, chunk_size: int = 16 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(chunk_size), b""):
            digest.update(block)
    return digest.hexdigest()


def database_info(diamond: Path, database: Path) -> dict[str, int]:
    """What ``diamond dbinfo`` reads in ``database``: ``sequences``, ``letters``, ``format_version`` and ``build`` (a field it does not
    print is left out). Raises :class:`FungiDatabaseError` when DIAMOND cannot read it."""
    result = run_process(
        [str(diamond), "dbinfo", "--db", str(database)],
        limit=TimeLimit.fixed("diamond dbinfo", 600, "fixed (funsuite setup --tools eggnog)"),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise FungiDatabaseError(f"diamond dbinfo cannot read {database} (exit {result.returncode}): {(result.stderr or '').strip()[-400:]}")
    labels = {"Sequences": "sequences", "Letters": "letters", "Database format version": "format_version", "Diamond build": "build"}
    info: dict[str, int] = {}
    for line in f"{result.stdout}\n{result.stderr}".splitlines():
        label, _, value = line.strip().rpartition("  ")
        if label.strip() in labels and value.strip().isdigit():
            info[labels[label.strip()]] = int(value.strip())
    return info


def build_database(
    root: Path,
    diamond: Path,
    diamond_version: str,
    source: Mapping[str, Mapping[str, Any]],
    *,
    threads: int,
    say: Callable[[str], None],
    expected: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Derive :data:`DATABASE_FILE` in ``root`` from the installed eggNOG 7 data and return the manifest block
    (:data:`MANIFEST_KEY`). ``source`` names the files it is derived from with their pinned size and sha256 (the installation's own
    pins: :data:`SOURCE_FILES`) and ``expected`` the derivation's pins (:func:`pins`; a test passes its own). The database is built
    beside its final name and put in place only when every count and the sha256 of the kept FASTA are the pinned ones; on any
    difference nothing is left behind and :class:`FungiDatabaseError` says which."""
    expected = dict(pins() if expected is None else expected)
    for name in SOURCE_FILES:
        if not (root / name).is_file():
            raise FungiDatabaseError(f"{root / name} is missing: the Fungi-only database is derived from it")
    say(f"eggnog: reading the taxa of Fungi (taxid {FUNGI_TAXID}) in eggnog.taxa.db and their proteins in eggnog.db")
    taxids = fungal_taxids(root / "eggnog.taxa.db")
    if expected.get("taxa") is not None and len(taxids) != expected["taxa"]:
        raise FungiDatabaseError(f"eggnog.taxa.db places {len(taxids)} taxa under {FUNGI_TAXID}, not the pinned {expected['taxa']}")
    flags, selected = fungal_protein_flags(root / "eggnog.db", taxids)
    if selected != expected.get("proteins"):
        raise FungiDatabaseError(f"eggnog.db gives {selected} proteins to those taxa, not the pinned {expected.get('proteins')}")
    destination = root / DATABASE_FILE
    with tempfile.TemporaryDirectory(dir=root, prefix=".fungi-build-") as tmp:
        scratch = Path(tmp)
        fasta = scratch / "eggnog_proteins.fungi.faa"
        say(
            f"eggnog: extracting the {selected:,} proteins of Fungi from eggnog_proteins.dmnd with diamond getseq "
            "(one pass over the 23 GB database, about 2 minutes)"
        )
        proteins, letters, fasta_sha = extract_fasta(
            diamond,
            root / "eggnog_proteins.dmnd",
            flags,
            fasta,
            TimeLimit.fixed("diamond getseq", 3600, "fixed (funsuite setup --tools eggnog)"),
            scratch,
        )
        found = {"proteins": proteins, "letters": letters, "fasta_sha256": fasta_sha}
        wrong = [f"{key} {value}, not the pinned {expected.get(key)}" for key, value in found.items() if value != expected.get(key)]
        if wrong:
            raise FungiDatabaseError(
                "the proteins of Fungi that diamond getseq yields are not the pinned ones (" + "; ".join(wrong) + "): the installed eggNOG 7 "
                "data or DIAMOND is not the one pinned (src/funsuite_bgc_np/eggnog_fungi.py); nothing was installed"
            )
        say(f"eggnog: {proteins:,} proteins, {letters / 1e9:.2f} G letters, FASTA sha256 {fasta_sha[:12]}... as pinned; diamond makedb")
        prefix = scratch / "eggnog_proteins.fungi"
        result = run_process(
            [str(diamond), "makedb", "--in", str(fasta), "--db", str(prefix), "--threads", str(max(1, int(threads))), "--quiet"],
            limit=TimeLimit.fixed("diamond makedb", 3600, "fixed (funsuite setup --tools eggnog)"),
            capture_output=True,
            text=True,
            check=False,
        )
        built = Path(f"{prefix}.dmnd")  # diamond appends .dmnd to the name it is given (a suffix of the name would be replaced)
        if result.returncode != 0 or not built.is_file():
            raise FungiDatabaseError(f"diamond makedb failed (exit {result.returncode}): {(result.stderr or '').strip()[-400:]}")
        fasta.unlink()
        size = built.stat().st_size
        info = database_info(diamond, built)
        if (size, info.get("sequences"), info.get("letters")) != (expected.get("size"), expected.get("proteins"), expected.get("letters")):
            raise FungiDatabaseError(
                f"diamond makedb made a database of {size} bytes with {info.get('sequences')} sequences and {info.get('letters')} letters "
                f"(diamond dbinfo), not the pinned {expected.get('size')} bytes, {expected.get('proteins')} sequences and "
                f"{expected.get('letters')} letters: the DIAMOND of the helper env is not the one pinned; nothing was installed"
            )
        digest = sha256_of(built)  # this host's bytes (SHA256_BASIS): another build of DIAMOND writes others for the same content
        os.replace(built, destination)
    return {
        **expected,
        "sha256": digest,
        "sha256_basis": SHA256_BASIS,
        "dbinfo": info,
        "file": DATABASE_FILE,
        "diamond_version": diamond_version,
        "source": {name: dict(source[name]) for name in SOURCE_FILES},
    }


def block_problems(block: object, root: Path, source: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """Why the manifest's :data:`MANIFEST_KEY` block (``None``: it has none) is not an installation of the pinned Fungi-only
    database in ``root`` (empty: it is): the pins of the derivation, the pinned files it was derived from, and the database file at
    the size recorded. The sha256 of the database is checked by setup only (3.3 GB)."""
    if not isinstance(block, Mapping):
        return [f"the Fungi-only database {DATABASE_FILE} is not built"]
    errors: list[str] = []
    for key, value in pins().items():
        if block.get(key) != value:
            errors.append(f"the Fungi-only database was built for another {key.replace('_', ' ')} than this package pins ({value!r})")
    recorded = block.get("source")
    if not isinstance(recorded, Mapping) or {name: dict(recorded.get(name) or {}) for name in SOURCE_FILES} != {
        name: dict(source[name]) for name in SOURCE_FILES
    }:
        errors.append("the Fungi-only database was derived from other eggNOG 7 files than the ones pinned")
    path = root / DATABASE_FILE
    if not path.is_file():
        errors.append(f"{path} is missing")
    elif path.stat().st_size != block.get("size"):
        errors.append(f"{path} has {path.stat().st_size} bytes, not the {block.get('size')} recorded at setup")
    return errors
