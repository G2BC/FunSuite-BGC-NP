# T341 · Annotation: TCDB's pins break setup whenever TCDB changes (decision card)

**Status:** done (decided 2026-10-21, decision 42: option A, keep as built; nothing to change)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S (A, C) to M (B) · depends on: T274 (stacked below)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and `docs/bgc_annotate.md` §21 items 1, 2
and 7.

## Decided (the user, 2026-10-21, decision 42)

- Option A (the card recommended B): keep the four pins as T274 built them (sizes, sha256 and the snapshot date 2026-10-21).
  When `funsuite setup --tools tcdb` fails because TCDB changed, a new card downloads the new snapshot, renews the four pins and
  the date, re-measures the fixture's rows and records what changed. B (a deposit of the snapshot) and C (the snapshot of the
  day) are not taken.

## Why this card exists

TCDB has no numbered release: its download page serves the database as it is at each request. T274 followed decision 37
("the newest release when a card runs, pinned with checksums; an upgrade is a card") and the orchestrator's instruction
for a moving source (as T273 did for MEROPS's `current_release`): four downloads are pinned by size and sha256 with the
date they were taken, 2026-10-21, and `funsuite setup --tools tcdb` fails, saying TCDB changed, when what it downloads
is not that snapshot. An installation already built keeps working; a new installation (a new host, a fresh checkout, a
rebuilt `third_party/`) cannot be made once TCDB has changed, until a card renews the pins.

Measured by T274 (2026-10-21):

- `/public/tcdb` (the FASTA) is a static file, `Last-Modified` 2025-08-04, 24,281 records, while the home page counted
  24,776 proteins the same day; the Internet Archive holds 36 captures of it since 2016, with 29 different digests.
- `families.py`, `getSubstrates.py` and `browse.php` are generated at each request. The family table has 20 different
  digests in 23 Internet Archive captures from 2020-10-29 to 2025-11-08, and two captures six days apart (2023-06-02,
  2023-06-08) already differ. The substrate script writes its lines in another order at each request; T274 pins the
  sorted lines, and the TC-System page by the class and subclass names only, so neither breaks the pin on its own.
- So a fresh `funsuite setup --tools tcdb` is likely to fail within weeks to months of 2026-10-21.

The files are small (about 15 MB) and, as far as tcdb.org states a licence, under CC BY-SA 3.0 Unported (spec §21.7,
flagged for decision 13's review), which allows sharing a copy with attribution.

## Options

- **A (as built):** keep the pins; when setup fails, a card downloads the new snapshot, renews the four pins and the
  snapshot date, re-measures the fixture's rows (the integration test `test_the_installed_database_answers_like_the_fixture`
  says whether DIAMOND's answers changed) and records what changed. Reproducible to the byte; costs a card per TCDB update
  and blocks new installations in between.
- **B (recommended if the user accepts hosting a copy):** publish the pinned snapshot (the four files of 2026-10-21, with
  a README carrying TCDB's attribution and CC BY-SA 3.0, the licence decision 13 reviews) somewhere that does not move, a
  Zenodo record of the project for instance, and point the pins' URLs at it; tcdb.org stays the source named in the
  manifest. Setup then always works and the result never changes; an update is still a card. Needs the user to publish
  the record and to accept redistributing TCDB's data (decision 13).
- **C:** pin nothing that moves: setup downloads TCDB as it is that day, records the date and every file's sha256 in the
  manifest (and the run records them, as it does now), and the pre-flight checks the installation against its own
  manifest. Setup always works; two hosts set up on different days give different rows, which the recorded sha256 makes
  visible but not reproducible. Departs from decision 37's "pinned with checksums".

## Task

Record the answer in a `## Decided` section here. For B: deposit the snapshot, change the four `TcdbPin` URLs in
`tcdb_db.py` (keeping the sizes and digests), the README and spec §21. For C: replace the pin check by a manifest of the
day (the cache key already holds the sha256 of what was built), with tests, and update spec §21, the README and
`docs/third_party_licenses.md`.
