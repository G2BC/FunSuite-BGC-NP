# T495 · The ENZYME pin outlives ExPASy's release, and three EC follow-ups of T489

**Status:** done (t495-t652-t667-small-follow-ups, this commit's branch; **part 1** done earlier on the user's decision 78 (the pin did not move; the fallback to the Zenodo record is T673); **part 2** done and tested: `reconcile._consistent` reads the ENZYME-normalised ECs (policies 1.42.0), the unit tests fail on the base and pass, an offline A/B on the real Af293 rows and 40 Starship trees changes no decision; **part 3** checked and decided: CUPP documents nothing about its `0` serial, the four Af293 values equal CAZy's `-` listings, FunSuite keeps them `unknown` (the translation is the PI's call, `docs/bgc_annotate.md` §25 item 6); **part 4** checked, no change needed: a preliminary EC is named by its own entry's `DE`, never by its sub-subclass, and never as IUBMB's (§25 item 7, a test pins it). Not run: a whole-tree base-versus-branch reconciliation (unit tests on synthetic rows and a pure-function A/B over the stored rows only). Split: T736, the reaction class P1 prints still reads the written ECs; 2026-11-07, board decision 84: parts 3 and 4 stay as built, and the pin moves to ExPASy's release of 04-Nov-2026 in card T751)

**Feature:** BGC Annotate (shared data asset, lane EC of the annotation pack of 2026-10-28)

Python · effort S · follow-up of T489 (board decision 58) · part 1 matters before any other host runs `funsuite setup`

## Why this card exists

T489 pins ExPASy ENZYME's release of 2 September 2026 by size and sha256 and installs `enzyme.dat` and `enzclass.txt` byte for byte. It found four things it did not settle.

### 1. ExPASy replaces the files in place and keeps no archive (decision for the user)

`https://ftp.expasy.org/databases/enzyme/` lists the six current files only; the previous release is not there (the directory's files were last modified 2026-09-02, so releases come every few weeks). Once ENZYME is released again, a fresh `funsuite setup --tools enzyme` fails with the pin's size and sha256 mismatch (the message names the release now served and the refresh procedure), and so does `funsuite setup` as a whole on every new host, until someone moves the pin. An installation made before keeps working, and every row names its `enzyme_release`. Options (for the user):

- (a) leave it: moving the pin is a one-line change with the procedure in `enzyme_db.py`, made whenever a card needs a newer nomenclature (the same policy as the taxdump pin, T458, except that NCBI keeps dated archives and ExPASy does not);
- (b) a second source for the pinned release: the files are CC BY 4.0, so a copy of the pinned release can be hosted (a Zenodo record or a GitHub release asset of the project, with the attribution) and listed as a fallback URL of the same pin (size and sha256 unchanged), while the Internet Archive snapshots of `ftp.expasy.org/databases/enzyme/enzyme.dat` are not a pin we control;
- (c) pin nothing but the format: install whatever ExPASy serves, record its release and sha256 in the manifest, and let a report name the release that checked its ECs (it already does). This gives up the byte-for-byte reproducibility the other assets keep.

Recommendation: (b), because it keeps the pin and the reproducibility and costs one upload; (a) until then.

### 2. P1's class-consistency check reads a reference's ECs as the reference wrote them

`reconcile._consistent` compares the ECs of a characterized reference (`ref_hit` `qualifiers.ec`) with the class's `ec_prefixes`. T489 stamps `ec_normalised` on those rows but left the check as it was (changing it moves E1 decisions). On the Af293 tree no reference EC is transferred or deleted (436 distinct ECs: 352 active, 83 partial, 1 preliminary), so nothing changes there; for another genome a transferred EC would be compared by its old number. Read `ec_normalised` (and treat a dropped EC as stating none), with an A/B on the Af293 and Rickiella trees.

### 3. CUPP writes ECs with a `0` serial

CUPP's `EC_Full` lists `GH32:2.4.1.0` and `GH...:1.10.3.0` (2 of the 15 distinct ECs of CUPP's 18 Af293 rows). ENZYME holds no such EC, so T489 reports them `unknown` and drops them from `ec_normalised`. Find what CUPP means by the `0` serial in its readme or library (a family-level EC, a placeholder) and decide whether it is a partial EC (`2.4.1.-`) for the consensus of T474.

### 4. The ENZYME hierarchy has no subclass names for `n` serials

`class_name` reads `enzclass.txt`, which lists classes, subclasses and sub-subclasses only. A preliminary EC (`3.5.1.n3`) has the name of its sub-subclass (`In linear amides`) and its own `DE` name; check T476's product names do not take a preliminary EC's name as the IUBMB's (ENZYME says it is "created and used only in ENZYME and UniProtKB/Swiss-Prot").

## Decided

The user (decision 78, 2026-11-04): "Re-pin the current releases ... and then create the files for zenodo". For ENZYME that is: move the pin to the release ExPASy serves today, measure what
it changes, and prepare the two files for the Zenodo record that the user publishes. It settles part 1 as option (b) of the list above, split in two: the archive is prepared here (the
user publishes it), and reading it is card T673 (setup falls back to the record when ExPASy no longer serves the pinned bytes). Parts 2 to 4 were not part of the decision and are untouched.

