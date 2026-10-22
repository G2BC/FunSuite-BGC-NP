# T428 · TCDB: the substrate table's pin renewed (2026-10-22)

**Status:** done (t428-tcdb-substrates-pin-renewed, this commit; pytest `-m "not integration"` and ruff on the branch; the four
pinned downloads re-read on 2026-10-22, three unchanged; `funsuite setup --tools tcdb` then builds the database)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort XS · found by `funsuite setup` on 2026-10-22 (the clean-version setup of the merged `main`) ·
decision 43 (T341: keep the TCDB pins and renew them by a card)

## Why this card exists

`funsuite setup` refused TCDB on 2026-10-22:

```
✗ tcdb: installation failed: https://www.tcdb.org/cgi-bin/substrates/getSubstrates.py: the sorted_lines of the download has
  size 449735 and sha256 4041a02b8fa43e2cb6628a57175e2d72e7cd566160fb6ab636c654030688d82d, pinned 449693 b74c28138172...
```

TCDB has no numbered release (T274), so its four downloads are pinned by size and sha256 with the date they were read
(`tcdb_db.SNAPSHOT_DATE`, the version every run records). The pins hold until TCDB changes what FunSuite reads; then setup
fails and the renewal is a card (decision 43, T341). `tcdb` is a default annotator, so a default BGC Annotate run, and with it
a default web job, could not start until TCDB was installed.

## Task

Re-read the four pinned downloads, compare each with its pin, and renew what changed: the pin, `SNAPSHOT_DATE`, the tests and
the docs that quote them.

## Outcome

- **What changed upstream.** The four downloads were re-read on 2026-10-22 with `tcdb_db`'s own `download` and `digest_form`.
  The FASTA (`/public/tcdb`), the family table (`families.py`) and the TC-System page (`browse.php`) are byte for byte their
  pins. The substrate table (`getSubstrates.py`, pinned on its sorted lines) differs in ONE line, compared with T274's
  download of 2026-10-21 (whose sorted lines are the pinned 449,693 bytes, `b74c28138172`):

  ```
  < 2.A.106.1.7	CHEBI:29035;manganese(2+)
  > 2.A.106.1.7	CHEBI:29035;manganese(2+)|CHEBI:39124;calcium ion|CHEBI:5584;hydron
  ```

  TCDB added two substrates to one transport system of family 2.A.106. No protein, family or class changed.
- **Renewed.** `tcdb_db.SUBSTRATES` is 449,735 bytes, sha256 `4041a02b8fa43e2cb6628a57175e2d72e7cd566160fb6ab636c654030688d82d`;
  `SNAPSHOT_DATE` is `2026-10-22` (the date all four pins were last read and matched); `SNAPSHOT_NOTE` says which table was
  renewed and why.
- **Effect on results.** A tree built before reads TCDB `2026-10-21` in its records; a database built before is refused by the
  pre-flight (its manifest names the old snapshot) and rebuilt by `funsuite setup --tools tcdb` (about 15 MB, under a minute).
  Only the substrates of a hit on TC 2.A.106.1.7 can differ in a row.
- **Tests and docs.** The assertions that pin the snapshot date and the substrate pin (`tests/test_annotation_tcdb.py`,
  `tests/test_pipeline_runner.py`), `README.md`, `docs/bgc_annotate.md` (the annotator table, the source table and the
  TCDB section's pin table), `docs/third_party_licenses.md` and the TCDB fixture's README. The fixture's 71 substrate lines hold no line of 2.A.106.1.7
  and are unchanged.

Commit: `fix(tcdb): renew the substrate table's pin (TCDB changed on 2026-10-22)`
