# T326 · InterProScan: PANTHER's TreeGrafter assigns no subfamily on the host

**Status:** todo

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

(empty until the card is run)