## Acceptance

- Part 1 decided and, for (b), the fallback URL pinned with the same size and sha256 and tested.
- Part 2: `_consistent` reads the normalised ECs; a test with a transferred reference EC; the Af293 A/B has no gene change.
- Parts 3 and 4: a sentence in `docs/bgc_annotate.md` §25 each.

## Board review (2026-11-04)

Part 1 is now urgent: the pin (release 2026-09-02, `enzyme_db.py`) has one URL and no archive, the failure TCDB already met (T665), so decide it with T665 and use one public archive for both if option (b) is chosen. Parts 2-4 are unchanged (`reconcile._consistent` reads the raw `_ecs()`; CUPP's `0` serial; a preliminary EC's name through `accepted_name`).

## Outcome (part 1, 2026-11-04)

**What ExPASy serves today.** `https://ftp.expasy.org/databases/enzyme/enzyme.dat` is 9,595,340 bytes, sha256 `6e1f553f...2963001`, and `enzclass.txt` is 20,806 bytes, sha256 `a7e77777...8e14782`
(downloaded 2026-11-04 12:54 UTC, `Last-Modified: Wed, 02 Sep 2026 14:00:00 GMT` on both): **byte for byte the files pinned in `enzyme_db.py` on 2026-10-28, and the same as the installation the
main checkout holds** (its manifest, release `2026-09-02`, 8,472 entries). The headers say `Release of 02-Sep-2026` and `Release:     02-Sep-2026`, and the enzyme.expasy.org home page reads "Release of
02-Sep-26 (6980 active entries)" (6,939 active + 41 preliminary). The directory lists `README` (2026-08-25), `enzclass.txt`, `enzuser.txt`, `enzyme.dat`, `enzyme.rdf` (2026-09-02) and `enzyme.get`
(2026-05-27). So ENZYME has had no release for two months and **there is nothing to re-pin**: `RELEASE`, `RELEASE_LABEL`, `ENTRIES` and
`CLASSES` are unchanged, no installation fails its pre-flight (the branch's `check_enzyme_health` on the main checkout's `third_party/enzyme` is ready), `funsuite setup --tools enzyme` is a no-op where the
installation is complete and downloads the same 9.6 MB elsewhere.

**What the release changes: nothing.** The files are identical, so `Nomenclature.from_text` on today's download gives the manifest's counts (6,939 active, 41 preliminary, 1,314 transferred, 178 deleted,
410 classes), no EC changes `ec_status`, `ec_normalised` stays, no gene changes `GeneAnnotation.ec`, `ec_votes` or its P18 product name (N1 reads `accepted_name`), and no cached row is stamped again.
A live `enzyme_db.bootstrap_enzyme()` against ftp.expasy.org into a scratch directory (not `funsuite setup`, nothing in the main checkout) passed both pins and the licence check and was ready in 4.4 s (8,472 entries, 6,939 active, 41 preliminary, 1,314 transferred, 178 deleted, 410 classes); the second call was a no-op, and the installed `enzyme.dat` is `cmp`-equal to the Zenodo copy. Not run: a base-versus-branch re-read of the Af293 tree, which would compare a function of the same bytes with itself.

**The Zenodo folder.** `$SCRATCH/zenodo-pinned-data/enzyme/` (beside T665's `tcdb/`): `enzyme.dat`, `enzclass.txt` exactly as downloaded, `DOWNLOAD_RECORD.tsv` (URL, HTTP status, server `Date` and
`Last-Modified`, bytes, sha256), and a README section (what it is, the snapshot, the two files with their sizes and digests, what FunSuite pins, how it uses it, the licence, the citation). The folder's
`SHA256SUMS` was regenerated: `shasum -a 256 -c SHA256SUMS` passes for all 9 files. Nothing is uploaded. **Licence:** CC BY 4.0, which ExPASy states in the header of `enzyme.dat`, in `README`,
`enzyme.get` and `enzuser.txt` of the download directory and on https://www.expasy.org/resources/enzyme ("Creative Commons Attribution International license", "CC BY 4.0"), all read again on 2026-11-04;
CC BY 4.0 allows redistribution with attribution (no share-alike), so the README carries the attribution (SIB Swiss Institute of Bioinformatics) and the citation `enzuser.txt` asks for (Bairoch 2000).
ExPASy's other three files (`enzyme.rdf`, `enzuser.txt`, `enzyme.get`) are not used by FunSuite and are not in the record.

**Changed.** `enzyme_db.py`'s docstring (the 2026-11-04 check, the Zenodo copy, a step 6 in the refresh procedure: a later release is a new pin and a new record version), `docs/bgc_annotate.md` §25 item 1 and
the sources table, `CLAUDE.md`, `README.md`, `docs/third_party_licenses.md`, `NOTICE`, `CHANGELOG.md`, and card T673 (now covers ENZYME explicitly). `docs/data_dictionary.md` names the release (`2026-09-02`) and
needs no change.

