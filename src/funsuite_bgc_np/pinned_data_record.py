"""The Zenodo record of the pinned third-party data that ``funsuite setup`` falls back to (card T673, board decision 78).

TCDB and ExPASy ENZYME serve only their current state, so a pin by size and sha256 (``tcdb_db.TcdbPin``, ``enzyme_db``) stops matching
whenever the owner changes a file, and a new installation then fails. The maintainers keep the bytes of those pins, unmodified, in one
Zenodo record: setup reads a file from it only when the owner's server fails or serves other bytes, and checks it against the same pin
(:func:`fetch_with_fallback`). Nothing reads it at run time.

**The record:** version DOI ``10.5281/zenodo.23954803`` of the concept ``10.5281/zenodo.23954802`` ("FunSuite-BGC-NP: pinned snapshots of
third-party databases", published 2026-11-04): TCDB as pinned on 2026-11-04 (``tcdb.fasta``, ``families.tsv``, ``substrates.tsv``,
``browse.html``, the raw downloads) and ENZYME's release of 02-Sep-2026 (``enzyme.dat``, ``enzclass.txt``), with its ``README.md`` and
``SHA256SUMS``. Zenodo stores the files flat, by name. The version DOI is pinned, never the concept's latest version: a new pin is a new
version of the record, and the old version keeps the bytes of the old pin. The record's licence field is CC BY 4.0; each file keeps the
licence its owner states (TCDB's text: CC BY-SA 3.0 Unported and the GNU FDL; ENZYME: CC BY 4.0), as the record's README and
``docs/third_party_licenses.md`` say.

**Version 2** (``10.5281/zenodo.24010963``, published 2026-11-06) archives the state both owners served on 2026-11-06: TCDB with one family
added to ``families.tsv`` (``1.D.423``; the other three files give the pinned forms of version 1) and ENZYME release 04-Nov-2026. Setup does
not read it: :data:`DOI` stays version 1's until a re-pin moves the pins (TCDB's ``SNAPSHOT_DATE``, ENZYME's ``RELEASE``) and this module together.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

RECORD_ID = "23954803"
DOI = "10.5281/zenodo.23954803"
CONCEPT_DOI = "10.5281/zenodo.23954802"
#: What a manifest records as the source of a file the record served.
SOURCE = f"zenodo:{DOI}"
#: The data files of the record version and the sha256 of their bytes (the record's ``SHA256SUMS``, checked against the downloads on 2026-11-06).
FILES: dict[str, str] = {
    "tcdb.fasta": "b0c74f910da3ab4b80180561ef6878ea471dbd4afcb497c1d6fe24dd0b30b360",
    "families.tsv": "8fa8d4c66615dde4264f4efc8f3936cbf6b24a68e0628018721ab4b571cea74b",
    "substrates.tsv": "05bd3d0a4280eff7d7187b80c5b839319485f720bcc5cd49d8740dcf76e6e569",
    "browse.html": "3d39a6a23458e44eaef92b4db8682595ee90dc2fbd37ba6ce074d095a5838520",
    "enzyme.dat": "6e1f553fcaa15ba7018344d4181012002547cf15febeb9d3a03dacdd75963001",
    "enzclass.txt": "a7e77777ac5260f6c86e6127211f036f202cbfb8e11bcc5e638979e538a14782",
}


def file_url(name: str) -> str:
    """The download URL of one data file of the record version."""
    if name not in FILES:
        raise KeyError(f"the Zenodo record {DOI} holds no file {name!r}")
    return f"https://zenodo.org/records/{RECORD_ID}/files/{name}?download=1"


def url_for_sha256(sha256: str) -> str | None:
    """The record's URL of the file whose bytes have this sha256, or ``None`` when the record holds no such file."""
    name = next((name for name, digest in FILES.items() if digest == sha256), None)
    return None if name is None else file_url(name)


def fetch_with_fallback(
    name: str,
    primary_url: str,
    primary_source: str,
    fallback_url: str | None,
    attempt: Callable[[str], tuple[int, str]],
    say: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """``attempt(primary_url)``, else, when it raises (a failed download or a :class:`~funsuite_bgc_np.refhits_db.PinMismatch`, both
    ``RuntimeError``) and the file has a fallback, ``attempt(fallback_url)``. ``attempt`` downloads and checks the file against its pin. Returns
    what the manifest records of the download (its own size and sha256, the source and the URL that served it); a double failure raises the
    fallback's error class with both reasons and both URLs."""
    try:
        size, digest = attempt(primary_url)
        source, url = primary_source, primary_url
    except RuntimeError as primary:
        if fallback_url is None:
            raise
        if say is not None:
            say(f"{name}: {primary_source} did not serve the pinned file ({primary}); reading it from the Zenodo record {DOI}")
        try:
            size, digest = attempt(fallback_url)
        except RuntimeError as fallback:
            raise type(fallback)(
                f"neither {primary_url} nor the Zenodo record {DOI} ({fallback_url}) serves the pinned {name}. {primary_source}: {primary} | Zenodo: {fallback}"
            ) from fallback
        source, url = SOURCE, fallback_url
    return {"name": name, "downloaded_size": size, "downloaded_sha256": digest, "source": source, "url": url}


__all__ = ["CONCEPT_DOI", "DOI", "FILES", "RECORD_ID", "SOURCE", "fetch_with_fallback", "file_url", "url_for_sha256"]
