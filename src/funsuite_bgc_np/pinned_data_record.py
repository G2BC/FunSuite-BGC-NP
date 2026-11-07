"""The Zenodo record of the pinned third-party data that ``funsuite setup`` falls back to (card T673, board decision 78; T751).

TCDB and ExPASy ENZYME serve only their current state, so a pin by size and sha256 (``tcdb_db.TcdbPin``, ``enzyme_db``) stops matching
whenever the owner changes a file, and a new installation then fails. The maintainers keep the bytes of those pins, unmodified, in one
Zenodo record: setup reads a file from it only when the owner's server fails or serves other bytes, and checks it against the same pin
(:func:`fetch_with_fallback`). Nothing reads it at run time.

**One record, one version for each database** (T751, board decision 84). The record is "FunSuite-BGC-NP: pinned snapshots of third-party
databases" (concept DOI ``10.5281/zenodo.23954802``, licence field CC BY 4.0; each file keeps the licence its owner states: TCDB's text CC
BY-SA 3.0 Unported and the GNU FDL, ENZYME CC BY 4.0, as the record's README and ``docs/third_party_licenses.md`` say). Zenodo stores the
files flat, by name. A version DOI is pinned, never the concept's latest version: a new pin is a new version of the record, and an old
version keeps the bytes of the old pin. Each database reads the version that holds *its* pin:

* :data:`TCDB`: version 1, ``10.5281/zenodo.23954803`` (published 2026-11-04): the four TCDB files as pinned on 2026-11-04 (``tcdb.fasta``,
  ``families.tsv``, ``substrates.tsv``, ``browse.html``). Version 2 carries a ``families.tsv`` with one family more (``1.D.423``), which is
  not TCDB's pin, so TCDB stays on version 1 until TCDB's own re-pin.
* :data:`ENZYME`: version 2, ``10.5281/zenodo.24010963`` (published 2026-11-06): ENZYME's release of 04-Nov-2026 (``enzyme.dat``,
  ``enzclass.txt``), byte for byte what ``ftp.expasy.org`` serves (checked 2026-11-07). Version 1 holds the release of 02-Sep-2026, which no
  pin reads any more.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

CONCEPT_DOI = "10.5281/zenodo.23954802"


@dataclass(frozen=True)
class Record:
    """One version of the Zenodo record and the data files of it that one database's pins read (name, sha256 of the bytes: the record's ``SHA256SUMS``)."""

    database: str
    record_id: str
    published: str
    files: Mapping[str, str]

    @property
    def doi(self) -> str:
        return f"10.5281/zenodo.{self.record_id}"

    @property
    def source(self) -> str:
        """What a manifest records as the source of a file this record served."""
        return f"zenodo:{self.doi}"

    def file_url(self, name: str) -> str:
        """The download URL of one data file of the record version."""
        if name not in self.files:
            raise KeyError(f"the Zenodo record {self.doi} holds no {self.database} file {name!r}")
        return f"https://zenodo.org/records/{self.record_id}/files/{name}?download=1"

    def url_for_sha256(self, sha256: str) -> str | None:
        """The record's URL of the file whose bytes have this sha256, or ``None`` when the record holds no such file."""
        name = next((name for name, digest in self.files.items() if digest == sha256), None)
        return None if name is None else self.file_url(name)


#: TCDB as pinned on 2026-11-04 (T665): version 1 of the record, checked against the downloads on 2026-11-06.
TCDB = Record(
    "tcdb",
    "23954803",
    "2026-11-04",
    {
        "tcdb.fasta": "b0c74f910da3ab4b80180561ef6878ea471dbd4afcb497c1d6fe24dd0b30b360",
        "families.tsv": "8fa8d4c66615dde4264f4efc8f3936cbf6b24a68e0628018721ab4b571cea74b",
        "substrates.tsv": "05bd3d0a4280eff7d7187b80c5b839319485f720bcc5cd49d8740dcf76e6e569",
        "browse.html": "3d39a6a23458e44eaef92b4db8682595ee90dc2fbd37ba6ce074d095a5838520",
    },
)
#: ENZYME's release of 04-Nov-2026 (T751): version 2 of the record, checked against its ``SHA256SUMS`` and ftp.expasy.org on 2026-11-07.
ENZYME = Record(
    "enzyme",
    "24010963",
    "2026-11-06",
    {
        "enzyme.dat": "8864b3b5312248ffbc30dbc8443f925d71a031eec62886648f2415f38ed06942",
        "enzclass.txt": "aab30cca937cb1cd4f546eaf4694580bb457f1558d5ed9c9967e6aaae553ac9c",
    },
)
#: The record version each database's pins read.
RECORDS: Mapping[str, Record] = {record.database: record for record in (TCDB, ENZYME)}


def fetch_with_fallback(
    record: Record,
    name: str,
    primary_url: str,
    primary_source: str,
    fallback_url: str | None,
    attempt: Callable[[str], tuple[int, str]],
    say: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """``attempt(primary_url)``, else, when it raises (a failed download or a :class:`~funsuite_bgc_np.refhits_db.PinMismatch`, both
    ``RuntimeError``) and the file has a fallback, ``attempt(fallback_url)`` (a file of ``record``). ``attempt`` downloads and checks the file
    against its pin. Returns what the manifest records of the download (its own size and sha256, the source and the URL that served it); a
    double failure raises the fallback's error class with both reasons and both URLs."""
    try:
        size, digest = attempt(primary_url)
        source, url = primary_source, primary_url
    except RuntimeError as primary:
        if fallback_url is None:
            raise
        if say is not None:
            say(f"{name}: {primary_source} did not serve the pinned file ({primary}); reading it from the Zenodo record {record.doi}")
        try:
            size, digest = attempt(fallback_url)
        except RuntimeError as fallback:
            raise type(fallback)(
                f"neither {primary_url} nor the Zenodo record {record.doi} ({fallback_url}) serves the pinned {name}. {primary_source}: {primary} | Zenodo: {fallback}"
            ) from fallback
        source, url = record.source, fallback_url
    return {"name": name, "downloaded_size": size, "downloaded_sha256": digest, "source": source, "url": url}


__all__ = ["CONCEPT_DOI", "ENZYME", "RECORDS", "Record", "TCDB", "fetch_with_fallback"]