**For the user.** On this Mac and on the Linux host (EBC), `funsuite setup --tools enzyme` (after `conda deactivate && conda activate funsuite-bgc-np`): it keeps a complete installation and otherwise
downloads the two files from ftp.expasy.org. No installation is invalidated by this card.

**Verified.** `ruff check src workflow tests` 0 findings; `pytest -m "not integration"`: 11,211 passed, 2 failed, 222 deselected; the 2 failures (`tests/test_starbase_batch.py`, both Ctrl-C tests) are an artefact of running pytest as a background job, whose SIGINT is ignored: run in the foreground the same two tests pass, run as a background job again they fail (nothing of this card is near them: the code change is a docstring). `tests/test_ec_nomenclature.py` passes. Nothing in `web/` or the workflow changed, so the web and Snakemake gates were not run.

**Still open.** Parts 2 (`reconcile._consistent` reads the raw ECs), 3 (CUPP's `0` serial), 4 (a preliminary EC's name) and the fallback to the record (T673).

## Outcome (parts 2 to 4, 2026-11-07)

**Part 2.** `reconcile._consistent` no longer reads `qualifiers.ec` as written: `_stated_ecs` takes each EC through `ec_consensus.row_checks(row, ("qualifiers.ec",))`, the reader P17 uses, so a transferred EC counts
by its single target, an EC the release dropped (deleted, ambiguous transfer, unknown) states none (nothing to contradict, as a reference with no EC) and a row with no `ec_status` is read as written.
The P1 conflict note names the numbers (`ENZYME release 2026-09-02 follows 2.1.1.4 to 3.1.1.1`). Policies 1.42.0 (version line and the P1 rule text). It is a reading inside reconciliation, which always runs
on the rows of the annotators that finished: no tool runs and no cached chunk is read again. Tests (`tests/test_annotation_reconcile.py::TestP1References`, helper `ref(enzyme=...)`): transferred into the class, transferred out of it,
dropped (three statuses), one surviving EC and an unstamped row; the first three fail on the base. **A/B:** `$SCR/T495/ab_consistent.py` stamps the 6,816 `ref_hit` rows with an EC of the Af293 tree
(`GCF_000002655.1`, read-only) with the installed ENZYME release 2026-09-02 and compares the old and the new `_consistent` for each of the 44 protein classes: 0 differences (no EC changed or dropped: 4,511 partial, 2,890
active, 2 preliminary checks); the same on 40 of the 368 Starship trees of the curated batch: 0. The Rickiella tree is not on this host. **Noticed, split to T736:** `_reaction_class` reads `ec_transferable` as written.

**Part 3.** The readme of CUPP 2023 (`third_party/cupp/readme.md`) describes `EC_Best` / `EC_Full` and "Unk" and says nothing of a `0` serial; the library's `.meta` file is binary. The Af293 CUPP table has four such values
(`GT15:2.4.1.0`, `AA1:1.10.3.0`, `GH18:3.2.1.0`, `GH32:2.4.1.0`) and CAZy lists, for each of the four families, an activity with that EC written `x.y.z.-` (GT15 `2.4.1.-`, AA1 `1.10.3.-`, GH18 `3.2.1.-`, GH32 `2.4.1.-`; www.cazy.org
pages read 2026-11-07), but nothing CUPP says confirms the encoding, so nothing is translated: the values stay `unknown`/dropped (§25 item 6). To translate them is a reading rule for `cupp_group` rows alone.

**Part 4.** `Nomenclature.accepted_name` returns a preliminary entry's own `DE` line; `class_name` returns the sub-subclass name (`In linear amides` for `3.5.1.n3`), which only a partial EC's vote carries. P18's N1 therefore names a
gene with an accepted `3.5.1.n3` `4-deoxy-4-formamido-L-arabinose-phosphoundecaprenol deformylase`, the entry's name as UniProt writes it, under `funsuite:N1_enzyme_name`; no name, inference or summary says IUBMB
(`tests/test_product_name_rungs.py`). Refusing N1 for `n` serials would be a stricter rule the PI may ask for.

**For the user.** Re-run `funsuite bgc-annotate <sample dir>` on a tree annotated before to record `reconciliation_version` 1.42.0 (served from the caches); the offline A/B:
`PYTHONPATH=<worktree>/src python $SCR/T495/ab_consistent.py <worktree> <tree>/bgc_annotate/evidence/reference_homology.tsv`.

## Decided (the user, 2026-11-07, board decision 84)

The user's answers: CUPP's `x.y.z.0` values are left dropped ("leave them dropped"); a preliminary EC keeps naming a gene by its own entry ("leave it");
the ENZYME pin moves to ExPASy's release of 04-Nov-2026 ("Move new files"). The re-pin is card **T751**, built in the same batch as T450's locked
environments, so every host runs `funsuite setup` once for both.
