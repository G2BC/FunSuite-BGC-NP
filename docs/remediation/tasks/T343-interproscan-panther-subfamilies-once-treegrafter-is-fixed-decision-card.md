# T343 · InterProScan: PANTHER subfamilies once TreeGrafter is fixed (decision card)

**Status:** todo (decided 2026-10-21, decision 42: option B, install upstream's fixed `treegrafter.py` at setup)

**Feature:** BGC Annotate (Step 2): the InterProScan run

BGC Annotate (Step 2) · effort S (option A, when the release exists) or S-M (option B) · depends on: T326 (stacked below) · decisions 32, 39, 41 · blocks: the subfamily part of T278 (P450 clades)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_mining.md` §2.1.2 (*PANTHER subfamilies*), `docs/bgc_annotate.md` §12 and the files listed under **Files**.

## Decided (the user, 2026-10-21, decision 42)

- Option B (the card recommended A): `bootstrap_interproscan` replaces the clone's `bin/treegrafter.py` with the file of
  upstream commit `3c7942bd927886987d52f1dec06bf46a03521366` (downloaded at setup, pinned by sha256
  `660ae901220d8430deec3830175960af2743276f88344bc2ccf5ab6a06fb2e1a`, Apache-2.0), the pre-flight refuses any other script, the
  run records it, and the script's sha256 enters BGC Annotate's cache key (`interproscan_ingest.describe`), so every tree runs
  InterProScan once more on every BGC protein. Changing a file of a pinned upstream release with an unreleased commit needed the
  user's go: this answer is it. Steps 1 (B), 2 and 3 of the Task apply; T344 then measures the P450 subfamilies.

## Why this card exists

Card T326 found why no InterProScan run gives a PANTHER subfamily: InterProScan 6.0.3.0's own `pipeline/bin/treegrafter.py`
(the same file, sha256 `bf30c68aa8782d427a827b73838452f896905136b0dd3f5db61e5bc988dbefe6`, in every release since 6.0.1) pads
each query to the summed length of every sequence of the family's reference alignment (`Tree_MSF/<family>.AN.fasta`) instead of
the alignment's width, so EPA-ng refuses every query and the `RUN_TREEGRAFTER` task still ends with exit status 0. Every one of
the 15,683 families of `panther-19.0` has at least two sequences, so no PANTHER match of any protein is ever placed, on any host.
Upstream fixed the script (commit `3c7942bd927886987d52f1dec06bf46a03521366` of ebi-pf-team/interproscan6, "Fix panther alignment
width", 2026-09-28, one file) on its branch `fix-panther-align`, pull request #360, which upstream holds for the PANTHER 20.0
release: no release carries it. T326 measured on the author's host that the fixed file, put in a scratch copy of the pipeline and
run on the same installed data and image (`-profile docker`, amd64 emulation), places all four Af293 P450s tried
(PTHR24287:SF5, PTHR46206:SF10, PTHR24305:SF162, PTHR46206:SF6).

Since T326 FunSuite says it plainly (the `interproscan` health note, `results.panther` of every run, BGC Annotate's
`panther_subfamilies` and a note) and T278 groups P450s by PANTHER family. This card decides how subfamilies come back.

## Decision needed

- **A. Wait for upstream (recommended while upstream is active).** When a release carries the fix (presumably with PANTHER 20.0),
  re-pin it as T255 did (release, commit, data archives with their md5, image digests), check that
  `interproscan.TREEGRAFTER_DEFECT_SHA256` no longer matches its script (the health note then goes away by itself) and that a run
  of the four P450s above gives `results.panther.status` `assigned`. Cost: a new release changes BGC Annotate's cache key, so every
  tree runs InterProScan once more on every BGC protein (about 59 min of tasks on Af293 chromosome 6's 177 BGC proteins on this
  host), and the PANTHER 20.0 data archive downloads at setup.
- **B. Install upstream's fixed script at setup.** `bootstrap_interproscan` replaces the clone's `bin/treegrafter.py` with the
  file of commit `3c7942b` (downloaded at setup, pinned by sha256 `660ae901220d8430deec3830175960af2743276f88344bc2ccf5ab6a06fb2e1a`,
  Apache-2.0 like the rest of the pipeline), the pre-flight refuses any other script, and the run records it. This changes a file
  of the pinned release with an unreleased upstream commit, which the board has not done before: it needs the user's go. Cost: the
  script's sha256 must enter BGC Annotate's cache key (`interproscan_ingest.describe`), so every tree runs InterProScan once more
  on every BGC protein (about 59 min of tasks on those 177 proteins here, PANTHER 6 min of them).
- Not an option: InterProScan's precalculated-match lookup (it would give subfamilies for known sequences) contacts EBI at run
  time, which the Mandatory Rule forbids (`--no-matches-api` stays).

## Task (after the decision)

1. A: re-pin when the release exists; B: the setup step, the pre-flight check, the cache-key entry and their tests.
2. Run PANTHER on the four Af293 P450s above with `-profile docker` and record `results.panther`.
3. Update `docs/bgc_mining.md` §2.1.2, `docs/bgc_annotate.md` §9 and §12, and tell T278 that subfamilies exist.

## Files

`src/funsuite_bgc_np/interproscan.py`, `src/funsuite_bgc_np/bgc_annotate/interproscan_ingest.py` (B: the cache key),
`tests/test_interproscan.py`, `tests/test_annotation_interproscan.py`, `docs/bgc_mining.md`, `docs/bgc_annotate.md`.

## Outcome

(empty until the card is run)
