# T665 · TCDB no longer serves the snapshot FunSuite pins: how does a new installation get it?

**Status:** done (t665-tcdb-re-pinned-and-recalibrated, this commit; the user's decision 78, option B plus a Zenodo folder: TCDB re-pinned to 2026-11-04, the live `bootstrap_tcdb` against tcdb.org built it in 33 s into a scratch directory, both calibration scripts run again on it with every number unchanged, Af293: 0 genes change TC family, transport vote or role; the raw files and README for Zenodo prepared, T673 written; not verified: the Linux host, the pre-flight of the web job, the Mac's own `funsuite setup --tools tcdb`, which the user runs)

**Feature:** setup (TCDB, `tcdb_db.py`, T274, T341, T538, T539)

## Facts (2026-11-03)

- FunSuite pins TCDB as the site served it on 2026-10-21 (TCDB has no numbered release): the protein FASTA `/public/tcdb`, the tables
  `families.py` and `getSubstrates.py` (as sorted lines) and the TC-System page. `funsuite setup --tools tcdb` downloads them, checks
  them and builds `tcdb.faa` / `.refs.tsv` / `.dmnd`; the downloads are deleted once built.
- On 2026-11-03 the FASTA is unchanged (13,590,695 bytes, the pinned sha256), but `families.py` gives 142,267 bytes of sorted lines (the
  pin: 141,797) and `getSubstrates.py` answers HTTP 404. A new installation therefore fails (the EBC workstation, 2026-11-02).
- The installation the Mac built from the pinned files is complete, and setup keeps such an installation (`check_tcdb_health`: its
  manifest, its file sizes and the DIAMOND that built it). `docs/linux_host.md` §4.1 copies it to the EBC host. The transport floors were
  calibrated on this snapshot (T538, T539), so moving to TCDB's current state is not a neutral update.
