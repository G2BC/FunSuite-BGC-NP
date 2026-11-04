# T495 · The ENZYME pin outlives ExPASy's release, and three EC follow-ups of T489

**Status:** todo (split off T489 on 2026-10-28; part 1 needs a decision of the user, parts 2 to 4 are decidable apart)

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

## Acceptance

- Part 1 decided and, for (b), the fallback URL pinned with the same size and sha256 and tested.
- Part 2: `_consistent` reads the normalised ECs; a test with a transferred reference EC; the Af293 A/B has no gene change.
- Parts 3 and 4: a sentence in `docs/bgc_annotate.md` §25 each.

## Board review (2026-11-04)

Part 1 is now urgent: the pin (release 2026-09-02, `enzyme_db.py`) has one URL and no archive, the failure TCDB already met (T665), so decide it with T665 and use one public archive for both if option (b) is chosen. Parts 2-4 are unchanged (`reconcile._consistent` reads the raw `_ecs()`; CUPP's `0` serial; a preliminary EC's name through `accepted_name`).
