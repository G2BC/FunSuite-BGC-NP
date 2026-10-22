# T344 · Annotation: P450 subfamilies on a real run once TreeGrafter assigns them

**Status:** done (t344-p450-panther-subfamilies, <this commit>; all six P450s of NC_007199.1 get a PANTHER subfamily and no gene's role, level or class changes: PANTHER alone with the installed fixed TreeGrafter script on the 177 BGC proteins (649 s, `assigned`, 142 of 149 matches with a subfamily), then the product's own `funsuite bgc-annotate` twice with the one InterProScan chunk spliced (control with the release's PANTHER matches, fixed with the real ones): 6 `cyp_clade` rows family to subfamily, 73 genes' summaries count PANTHER GO terms, nothing else; unit tier and ruff green; not verified: a full 21-member InterProScan rerun of the tree (about 1 h, kept small on request: the other members' output is the kept chunk's), the main checkout's own install (still the release's script until the user runs `funsuite setup --tools interproscan`), Podman/Apptainer)

**Decision made (2026-10-21, decision 42):** T343 is decided, option B (upstream's fixed `treegrafter.py` installed at setup); T343 has since been carried out (merged, `a4664e35`) and this card ran on it.

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T343 (its decision carried out: an InterProScan release with the TreeGrafter fix
re-pinned, or upstream's fixed script installed at setup), T278 (stacked below) · decisions 32, 38, 41

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §12.5 (*panther_subfamilies*)
and §22 (the P450 annotator), and `docs/bgc_mining.md` §2.1.2 (*PANTHER subfamilies*).

## Why this card exists

T278 built the P450 annotator `p450`. Its `cyp_clade` rows carry each P450's PANTHER match as InterProScan wrote it: the
subfamily (`model-ac` `PTHR<n>:SF<n>` of the match's own family, with `graftPoint` and `ancestralNode`) when TreeGrafter
assigned one, else the family, saying why (`subfamily_reason`); a subfamily is never inferred from a family. InterProScan
6.0.3.0 assigns no subfamily on any host (card T326: upstream's `bin/treegrafter.py`), so on Af293 chromosome 6 all six P450
rows are families (`none_placed`). The subfamily path is written and tested (on the PANTHER matches of T326's real run with
upstream's fixed script: `PTHR24287:SF5`, `PTHR46206:SF10`, `PTHR24305:SF162`, `PTHR46206:SF6`, fixture
`tests/fixtures/annotation/p450/panther_treegrafter_fixed.json`), but no product run has given one yet. Nothing in the code
waits for this card; it measures what changes once T343 is carried out.

## Task

1. Check T343 is in the stack below and that `funsuite setup --check-only` reports InterProScan ready with no TreeGrafter
   note (`interproscan.TREEGRAFTER_DEFECT_SHA256` no longer matches the installed script).
2. Run `funsuite bgc-annotate` with the default annotators on a copy of a tree of NC_007199.1 whose other annotators are
   cached (InterProScan runs again on the 177 BGC proteins: the new release or script changes `interproscan_ingest`'s cache
   key; about 59 min of tasks on the author's host). Record `metadata.annotator_summaries.interproscan_ingest.panther_subfamilies`
   (status `assigned`), and `p450`'s `panther` summary: the subfamily of each of the six P450s, `rows_by_rank`, and the
   `cyp_clade` rows against T326's four placements.
3. Note any P450 TreeGrafter still does not place (a family row with `subfamily_reason` "placed at a node with no subfamily"
   or "did not place"), and whether PANTHER's subfamily GO terms (`go_term` rows of `interproscan_ingest`, `db_name` `PANTHER`)
   appear for them.
4. Update `docs/bgc_annotate.md` §22.2 and §22.11 (the measured subfamilies), and §9's P450 row.

## Files

`docs/bgc_annotate.md` (and, only if a subfamily shows a case the rows do not handle, `src/funsuite_bgc_np/bgc_annotate/p450.py`
and `tests/test_annotation_p450.py`).

## Verify

```bash
python -m pytest tests/test_annotation_p450.py -q -m "not integration"
funsuite setup --check-only --tools interproscan,mmseqs2
funsuite bgc-annotate <copy of results/NC_007199.1> --cpus 10
```

## Outcome

**Step 1 of the Task.** T343 is in the stack (`a4664e35`, merged in `origin/main` `03395c26`). `funsuite setup --check-only --tools
interproscan,mmseqs2` with this branch's code: on the main checkout's install (`third_party/interproscan-6.0.3.0`, script sha256
`bf30c68a…`, the release's) it exits 1, `interproscan: NOT ready`, the TreeGrafter message first, as T343 said it would until the
user runs `funsuite setup --tools interproscan`; on T343's scratch copy of that install (`pipeline/` copied with the fixed
script, sha256 `660ae901…`, `data/` linked to the real data) it exits 0, `interproscan: ready` (only the Phobius note) with no
TreeGrafter note, `mmseqs2: ready`. Nothing was written into the main checkout's `third_party/`.

**What was run (and what was not).** A full `funsuite bgc-annotate` with every InterProScan member is about an hour of tasks
(item 8 of `docs/bgc_annotate.md` §12); the orchestrator asked to keep live InterProScan runs small, so:
1. **Real, small:** PANTHER alone, the one member whose output T343 changes, through `run_interproscan_on_proteins` of this
   branch (`-profile docker`, `--cpus 6`, Docker Desktop 29.7.2, amd64 emulation) on the 177 proteins of T316's chunk, on the scratch
   install: exit 0, 649 s wall (`SEARCH_PANTHER` 492 s, `RUN_TREEGRAFTER` 90 s). `results.panther`: `assigned`, 149 matches on 149
   sequences, 143 placed, **142 with a subfamily, 140 distinct**, `known_cause` null, `treegrafter_script_commit` `3c7942b…`.
2. **The product's command on two clones of T395's NC_007199.1 tree** (`funsuite bgc-annotate <tree>/results/NC_007199.1 --cpus 4`,
   the twelve default annotators, no network, this branch's code): a verification-only wrapper
   (`$SCRATCH/T344/branch_main.py`, not committed) serves the one InterProScan chunk from the tree's kept chunk (T316's, 21 members):
   the **control** as it is (the release's script's PANTHER matches), the **fixed** run with its 149 PANTHER matches replaced by
   the run of item 1 (same proteome sha256 checked). `smips.pl`, every ingest reading, `p450`, `catalytic_integrity`, the
   reconciliation and the exports ran for real in both; control against fixed differs by T343 alone. The premise holds on the
   PANTHER matches: the 149 are the same in the two runs (accession, E-value, score, location coordinates); TreeGrafter adds
   `model-ac`, `ancestralNode`, `graftPoint` to 143, `goXRefs` to 73, and turns `representative` on for one location of ten matches
   (no P450). A third run from the fixed tree read every cache and wrote the same bytes (29 files identical).

**The six P450s (all placed; the first four equal T326's and T343's, the last two are new).** AFUA_6G08460 `PTHR24287:SF5` (AN49);
AFUA_6G09730 GliF `PTHR46206:SF6` (AN7); AFUA_6G09760 `PTHR24305:SF162` (AN157); AFUA_6G13940 Pyr3 `PTHR46206:SF10` (AN52);
**AFUA_6G09670 GliC `PTHR24303:SF31`** (AN0, "HEME-BINDING MONOOXYGENASE FAMILY", E 1.1e-38); **AFUA_6G13945 Pyr9
`PTHR46206:SF3`** (AN48). `p450`'s `panther`: `rows_by_rank` `{family: 0, subfamily: 6}`, `genes_by_subfamily` six of one gene each,
status `assigned`; the candidate table's six lines `assigned`; no `subfamily_reason`. `interproscan_ingest.panther_subfamilies`:
`assigned`, the numbers above, and the `none_placed` note of the control is gone.

**Not placed, and GO terms (item 3 of the Task).** No P450 is left at a family. The seven matches without a subfamily are on
non-P450 genes: six TreeGrafter did not place (AFUA_6G00510, AFUA_6G06720, AFUA_6G06740, AFUA_6G08490, AFUA_6G09740,
AFUA_6G12150) and AFUA_6G03430, placed at node `AN0` with no subfamily (GliC is at `AN0` too, with one: `model-ac` tells, not the
node). PANTHER's GO terms: 73 matches carry them, 223 `go_term` rows of `db_name` `PANTHER` (157 distinct terms) on 73 genes;
**none of the six P450s' matches has one**.

**What changed, control to fixed.** Of 29 evidence, table and export files 16 are byte-identical, 13 differ
(`interproscan_ingest.tsv` +223 `go_term` rows and the subfamily qualifiers of 143 `domain` rows; `p450.tsv`: the six `cyp_clade`
rows; `p450.candidates.tsv`; the gene table, GFF3 and eight of nine BGC GenBank files). Of the 177 genes **role, level, protein
class, integrity, flags, conflicts and tools are identical for all of them, and so are every BGC record and
`metadata.reconciliation`**. 79 gene records differ: the six P450s (`subclass` family to subfamily, "Class: cytochrome P450
(PTHR24287:SF5)" in the summary; their 140-support-item counts unchanged, so P14's `split(":")` still merges the `cyp_clade` row with the
`domain` row) and 73 genes whose summary counts more support items because of the PANTHER GO terms.

**The code needed no change** (`p450.clade_rows` handled every real case: a subfamily, a family-only match, `AN0`); its docstring
no longer says T344 will measure. **Tests:** `tests/fixtures/annotation/p450/panther_treegrafter_fixed.json` rewritten alone from
the new run (`trim_p450_fixture.py`, whose other outputs `interproscan/*` it reproduced byte for byte; `rows.json` was left as
it was: the tree's cached rows have moved on) so it holds the six P450s (and the two non-P450 proteins of `KEEP`);
`tests/test_annotation_p450.py` pins the six subfamilies with node and graft point, the mixed case (one P450 left at the release's
family beside five placed) and the runner's `rows_by_rank` / `genes_by_subfamily` / candidate table; a mutant (`placed = False`) is
caught. **Docs:** `docs/bgc_annotate.md` §9, §12, §22.2, §22.10, §22.11, `docs/bgc_mining.md` §2.1.2, `docs/data_dictionary.md`
(`subclass`), the fixture README.

**Follow-up found, not done:** the same GO term from InterPro and from PANTHER on one gene (60 pairs on 42 genes) is two P14 support
items, because P14 merges a GO term only across annotators: card **T400** (todo, text only: no role or level reads the count).
Also: until the user runs `funsuite setup --tools interproscan` on the main checkout, its pre-flight refuses every BGC Annotate run
(T343); the first run after it runs InterProScan once more on the 177 proteins with every member (about 59 min of tasks, plus the
90 s TreeGrafter step measured here).
