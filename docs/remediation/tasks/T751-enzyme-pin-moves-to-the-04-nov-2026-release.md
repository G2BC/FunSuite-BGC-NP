# T751 · The ENZYME pin moves to ExPASy's release of 04-Nov-2026

**Status:** done (t751-t450-enzyme-repin-and-locked-envs; ExPASy and version 2 of the Zenodo record give the same bytes, both builds (ExPASy, and the record with ExPASy forced to fail) run live into scratch roots; the kept Af293 tree changes nothing; ruff 0; unit tier `pytest -m "not integration"` on the branch (with T450): 13,088 passed, 231 deselected, 3 failed = 1 real (an undeclared `CONDA_SUBDIR` read, fixed in the last commit) and the 2 Ctrl-C tests of `tests/test_starbase_batch.py` that fail only when pytest runs as a background job and pass in the foreground; not run: a whole-tree base-versus-branch reconciliation, `funsuite setup` itself, any Starship tree)

**Feature:** setup (ENZYME `enzyme_db.py`, `pinned_data_record.py`) · follow-up of T495 part 1 and T673 (board decision 84: "ENZYME pin: Move new files")

Python · effort S · built in one batch with T450 (locked environments), so every host runs `funsuite setup` once for both

## Why this card exists

ExPASy published ENZYME release 04-Nov-2026 two hours after T495 part 1 checked the pin on 2026-11-04. The pin (release 02-Sep-2026) stayed because every EC a report records names
the release that checked it; T673 made setup read the old bytes from version 1 of the Zenodo record of the pinned data. Board decision 84 (2026-11-07) moves the pin to the new release.

## What was built

- `enzyme_db.py`: `RELEASE` 2026-11-04, `RELEASE_LABEL` 04-Nov-2026, `ENTRIES` 9,622,539 bytes sha256 `8864b3b5...`, `CLASSES` 20,805 bytes sha256 `aab30cca...` (taken from a live download of
  ftp.expasy.org on 2026-11-07, `Last-Modified: Wed, 04 Nov 2026 15:00:00 GMT`; ExPASy serves no later release). The docstring records the history of the pin and what the release changes.
- `pinned_data_record.py`: one `Record` (a record version and the files one database's pins read) for each database: `TCDB` is version 1 (`10.5281/zenodo.23954803`), `ENZYME` is version 2
  (`10.5281/zenodo.24010963`), because version 2's `families.tsv` has family `1.D.423`, which is not TCDB's pin. `fetch_with_fallback(record, ...)` takes the record; `tcdb_db.py` and
  `enzyme_db.py` pass theirs. Version 2's files were downloaded and compared with ExPASy's: byte for byte equal (md5 and sha256).
- `bgc_annotate/product_names.py`: rung N1 gives no name from an accepted name that begins with `TEMPLATE:` (ENZYME's drafting marker: EC 1.2.8.2 of this release is
  `TEMPLATE: aldehyde dehydrogenase (FAD-independent)`). The rule is a guard, as the non-ASCII one next to it; no recorded name could be changed by it, because 1.2.8.2 did not exist before.
- Tests: `tests/test_pinned_data_record.py` (per database, the new pins by value, the old release not found by digest), `tests/test_ec_nomenclature.py` (the synthetic release follows
  the new label; the integration test also asserts what this release changed), `tests/test_annotation_tcdb.py` (TCDB's record), `tests/test_product_name_rungs.py` (the `TEMPLATE:` guard; fails without it).
- Docs: `README.md`, `NOTICE`, `CLAUDE.md`, `docs/bgc_annotate.md` (§25 item 1, the sources table, §29 N1), `docs/linux_host.md`, `docs/third_party_licenses.md`, `CHANGELOG.md`, card T673.

## Outcome

**What the release changes** (`$SCR/T751/diff_nomenclature.py`, no tool run): 8,472 -> 8,503 entries: 31 new active ECs (1.1.1.445, 1.1.1.446, 1.13.12.25, 1.14.11.83/84, 1.2.8.2, 1.3.1.130/131, 1.3.3.19,
1.5.1.58, 2.1.1.407, 2.3.1.337/338/339, 2.4.1.401, 2.5.1.162, 2.7.9.7, 3.1.1.126, 3.1.3.113/114/115, 3.12.1.2, 3.2.1.230/231, 4.1.2.68, 4.3.99.6/7, 5.1.1.26, 5.1.2.8, 6.1.3.2, 6.2.2.4, all `unknown`
under the old release), EC 2.1.1.55 deleted (tRNA (adenine-N(6)-)-methyltransferase), three accepted names changed (1.1.1.316 now `L-galactose 1-dehydrogenase (NAD(+))`, 2.3.1.204
`lipoyl-[GcvH]:protein N-lipoyltransferase`, 3.2.1.215 `arabinogalactan L-arabinofuranosyl-alpha-(1,3)-D-galactopyranoside arabinofuranosidase`); 41 preliminary, 1,314 transferred and 410 classes
unchanged (class 7: the same 98 active translocases and 77 transferred entries); `enzclass.txt` differs from the old one by the date and one stray full stop.

**The kept Af293 tree** (`$SCR/T512/af293tree`, `$SCR/T751/census.py`, read-only; a tree older than T474/T489, so it carries no `ec_status`: the check is made with the package's own
`row_ecs` and `Nomenclature.check`): 546 distinct ECs written (eggNOG-mapper 445 rows, Swiss-Prot references 6,816, dbCAN-sub 7, CUPP 18) on 548 genes. Old and new release give the same
status for all of them (460 active, 83 partial, 1 preliminary, 2 unknown) and not one has a different `ec_normalised` or accepted name. **So no gene's `GeneAnnotation.ec`, no EC vote and no
P18 N1 name changes on this tree.** For another genome the movement is bounded the same way: only a gene that carries one of the 35 ECs above can move (a new EC turning `unknown` into
`active`, EC 2.1.1.55 turning `active` into dropped, three names).

**One finding with a guard:** the release writes EC 1.2.8.2 as `TEMPLATE: aldehyde dehydrogenase (FAD-independent)`, an upstream drafting marker. Without the guard, a gene whose consensus is that EC
would have been named by it (rung N1 writes the accepted name as written). It cannot happen on the Af293 tree.

**Live** (`$SCR/T751/live_build.py`, the real `enzyme_db.bootstrap_enzyme` into scratch roots, not `funsuite setup`): ExPASy -> 8,503 entries, ready; ExPASy's host made unresolvable -> both files from
`zenodo:10.5281/zenodo.24010963`, byte-identical installation. The main checkout's installation (02-Sep-2026) fails the pre-flight with the message that names `funsuite setup --tools enzyme`.

**Not done / for the user:** `funsuite setup --tools enzyme` on this Mac and on EBC (it replaces the two files; with T450's change, simply `funsuite setup`). Not measured: the 368-Starship trees
(the Af293 tree is the card's measurement). Re-running `funsuite bgc-annotate <sample dir>` on a tree annotated before records `enzyme_release` 2026-11-04 from the caches.

## Decided after the build (the user, 2026-11-07, board decision 84)

The guard on rung N1 stays ("Keep the guard"): ExPASy's 04-Nov-2026 `enzyme.dat` writes EC 1.2.8.2's accepted name as
`DE   TEMPLATE: aldehyde dehydrogenase (FAD-independent).` (checked in the downloaded file), and no gene is named `TEMPLATE: ...`.
