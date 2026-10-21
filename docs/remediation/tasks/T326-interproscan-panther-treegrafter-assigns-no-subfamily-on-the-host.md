# T326 · InterProScan: PANTHER's TreeGrafter assigns no subfamily on the host

**Status:** done (t326-panther-treegrafter-subfamilies, <this commit>; cause found and proved: upstream's `bin/treegrafter.py` of 6.0.1-6.0.3.0, not FunSuite's install, the data or the emulation (reproduced with `-profile docker` on 4 P450s, and upstream's unreleased fix places 4/4 on the same data and image); FunSuite now says it in the `interproscan` health, every run's `results.panther` and progress, and BGC Annotate's `panther_subfamilies` and note, with no row or cache-key change (A/B replay of T274's tree: byte-identical tables, 0 chunks run); ruff 0, unit tier 4878 passed, the new integration test passed against the real install; not verified: Podman/Apptainer routes, a native linux/amd64 host; upstream comment drafted, not posted; follow-up decision card T343)

**Feature:** Step 1: one run per tool

Step 1: one run per tool · effort S-M · depends on: T256 (stacked below) · decisions 32, 39 · blocks: T278 (P450 clades from PANTHER subfamilies)

**Order.** Before T278.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_mining.md` section 2.1.2 and the files listed under **Files**.

## Why this card exists

InterProScan 6.0.3.0 assigns a PANTHER **subfamily** with TreeGrafter (`modules/panther/main.nf` of the release:
`PREPARE_TREEGRAFTER`, then `RUN_TREEGRAFTER`, `treegrafter.py --threads N panther.json Tree_MSF > epang.tsv` in
`interpro/panther:1.0`, then `PARSE_PANTHER`); the JSON then writes the subfamily as the match's `model-ac`
(`PTHR11014:SF63`) with `proteinClass`, `graftPoint` and `ancestralNode` (`ProcessOutputJSON.groovy`). Spec §9 and card
T278 group P450s by those subfamilies.

T268 found that the run T256 measured on Af293 chromosome 6 (NC_007199.1, every member, `-profile docker`, Docker Desktop on
macOS/arm64 with the linux/amd64 images under emulation) holds **no subfamily**: all 1,065 PANTHER matches have the family as
`model-ac` and null `graftPoint` / `ancestralNode` / `proteinClass`. The three `RUN_TREEGRAFTER` tasks ended with exit status
0 and an **empty `epang.tsv`**; the task's `epa_info.log` (EPA-ng v0.3.8) ends with

```
ERR  The reference and query alignment files do not seem to have the same alignment width! (431 vs. 85769). Are the query sequences not aligned?
```

so TreeGrafter's placement failed and the pipeline went on without it. The 37-protein product runs of T256 show the same.
The task directories are in the T256 measurement's Nextflow work directory on the author's host (scratch, not tracked).

## Task

1. Reproduce on a small input (a few P450 proteins), with `-profile docker`; read `treegrafter.py` in `interpro/panther:1.0`
   and the `Tree_MSF` layout of the `panther-19.0` data archive `funsuite setup` installed; find whether the cause is the
   data (a `Tree_MSF` file of another PANTHER release, or an unpacking problem of `bootstrap_interproscan`), the image under
   emulation, or upstream.
2. If it is FunSuite's install, fix it in `setup_tools` / `interproscan.bootstrap_interproscan` (downloads only at setup) and
   make the pre-flight or the run record say when TreeGrafter assigned nothing; if it is upstream's, report it to
   ebi-pf-team/interproscan6 (the maintainer sends it) and record it in `docs/bgc_mining.md` 2.1.2 and spec §9.
3. Say what T278 can use meanwhile (PANTHER families only).

## Files

`src/funsuite_bgc_np/interproscan.py`, `docs/bgc_mining.md` (2.1.2), `docs/bgc_annotate.md` (§9, §12), a test in
`tests/test_interproscan.py` if a check is added.

## Outcome

**Cause: upstream's script, on every host.** Not FunSuite's install, not the data archive, not the amd64 emulation.
InterProScan 6.0.3.0's `pipeline/bin/treegrafter.py` (lines 45-49) computes the "expected length of the sequence" as the sum of
every non-header line of `Tree_MSF/<family>.AN.fasta`, which is the family's whole reference alignment, and pads the query to
that length; EPA-ng then refuses it and `treegrafter.py`, which sends EPA-ng's output to `/dev/null`, prints nothing, so the
task ends with exit status 0 and an empty `epang.tsv`. Evidence (2026-10-21, the author's host, Docker Desktop 29.7.2, the
`linux/amd64` image under emulation, the installed `third_party/interproscan-6.0.3.0`, read through `FUNSUITE_INTERPROSCAN_DIR`):

- **Reproduced** on four Af293 P450s (AFUA_6G08460, AFUA_6G09730, AFUA_6G09760, AFUA_6G13940), `-profile docker`,
  `--applications PANTHER`, `--cpus 2` (command built by the worktree's `build_interproscan_command`, the task directories kept;
  4.7 min wall): `RUN_TREEGRAFTER` COMPLETED, exit 0, 0.7 s, `epang.tsv` 0 bytes, `epa_info.log` (EPA-ng v0.3.8): `ERR  The
  reference and query alignment files do not seem to have the same alignment width! (493 vs. 206074). Are the query sequences not
  aligned?`. PTHR24305's alignment has 418 sequences of width 493: 418 × 493 = 206,074 (T268's "431 vs. 85769" is 199 × 431).
  The JSON: 4 PANTHER matches, `model-ac` = the family, `ancestralNode` null.
- **The data.** `panther-19.0.tar.gz` is the pinned archive (md5 `f82b9d3c…`, sha256 recorded by setup, 78,416 files,
  4.87 GB unpacked); `Tree_MSF/` has 62,732 files, `.AN.fasta`, `.bifurcate.newick`, `.newick` and `.tree` for each of the
  15,683 families; every `.AN.fasta` is a rectangular alignment (one width per family) of 2 to 3,226 sequences (scan of all
  15,683, 893 MB). No family has one sequence, so the script's sum exceeds the width for every family: nothing can be placed.
- **The image under emulation.** The same run from a scratch copy of the pipeline with upstream's fixed script (commit
  `3c7942bd92` "Fix panther alignment width", 2026-09-28, branch `fix-panther-align`, one file: it reads the first sequence's
  width) on the same data and image: `PREPARE_TREEGRAFTER`'s `panther.json` byte-identical to the base run's, `RUN_TREEGRAFTER`
  1.1 s, `epang.tsv` 4 lines, and the JSON's 4 matches `PTHR24287:SF5`, `PTHR46206:SF10`, `PTHR24305:SF162`, `PTHR46206:SF6`,
  each with `ancestralNode` (AN49, AN52, AN157, AN7) and `graftPoint`.
- **Upstream.** The script came with commit `fb37a01a7c` ("Consolidate PANTHER", 2026-04-10); the file is the same (sha256
  `bf30c68aa8782d427a827b73838452f896905136b0dd3f5db61e5bc988dbefe6`) at tags 6.0.1, 6.0.2, 6.0.2.1, 6.0.2.2 and 6.0.3.0 and on
  `main` (6.0.0 ran TreeGrafter another way); the user's old `third_party/interproscan-6.0.2.2` holds the same file. The fix is
  pull request #360 "Fix panther align" (open since 2026-10-02, Jira IBU-12622), held by upstream for the PANTHER 20.0 release.

**What changed (no patch of upstream).**
- `interproscan.py`: `TREEGRAFTER_SCRIPT`, `TREEGRAFTER_DEFECT_SHA256`, `TREEGRAFTER_DEFECT` (the diagnosis),
  `treegrafter_script_sha256`, `treegrafter_defect_note` (the `interproscan` health note of `funsuite setup --check-only`, keyed on
  the installed script's sha256, never a failure), `PantherSubfamilies` (counts, `status`, `statement`, `known_cause`),
  `panther_subfamilies`, `panther_ran`; `run_interproscan_on_proteins` records `tool_version.treegrafter_script_sha256` and
  `results.panther` (one more stream of the run's JSON; an unreadable JSON after exit 0 now fails the run loudly), and says it in
  its progress when no match was placed.
- `bgc_annotate/interproscan_ingest.py`: `assemble_run` counts the PANTHER matches of the scope's results
  (`results.panther` of `bgc_annotate/interproscan/`), the summary repeats it (`panther_subfamilies`) and `finish` writes the
  statement (with the cause when the chunk's record names the known script) as a note. **No row changed and the cache key is
  T325's/T329's** (`INGEST_VERSION` stays 3): no tree runs InterProScan again for this card (cost 0); a chunk made before T326 is
  served and counted from its results, its `known_cause` null (its record names no script).
- Tests: 4 unit tests in `tests/test_interproscan.py` (the counts and statuses, the diagnosis text, the health note, the run's
  record and progress with a stand-in JSON, the loud failure on an unreadable JSON) and one `integration` test (the installed
  script is the one the constant names, and sums every line); 5 in `tests/test_annotation_interproscan.py` (the fixture, a real
  6.0.3.0 run, placed none of its 4 PANTHER matches and says so; the known script named as the cause; an assigned subfamily
  counted with no note and its qualifiers kept; a cached re-run says the same; a chunk recorded before T326 is served); three
  existing tests now expect the fixture's PANTHER note. Docs: `docs/bgc_mining.md` §2.1.2 (*PANTHER subfamilies*, Record,
  Pre-flight), `docs/bgc_annotate.md` §9 (P450 row), §12.5, §12.6, §12.8, `docs/data_dictionary.md` §0d and the summary row,
  `README.md` (the `interproscan` setup bullet).

**Live checks (worktree code).** `funsuite setup --check-only --tools interproscan`: ready, with the PANTHER note under
Phobius's. The four P450s through the worktree's `run_interproscan_on_proteins` (PANTHER only, `-profile docker`, the real
install): exit status 0 in 292 s, `tool_version.treegrafter_script_sha256` `bf30c68a…` (the release's script),
`results.panther` 4 matches on 4 sequences, 0 placed, `none_placed`, `known_cause` the diagnosis, and the progress line
"PANTHER: TreeGrafter placed none of the 4 PANTHER match(es) ... (card T326)". A/B replay of BGC Annotate on two copies of T274's tree of Af293 chromosome 6 (the ten annotators
of T274's cached run, base = `60b49f0` exported, branch = this card): the same cache keys for all ten, 0 chunks run, every
evidence table, derived table and cache file byte-identical; `bgc_annotate.json` differs only in `created_at`, wall times, the
added `panther_subfamilies` (149 matches on 149 sequences, 0 placed, `none_placed`) and its note; the assembled run record
only in `results.panther`. 5.2 s (branch) against 7.0 s (base).

**What T278 can use meanwhile.** PANTHER **families** only: the `domain` rows of PANTHER (`feature_id` `PTHR24305`,
`PTHR24287`, `PTHR46206` ... with the family's `signature_name`) beside Pfam's PF00067 and the other members, and the
`reference_homology` / `eggnog_mapper` rows for the housekeeping CYP51/ERG11 and CYP61/ERG5. It must read
`metadata.annotator_summaries.interproscan_ingest.panther_subfamilies.status` (or a `domain` row's `subfamily` qualifier) and
group by family, saying "no PANTHER subfamily: TreeGrafter assigned none" when the status is not `assigned`, never inferring a
clade from a family. How subfamilies come back is follow-up card **T343** (decision needed: wait for an upstream release with
the fix, or install upstream's fixed script at setup).

**Upstream report (for the maintainer to post as a comment on ebi-pf-team/interproscan6 pull request #360; not posted):**

> **TreeGrafter assigns no PANTHER subfamily in 6.0.1 to 6.0.3.0: could #360's `treegrafter.py` fix ship before PANTHER 20.0?**
>
> With InterProScan 6.0.3.0 (`-profile docker`, `interpro/panther:1.0` `sha256:a486b8bc…`, `panther-19.0` from the FTP,
> `--applications PANTHER --no-matches-api`), no PANTHER match gets a subfamily: `RUN_TREEGRAFTER` exits 0 with an empty
> `epang.tsv`, and the JSON reports the family as `model-ac` with `ancestralNode` / `graftPoint` null. The task's
> `epa_info.log` ends with:
>
> `ERR  The reference and query alignment files do not seem to have the same alignment width! (493 vs. 206074). Are the query sequences not aligned?`
>
> `bin/treegrafter.py` (lines 45-49) takes the expected query length as the sum of every non-header line of
> `Tree_MSF/<family>.AN.fasta`, i.e. width × number of sequences (PTHR24305: 418 × 493 = 206,074), and EPA-ng refuses the
> padded query. Since `run_epang` discards EPA-ng's output and a failed placement prints nothing, the task succeeds silently.
> Every family of `panther-19.0` has at least two sequences, so no match can be placed. The file is identical
> (sha256 `bf30c68a…`) in 6.0.1, 6.0.2, 6.0.2.1, 6.0.2.2 and 6.0.3.0 (it came with fb37a01, "Consolidate PANTHER").
>
> Replacing only `bin/treegrafter.py` with the one of 3c7942b (`get_alignment_width`) places our four *Aspergillus fumigatus*
> Af293 P450s (PTHR24287:SF5, PTHR46206:SF10, PTHR24305:SF162, PTHR46206:SF6) on the same data and image. As the fix does not
> depend on the PANTHER 20.0 data, could it be released on its own (a 6.0.3.x)? It might also help to make `RUN_TREEGRAFTER`
> warn or fail when EPA-ng fails for every query, so an empty `epang.tsv` cannot pass unnoticed again.
