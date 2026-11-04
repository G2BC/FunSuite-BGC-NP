# T673 · `funsuite setup` falls back to the Zenodo record of the pinned third-party data

**Status:** todo (waits for the user's Zenodo record)

**Feature:** setup (TCDB `tcdb_db.py` now; ENZYME `enzyme_db.py` once T495 part 1 adds its folder) · split off T665 (decision 78)

Python · effort S · depends on: T665 (the prepared folder), T495 part 1 (ENZYME's section of the same folder), the user publishing the record

## Why this card exists

TCDB and ExPASy ENZYME serve only their current state, so a pin by size and sha256 (`tcdb_db.TcdbPin`, `enzyme_db`) stops matching whenever the owner changes a
file, and a new installation then fails (the EBC workstation, 2026-11-02; TCDB's generated tables had changed within two weeks of the first pin). T665 re-pinned TCDB to
2026-11-04 and prepared the bytes it pinned, unmodified, as a folder for a Zenodo record, `zenodo-pinned-data/` (a `README.md` with each file's source URL, download date,
licence and pinned digest, `SHA256SUMS`, and `tcdb/` with the four raw downloads and their `DOWNLOAD_RECORD.tsv`; T495 part 1 adds `enzyme/`). The user publishes the
record; this card makes setup read it.

## Task (when the record exists)

1. The record's DOI and the file URLs (`https://zenodo.org/records/<id>/files/tcdb/<name>?download=1` or the DOI's), pinned in one place beside the pins
   (`tcdb_db.TcdbPin` gains `fallback_url`; the size and sha256 of the digest form stay the pin).
2. `fetch_pin` tries tcdb.org first; when the download fails (any `RuntimeError` from `refhits_db.download`, HTTP 404 included) or its digest form is not the pinned
   one (`PinMismatch`), it fetches the same file from the record and checks it against the same pin. Both outcomes are said in the setup output and in
   `manifest.json` (`downloaded[].source`: `tcdb.org` or `zenodo:<doi>`), so a database built from the archive says so. Nothing downloads at run time (the pre-flight
   only verifies).
3. The same for ENZYME (`enzyme_db`) with the record's `enzyme/` files.
4. A test with a stand-in downloader (tcdb.org answers 404 or other bytes, the record answers the pinned bytes): the build succeeds and names the source; neither
   source serving the pinned bytes fails naming both URLs. No network in the unit tier.
5. Docs: `docs/linux_host.md` §4.1 (copying the Mac's installation is no longer needed), `README.md`, `docs/bgc_annotate.md` §21 item 1, `docs/third_party_licenses.md`
   (the redistribution and its attribution), `CHANGELOG.md`.

## Acceptance

- On a host that holds no copy of `third_party/tcdb`, `funsuite setup --tools tcdb` builds the pinned snapshot while tcdb.org serves other bytes (check by pointing the
  primary URL at a file with other content in the test, and live once on the Linux host).
- The digest-form checks are unchanged: the archive's bytes must equal the pinned ones, or the build installs nothing.
