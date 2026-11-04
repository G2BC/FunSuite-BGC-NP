# T665 · TCDB no longer serves the snapshot FunSuite pins: how does a new installation get it?

**Status:** todo (decision for the user)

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
