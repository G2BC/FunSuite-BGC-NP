# T673 · `funsuite setup` falls back to the Zenodo record of the pinned third-party data

**Status:** done (2026-11-06: the record 10.5281/zenodo.23954803 is published; setup falls back to it for TCDB and ENZYME, live-checked against both servers)

**Feature:** setup (TCDB `tcdb_db.py`; ENZYME `enzyme_db.py`, whose folder T495 part 1 added) · split off T665 (decision 78)

Python · effort S · depends on: T665 (the prepared folder), T495 part 1 (ENZYME's section of the same folder), the user publishing the record

## Why this card exists

TCDB and ExPASy ENZYME serve only their current state, so a pin by size and sha256 (`tcdb_db.TcdbPin`, `enzyme_db`) stops matching whenever the owner changes a
file, and a new installation then fails (the EBC workstation, 2026-11-02; TCDB's generated tables had changed within two weeks of the first pin). T665 re-pinned TCDB to
2026-11-04 and prepared the bytes it pinned, unmodified, as a folder for a Zenodo record, `zenodo-pinned-data/` (a `README.md` with each file's source URL, download date,
licence and pinned digest, `SHA256SUMS`, and `tcdb/` with the four raw downloads and their `DOWNLOAD_RECORD.tsv`; T495 part 1 added `enzyme/` with the two ENZYME files). The user publishes the
record; this card makes setup read it.

## Task (when the record exists)

1. The record's DOI and the file URLs (`https://zenodo.org/records/<id>/files/tcdb/<name>?download=1` or the DOI's), pinned in one place beside the pins
   (`tcdb_db.TcdbPin` gains `fallback_url`; the size and sha256 of the digest form stay the pin; `enzyme_db`'s pins gain the same).
2. `fetch_pin` tries tcdb.org first; when the download fails (any `RuntimeError` from `refhits_db.download`, HTTP 404 included) or its digest form is not the pinned
   one (`PinMismatch`), it fetches the same file from the record and checks it against the same pin. Both outcomes are said in the setup output and in
   `manifest.json` (`downloaded[].source`: `tcdb.org` or `zenodo:<doi>`), so a database built from the archive says so. Nothing downloads at run time (the pre-flight
   only verifies).
3. The same for ENZYME (`enzyme_db`, T495 part 1) with the record's `enzyme/` files: `enzyme.dat` (9,595,340 bytes, sha256 `6e1f553f...`) and `enzclass.txt` (20,806 bytes, sha256 `a7e77777...`) are the pinned
   release of 02-Sep-2026 byte for byte, so the fallback URL carries the same size and sha256 as the ExPASy one and there is no digest form. `enzyme_db.ENTRIES` / `CLASSES` (`PinnedFile`) gain the fallback;
   `fetch_pinned` tries ftp.expasy.org first and, when the download fails or `PinMismatch` says ExPASy serves another release, fetches the record's file and checks it against the same pin; the message of a
   double failure names both URLs and the release ExPASy serves. `manifest.json`'s `files` must stay `[source_record(pin)...]` (name, url, size, sha256), because `manifest_problems` compares it with the
   pins: record the source that served each file in a new `downloaded` list, never inside `files`, or every installation made before fails its pre-flight. ENZYME is the case this fallback is for:
   ExPASy replaces the files in place and keeps no archive, so the day it releases again every new host fails without the record (an installation made before keeps working).
4. A test with a stand-in downloader (tcdb.org answers 404 or other bytes, the record answers the pinned bytes): the build succeeds and names the source; neither
   source serving the pinned bytes fails naming both URLs. No network in the unit tier.
5. Docs: `docs/linux_host.md` §4.1 (copying the Mac's installation is no longer needed), `README.md`, `docs/bgc_annotate.md` §21 item 1 and §25 item 1, `docs/third_party_licenses.md`
   (the redistribution and its attribution), `CHANGELOG.md`.

## Acceptance

- On a host that holds no copy of `third_party/tcdb`, `funsuite setup --tools tcdb` builds the pinned snapshot while tcdb.org serves other bytes (check by pointing the
  primary URL at a file with other content in the test, and live once on the Linux host).
- The digest-form checks are unchanged: the archive's bytes must equal the pinned ones, or the build installs nothing.

## Outcome

**The record** (the user's, published 2026-11-04): version DOI `10.5281/zenodo.23954803` of the concept `10.5281/zenodo.23954802`, "FunSuite-BGC-NP: pinned
snapshots of third-party databases", licence field CC BY 4.0. Zenodo stores the files flat (no `tcdb/` or `enzyme/` folders): `tcdb.fasta`, `families.tsv`,
`substrates.tsv`, `browse.html`, `enzyme.dat`, `enzclass.txt`, `README.md`, `SHA256SUMS`, `DOWNLOAD_RECORD.tsv`. All six data files were downloaded on
2026-11-06 and are byte for byte the prepared folder, its `SHA256SUMS` and the pins. Two notes for the maintainers: the record's one `DOWNLOAD_RECORD.tsv` is
ENZYME's (657 bytes), so TCDB's (1,234 bytes, sha256 `622ca3c1...`, listed in `SHA256SUMS` as `tcdb/DOWNLOAD_RECORD.tsv`) is not in it; and the record's
licence field says CC BY 4.0 while TCDB's text is CC BY-SA 3.0 Unported and the GNU FDL, which the README states file by file (`docs/third_party_licenses.md`).

**Built** (branch `t673-setup-falls-back-to-the-zenodo-record`):

- `src/funsuite_bgc_np/pinned_data_record.py` (new): the record's id, version and concept DOIs, `SOURCE` (`zenodo:<doi>`), the six data files with the
  sha256 of their bytes, `file_url(name)`, `url_for_sha256(sha256)` and `fetch_with_fallback`, which tries the owner's URL and, when it raises (a failed
  download or a `PinMismatch`), the record's, the caller's `attempt` checking each against the pin; a double failure raises the fallback's error class with
  both URLs and both reasons. The version DOI is pinned, never the concept's latest version.
- `tcdb_db.py`: `TcdbPin.fallback_url` (not in `record()`, so the manifest's `files` and every installation made before are unchanged), the four pins'
  record URLs, `fetch_pin` through `fetch_with_fallback` (the digest-form check unchanged), `downloaded[].source` / `url` in the manifest, a setup line naming
  the files that came from the record.
- `enzyme_db.py`: the fallback is found by content (`url_for_sha256(pin.sha256)`, so the shared `refhits_db.PinnedFile` is untouched and the tests'
  synthetic pins have none); `fetch_pinned` through `fetch_with_fallback` (the mismatch message still names the release ExPASy serves); the manifest's new
  `downloaded` list (never inside `files`).
- Tests: `tests/test_pinned_data_record.py` (8: the DOIs, the URLs, every pin's fallback, the fallback's four cases), `tests/test_annotation_tcdb.py`
  (tcdb.org answering 404 for the FASTA and another family table, the record serving the pinned bytes: the build succeeds and names each source; neither
  serving them installs nothing and names both) and `tests/test_ec_nomenclature.py` (ExPASy serving a later release and failing on `enzclass.txt`: both from
  the record; ExPASy serving the pin: the record not asked; neither: nothing installed, both named). No network.
- Docs: `docs/linux_host.md` §4.1 (no copying), `README.md`, `docs/bgc_annotate.md` §21 item 1 and §25 item 1, `docs/third_party_licenses.md`, `CLAUDE.md`,
  `CHANGELOG.md`, the two modules' docstrings.

**Live (2026-11-06, the real builders into scratch roots, 3 threads):** tcdb.org's family table had gained family `1.D.423` (142,363 bytes against the pinned
142,267), so `families.tsv` came from the record and the other three from tcdb.org: 24,279 proteins, the pinned snapshot. **ExPASy had published ENZYME
release 04-Nov-2026** (`Last-Modified: Wed, 04 Nov 2026 15:00:00 GMT`, two hours after T495 part 1's check; `enzyme.dat` 9,622,539 bytes, `enzclass.txt`
20,805), so both ENZYME files came from the record and the installation is the pinned 02-Sep-2026 release; with ExPASy forced to fail, the same. Before this
card both builds failed on a fresh host. An installation made before (this Mac's ENZYME of 02-Sep-2026) is unaffected.

**Version 2 of the record** (the user's, `10.5281/zenodo.24010963`, published 2026-11-06, concept `10.5281/zenodo.23954802`): the folder prepared
on 2026-11-06 (`~/funsuite-zenodo-pinned-data-2026-11-06` on the maintainer's Mac): TCDB as tcdb.org served it at 12:34 UTC (only `families.tsv` differs
from version 1, by family `1.D.423`; the FASTA is the same file and the substrate table and TC-System page give the same pinned forms) and ENZYME release
04-Nov-2026 (31 new active ECs, EC 2.1.1.55 deleted, three accepted names changed), at the top level with `tcdb_DOWNLOAD_RECORD.tsv` and
`enzyme_DOWNLOAD_RECORD.tsv` (the TCDB record version 1 lacks), `README.md` and `SHA256SUMS`. Checked against the folder on 2026-11-06: the ten files,
their names, sizes and md5, are the folder's. Two defects of the published README, harmless to setup (which reads only the six data files): `SHA256SUMS`
was written before the README was edited, so `shasum -c SHA256SUMS` fails on `README.md` alone (listed `4b0a324a...`, published `3f12f1af...`); and the
edit left the opening sentence without its separator ("...2026-11-06)**Version 1 holds..."). A later version can carry the fixed README and checksum.
Setup does not read version 2: `pinned_data_record.DOI` stays version 1's until a re-pin card moves TCDB's and ENZYME's pins to it.

**Not done, for a card of its own:** moving the ENZYME pin to release 04-Nov-2026 (every EC a report records names the release that checked it, and a new
release is a new record version too: **done by T751 on 2026-11-07**, which also made the record's pins per database: ENZYME reads version 2, TCDB version 1); the acceptance's live run on the Linux host.