- TCDB states its text is under CC BY-SA 3.0 Unported and the GNU FDL (T274), so the snapshot can be redistributed with attribution
  under the same licence (flagged for decision 13's review).

## Options

- **A (recommended):** publish the four pinned files of 2026-10-21 (about 15 MB) as an archive of FunSuite (a release asset or Zenodo),
  pinned by size and sha256 as today, with TCDB's attribution and licence; setup downloads it from there. The snapshot stays the one the
  floors were calibrated on, and every new installation can build it.
- **B:** re-pin TCDB to its current state once the substrate script answers again; re-run T538's calibration and T539's transport calls
  on the new snapshot; results move against the runs made so far.
- **C:** keep copying an installation from a machine that has one (today's `docs/linux_host.md` §4.1); a new user without such a machine
  cannot install TCDB.

## Board review (2026-11-04)

Decide with T495 part 1 (same failure mode). The review found two catches in option A: setup deletes the raw downloads after the build (`tcdb_db.py`, `shutil.rmtree(downloads)`), so unless a copy of the four pinned files survives the archive is of the derived `tcdb.faa` / `.refs.tsv` and the builder changes; and the repository is private, so a fresh host needs a public archive (e.g. Zenodo, with the CC BY-SA attribution), never a vendored copy (T65). Variant A': archive only the two changed tables and keep downloading the FASTA. `SNAPSHOT_DATE` in `tcdb_db.py` is 2026-10-22 (the substrate table, T428); the other three files are of 2026-10-21.

## Decided

The user (decision 78, on the T306 branch's README, 2026-11-04): "Re-pin the current releases and recalibrate as described in item 3 and then create the files for zenodo". That is option B of
this card (re-pin and recalibrate) and a prepared archive of the pinned bytes (the archive of option A, published by the user, not by the package). Setup keeps downloading from tcdb.org with the
new pins; reading the Zenodo record is card T673.

## Outcome

**What TCDB serves on 2026-11-04.** The FASTA (`/public/tcdb`) is the file pinned on 2026-10-21 (13,590,695 bytes, `Last-Modified` 2025-08-04, same sha256). `families.py` is 142,267 bytes (2,301
lines; the pin had 2,294 and still lists `9.B.62`, which is gone), `getSubstrates.py` answers **200** (449,841 bytes, 9,227 systems; four of four requests, the same sorted lines each time: the 404 of
2026-11-03 did not repeat, and TCDB's `/public` directory has no static substrate file, so there was no other source to find), `browse.php` names 8 classes and 57 subclasses (56). Nothing needed the
fallback of "TCDB serves no substrates"; if the script disappears `fetch_pin` fails loudly, as it did.

**Re-pin.** `tcdb_db.py`: `SNAPSHOT_DATE` 2026-11-04, the three digests and sizes, `SNAPSHOT_NOTE`; `BUILDER_VERSION` stays 1 (the layout is unchanged). The database built from the new pins has
byte-identical `tcdb.faa`, `tcdb.dmnd`, `tcdb_benchmark.faa` / `.dmnd`; `tcdb.refs.tsv` differs in 29 lines (the proteins of `9.B.62`: `family_in_table` false, `tc_family_name` null). The live
`bootstrap_tcdb()` (not `funsuite setup`) into `$SCRATCH/t665/tcdb-live` downloaded the four files from tcdb.org, passed the pins and was `ready` in 32.6 s, with files identical to the build from
the saved downloads. The `tcdb` annotator's cache key contains the snapshot date, so every tree searches TCDB again at its next BGC Annotate run; an installation of the older snapshot fails the
TCDB pre-flight naming `funsuite setup --tools tcdb` (checked on the main checkout's installation, read only).

**Recalibration, by the repository's own scripts, rules unchanged** (inputs: the new database; Swiss-Prot Fungi 2026_03, `uniprot_sprot_fungi.dat.gz`, 62,662,468 bytes, sha256 `f48c3750...`, still
`current_release` and downloaded to scratch; `go-basic.obo` of the main checkout's `third_party/go`, read only; 4 threads). `tcdb_floor_calibration.py`: the whole record equals the committed one
(gold set 622 + 5,290 + 484 + 143, 543 target transporters, 288-point grid, chosen floors 0.20 / 0.40 / 0.40, intervals, frontier, false calls by family). `tcdb_transport_calls.py`:
`transport_calls.yaml` is byte for byte the committed file, and the record equals the committed one (end-to-end precision 0.727 -> 0.985, sensitivity 0.943 -> 0.925, waiver 0.30). Written again:
`floor_calibration.json` and `transport_call_calibration.json` with `measured_on` 2026-11-04, `tcdb.snapshot_date` 2026-11-04, `funsuite_version` 0.2.0 and the transport record's
`floors.record_sha256`; **their `af293` sections are the ones T538 and T539 recorded** (each reads that card's own tree, with the roles that tree gave; the only Af293 tree on this host, the user's
older results ZIP of 2026-10-23, reproduces every gene, best hit and count of the sections and differs in 4 + 38 `role` / `protein_class` fields the tree itself carries). No `TOOL_DEFAULTS`,
policy, class map or vocabulary change; `reconciliation_version` does not move.

**Effect on Af293** (`GCF_000002655.1`, 1,066 BGC genes, 1,065 proteins; base = installed 2026-10-22 database, branch = 2026-11-04; today's floors, waiver and rules; script
`$SCRATCH/t665/af293_ab.py`): a real DIAMOND search of the 1,065 proteins (4 CPUs) against the new database writes 1,493 hit rows, identical as sets to the 1,493 the tree kept; the 296 `tcdb` rows
are identical (0 proteins, 0 genes differ; 231 genes with a TC family row on both); the transport verdict of the 280 `transporter_tc` rows is identical (134 vote); so 0 genes change their TC family,
transport vote or role. Three proteins have a non-best hit in `9.B.62.1.5|Q4KCN4`. Reconciliation was not re-run: its input rows and the data it reads are byte-identical.

**Zenodo folder** (`$SCRATCH/zenodo-pinned-data/`, not in the repository, nothing uploaded): `README.md` (what each file is, source URL, download date, licence quoted from the footer of tcdb.org, read
again on 2026-11-04, citation, the digest forms, and how to add `enzyme/` for T495 part 1), `SHA256SUMS` (`shasum -a 256 -c` passes), `tcdb/{tcdb.fasta,families.tsv,substrates.tsv,browse.html}` exactly as
downloaded on 2026-11-04 at 12:22-12:23 UTC, and `tcdb/DOWNLOAD_RECORD.tsv` (URL, HTTP status, server date, bytes, sha256 and the pinned digest form). 14 MB. The licence is the site's footer
(CC BY-SA 3.0 Unported and the GNU FDL), which speaks of "the text of this website": the README says so and leaves the review to decision 13. T495 part 1 adds `enzyme/` and regenerates `SHA256SUMS`
with the command at the end of the README.

**New card.** T673 (setup falls back to the Zenodo record once it is published; waits for the user's DOI and file URLs).

**Not verified.** The Linux host (no session connects to it; `docs/linux_host.md` §4.1 gives the commands), a `funsuite setup --tools tcdb` on the Mac (only the same function against a scratch
directory), the web job's pre-flight, `funsuite setup --check-only` in the main checkout (it will say the TCDB installation is not the snapshot until the user runs setup). Verify: `ruff check src workflow
tests` 0; the unit tier `pytest -m "not integration"` in three shards of the 184 test files: 11,213 passed, 0 failed, 222 integration tests deselected (two tests of `tests/test_starbase_batch.py` failed in the shard that was started with `nohup ... &`, because a background shell leaves SIGINT ignored and they assert the default handler; run in the foreground the file passes, 43 of 43). No snakemake, workflow or web file changed, so `snakefmt`, `snakemake -n` and the web gates were not run.

```bash
funsuite setup --tools tcdb
```
