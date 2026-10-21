# T355 · RiPP route: the precursor hunter does not run, and says nothing, when the RiPP BGC has no antiSMASH region

**Status:** done (part 1: t355-ripp-hunter-says-why-it-did-not-run, this commit; a RiPP BGC the route sends to the hunter without an antiSMASH region now carries a `ripp-hunter` warning with `antismash_region_lookup`'s reason, verified by unit tests, live on the 7 RiPP-routed BGCs of T309's three samples (7 of 7 warned, every other field unchanged) and rendered on the BGC page at 1280/390/320 px, light and dark; not verified: a web job end to end); part 2 awaiting the user's decision (recommendation: (a), keep part 1 only: (b) and (c) give identical calls on all 7, on a random smORF, never on FunBGCeX's precursor; see Outcome)

**Feature:** Chemical Structure (follow-up of T309)

Chemical Structure / RiPP route · effort S (part 1) + a decision (part 2) · depends on: T309 · spec: `docs/chemical_structure.md` §4.7, decision D11 (the RiPP route), the standing rule "never a silent skip"

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and the files listed under **Files**.

## Why this card exists (found while running T309, 2026-10-21, base `origin/main` 5769ba7)

T309 measured the RiPP precursor hunter on the real samples through the real pipeline (`funsuite consolidate`, then
`funsuite chemical-structure --skip-raichu --skip-bgc-map`, scratch trees of T261's sample copies). Every BGC the
structure route sends to the hunter (`A_PARTIAL`, `metadata.ripp_hunter_method` present) is a FunBGCeX `RiPP PP` call
(decision item 28) with **no antiSMASH region**, and the hunter reads only an antiSMASH region GenBank
(`ChemicalStructurePredictor._partial_record` calls `_find_bgc_genbank(bgc, antismash_dir=...)`, which finds a region
through `locate_antismash_region`, else a file named after the BGC, else `metadata["gbk_path"]`, which nothing sets).
So the hunter never ran on any of them:

| sample | RiPP-routed BGCs | hunter ran | why (`antismash_region_lookup`) |
|---|---|---|---|
| NC_007199.1 (demo) | 1 (BGC_002) | 0 | no antiSMASH region overlaps the BGC |
| GCF_000219625.1 | 5 (BGC_009, 024, 026, 029, 048) | 0 | no region overlaps (4); no region file on the scaffold (1) |
| *Rickiella edulis* | 1 (BGC_035) | 0 | no region file on scaffold RICKED_scaf_25 |

Each of the 7 records says `metadata.ripp_hunter_method: not_computed`, `raichu_details: {}` and **no warning**: the
page and the report cannot tell "no region to read" from any other reason, and the route's planned engine silently did
nothing (the standing rule: a missing input is said, never skipped in silence).

## Task card

Files: `src/funsuite_bgc_np/chemical_structure.py` (`_partial_record`), `tests/test_ripp.py` or
`tests/test_chemical_structure.py`, `docs/chemical_structure.md` §4.7 / §4.8.

Do:
1. (Decision-free.) When the route plans the hunter and no GenBank is found, record a `ripp-hunter` warning on the BGC
   that names why, with `antismash_region_lookup`'s own reason (no region overlaps the span, no region file on the
   scaffold), and keep `ripp_hunter_method: not_computed`. Test with a synthetic RiPP BGC and an antiSMASH directory
   without a matching region.
2. (**Decision for the user, do not decide.**) Should the hunter read another GenBank when antiSMASH has no region for
   the BGC? Options: (a) no (part 1 only); (b) the consolidated cluster slice (`consolidated/clusters/<bgc>.gbk`, identity
   qualifiers only since T261/T309): the smORF scan and the precursor regexes would run, but the machinery scan would
   find nothing (no antiSMASH annotation, decision 34), so MSDIN / generic hypotheses only; (c) FunBGCeX's own cluster
   GenBank, if it carries its own (tool-computed) annotation, which must be checked against upstream FunBGCeX 1.0.1's
   writer first. Measure the family calls each option gives on the 7 BGCs above before asking.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
```

Done when: a RiPP-routed BGC whose region cannot be found says why in its warnings (part 1), and the user has answered
part 2 (or chose to keep option a).

## Outcome

Run on 2026-10-21, branch `t355-ripp-hunter-says-why-it-did-not-run`, stacked on T309 (`origin/t309-input-annotations-identity-only-everywhere`, 34ccab7).

### Part 1: done

- `src/funsuite_bgc_np/chemical_structure.py` (`ChemicalStructurePredictor._partial_record`): when the route plans the hunter
  (`plan.ripp`), `--skip-ripp` is not set and `_find_bgc_genbank` finds no GenBank, the record gets one `ripp-hunter`
  warning, `file` `null`, worded `RiPP precursor search not run, no antiSMASH region GenBank to read: <why>`, where `<why>` is
  `antismash_region_lookup`'s own reason (no antiSMASH directory given / no such directory, no region file of the scaffold,
  or no region of the scaffold overlapping the BGC's span, with each file's span and the BGC's antiSMASH evidence). It goes to
  the BGC's `metadata.chemical_structure_warnings` and the report's, once. Nothing else changes: `ripp_hunter_method` stays
  `not_computed`, `raichu_details` `{}`, `metadata.engine` the engine asked for. `--skip-ripp` (the person's choice) records
  no warning.
- `src/funsuite_bgc_np/server/pipeline_runner.py`: the web job's RiPP tool card, when no BGC reached the hunter, now ends with
  the warning count as the completed card already did (`No RiPP BGC with a region GenBank file reached the hunter; 1 warning(s)
  in metadata.chemical_structure_warnings (ripp-hunter 1)`), so the Chemical Structure guide's sentence "the RAIChU and RiPP
  tool cards count them" holds on that card too.
- Tests: `tests/test_ripp.py` (synthetic RiPP BGC routed `A_PARTIAL` by FunBGCeX's `RiPP PP`; an antiSMASH directory whose
  only region of the scaffold lies at 5001-6000, one whose only region is on another scaffold, no directory at all, and
  `--skip-ripp` without a region; in the two region cases the hunter is patched to fail the test if called); `tests/test_pipeline_runner.py` (the
  bypassed RiPP card with and without the warning). With the new branch replaced by `elif False:` 3 of the 4 new
  `test_ripp.py` tests fail (the `--skip-ripp` one is the guard against the opposite mutant).
- Docs: `docs/chemical_structure.md` §4.7 item 4 (what the hunter reads and what a BGC without a region records), §4.8 (a
  new table row, and the "Not recorded" sentence now excepts the RiPP case), §5.5 `--skip-ripp`; `docs/data_dictionary.md`
  (`ChemicalStructureWarning.stage` `ripp-hunter`). No contract change (a new value of an existing string field).

**Live, real data.** `funsuite chemical-structure <tree> --skip-raichu --skip-bgc-map` with this branch's code on copies of
T309's consolidated trees (NC_007199.1, GCF_000219625.1, *Rickiella edulis*; scratch `$SCRATCH/T355/<sample>/cs/`): the 7
RiPP-routed BGCs each carry one `ripp-hunter` warning and the reports' `chemical_structure_warnings_by_stage` read
`{"ripp-hunter": 1}`, `{"ripp-hunter": 5}`, `{"ripp-hunter": 1}` (T309's branch run: `{}`). The reasons are the card's table:
no region overlaps the span (BGC_002 of the demo; BGC_009, 024, 026, 029 of GCF_000219625.1) and no region file of the
scaffold (BGC_048 of GCF_000219625.1, *Rickiella* BGC_035 on `RICKED_scaf_25`). Against T309's branch reports every other
field of all 96 records is equal but `hint_smiles[].svg`, the hint drawing's path, which names the output directory
(`cs/hints/...` against `branch/hints/...`).

**Web.** The BGC page's Chemical Structure tab lists the warning in its "The Chemical Structure step recorded 1 problem"
note (`RiPP precursor search: RiPP precursor search not run, no antiSMASH region GenBank to read: ...`, the same doubled
label the existing read-error message has) and the RiPP card says "The RiPP precursor hunter did not run for this cluster."
Rendered with the branch build (`funsuite view` on the two samples, headless Chrome 154) for the demo BGC_002 and *Rickiella*
BGC_035, light and dark, 1280, 390 and 320 px: the note is there in all 12, and `scrollWidth` equals `clientWidth` in all 12,
the *Rickiella* message's absolute antiSMASH path (about 150 characters without a space) included: it wraps inside the note
at 320 px. No web code changed and nothing was found broken.

### Part 2: measured, for the user's decision

**What each file is.**

- (b) `consolidated/clusters/<bgc>.gbk` is written by `genome_io.export_cluster_genbanks`, which consolidation calls only
  when it runs CoreFinder (`run_and_integrate_corefinder`; a `--skip-corefinder` run has no slice). It is the input
  scaffold's slice over the BGC's span with the input's gene models kept to their identity (`keep_identity_qualifiers`,
  decision 34) and a derived `/translation` where the input had none: no antiSMASH annotation and no tool's.
- (c) FunBGCeX 1.0.1's `all_clusters/<genome>_BGCs/BGC<n>_<scaffold>_<first>_<last>.gbk`, checked in the installed
  `funsuite-funbgcex` env's package: `BGfinder.py` cuts `seq_record[start_pos:end_pos]` from `temp/scaffolds/<scaffold>.gbk`,
  which `SeqHandling.GBK_extractor` wrote from the input GenBank unchanged (`AddLocusTag` only adds a `PROTEINnnnnnn` tag
  to a CDS without one), and adds its own qualifiers to the CDS: `/core` (its core-enzyme class, from `hmmscan` against its
  bundled `core.hmm`), `/repeated_seq` (the repeat its RiPP precursor finder found, with the count), `/Pfam` (`hmmscan`
  against its bundled `fungalSM.hmm`, `AddPfam`), `/homologue` (DIAMOND against FunBGCs), `/hkg_homologue`,
  `/duplicated_protein`, `/human_homologue`, `/target_homologue`. FunSuite stages the input GenBank as it is
  (`funbgcex.stage_genbank_inputs` links it), so the file carries **both** FunBGCeX's computed annotation **and** every
  qualifier of the input (here `/db_xref` in all 7, `/note` in 3): a reader of it would have to keep to FunBGCeX's
  qualifiers (decision 34).

**How it was measured.** A scratch harness (`$SCRATCH/T355/scripts/measure_part2.py`, `ripp_pp_probe.py`; results
`$SCRATCH/T355/part2.json`, `ripp_pp_probe.json`) on this branch's code: (b) the slices made by the real
`export_cluster_genbanks` from the input genomes of `data/genomes/` for the 7 BGCs, (c) FunBGCeX's own file of each BGC
(by its evidence's `BGC<n>`); each is handed to the real `FungalRippPrecursorHunter.hunt`. No product code was changed for
it. In all 7 the consolidated BGC is FunBGCeX's alone and has its span, so (b) and (c) cover the same stretch of the scaffold.

| Sample | BGC | FunBGCeX's precursor (`RiPP PP`), its length and repeat | (a) nothing | (b) cluster slice = (c) FunBGCeX's file |
|---|---|---|---|---|
| NC_007199.1 | BGC_002 | AFUA_6G00690, 213 aa, `DEEPSPTTTCTETETPTPANYGDYGDYGNYGQYGDYGHYKR` x3 | not run, warning | smORF 88 aa; core `GLRTLVDSRLQAKPRRSVYCIMGSL`; Ribosomal Peptide (terminal); machinery none |
| GCF_000219625.1 | BGC_009 | MYCGRDRAFT_107758, 269 aa, `SISPSVESYDGASVEEKR` x10 | not run, warning | smORF 84 aa; `VASCPTSLKLTGTLAGFCMLVDCCG`; Ribosomal Peptide (terminal); none |
| GCF_000219625.1 | BGC_024 | MYCGRDRAFT_93741, 159 aa, `DPEAQRGGIMDYIKR` x6 | not run, warning | smORF 109 aa; `DTDLGMLP`; **Amatoxin/Phallotoxin (MSDIN)** (prolyl); none |
| GCF_000219625.1 | BGC_026 | MYCGRDRAFT_94065, 213 aa, `DAVAKDEAADYINYGEKR` x9 | not run, warning | smORF 60 aa; `NDHSRHDP`; **Amatoxin/Phallotoxin (MSDIN)** (prolyl); none |
| GCF_000219625.1 | BGC_029 | MYCGRDRAFT_94526, 174 aa, `YEGDVEWKDKTKR` x9 | not run, warning | smORF 103 aa; `GKHRRETP`; **Amatoxin/Phallotoxin (MSDIN)** (prolyl); none |
| GCF_000219625.1 | BGC_048 | MYCGRDRAFT_91704, 151 aa, `GEWDYEPTPHYYPPAADSANIPVEKR` x4 | not run, warning | smORF 53 aa; `GVWPPIAVSIQAKHCSCDICAGWRI`; Ribosomal Peptide (terminal); none |
| *Rickiella edulis* | BGC_035 | RICKED_004198, 265 aa, `SVVDADSVWDHGKR` x4 | not run, warning | smORF 68 aa; `CFCGVWEGNSAFAVVPDVVRVDCAC`; Ribosomal Peptide (terminal); none |

Findings:

1. **(b) and (c) give the same answer in all 7** (same machinery, candidate count, top candidate, core, family and
   cleavage): the hunter reads antiSMASH's qualifiers only (T309), which neither file has, and FunBGCeX's own qualifiers are
   not among them.
2. **The machinery scan finds nothing in all 7** under (b) and (c).
3. **The top candidate is never FunBGCeX's precursor, and FunBGCeX's precursor is not a candidate at all**: the 7
   `RiPP PP` proteins are 151 to 269 aa, above the hunter's 140 aa ceiling, so the hunter ranks only six-frame smORFs
   (53 to 109 aa) of the slice. Its core and family calls are then on an ORF nothing else points at; 3 of 7 (all in
   *Zymoseptoria tritici*) would be labelled "Amatoxin/Phallotoxin (MSDIN)" because the smORF starts with `MSD`, a family
   known from agaric basidiomycetes (*Amanita*, *Galerina*, *Lepiota*), not from this ascomycete.
4. FunBGCeX's own file has, in all 7, a neighbour with its `/Pfam` `UstYa` (DUF3328) and a `/homologue` "DUF3328 protein"
   of FunBGCs, the dikaritin hallmark. Only as a counterfactual that needs code changes (reading FunBGCeX's `/Pfam` and
   taking its `RiPP PP` protein as the precursor): the real `predict_core_peptide` on the `RiPP PP` protein with machinery
   `DUF3328` calls "Dikaritin (Ustiloxin-like)" in 6 of 7 (cores `YGDYGHY`, `SQLAEE`, `GGIMEYI`, `ATLFQP`, `YEGDVEW`,
   `DAVWNHG`; BGC_048 stays "Ribosomal Peptide"), and those cores are not FunBGCeX's repeat units.

**Recommendation: (a), keep part 1 only.** Options (b) and (c) are the same here and would put on the page, for every one
of the 7, a family and core called on a random smORF, three of them an amatoxin family in an ascomycete, while the
precursor FunBGCeX found is left out. If the user wants these BGCs to show precursor evidence, the measured candidate is
FunBGCeX's own call, which FunSuite already reads in Step 1: the `RiPP PP` protein, its repeat and repeat count, and its
UstYa/DUF3328 neighbour, as upstream values (`upstream:FunBGCeX@1.0.1`), not a hunter run. That would be a new option
(d) and its own card; it is not started here.

### Verify

- `python -m pytest -m "not integration" -q` (root env, `PYTHONPATH=$WT/src`): 5047 passed, 1 failed, 80 deselected, 568
  subtests passed. The failure, `test_pipeline_runner.py::test_a_cancel_while_both_run_lets_both_finish_and_starts_nothing_after_them`,
  is a thread-timing race with nothing of this card in its path (another agent's 5 GB DeepLoc job was running): it passed
  3 of 3 alone, and `test_pipeline_runner.py` + `test_ripp.py` + `test_chemical_structure.py` passed 366 of 366 twice.
- `ruff check src workflow tests`: All checks passed.
- `npm --prefix web ci && npm --prefix web test && npm --prefix web run build`: 1068 passed, 0 failed, 18 skipped; build
  passed (no web file changed; run for the render).
- No workflow file changed (no snakefmt / Snakemake dry run needed).

Not verified: a web job end to end (the RiPP tool card's new text is checked by the unit test only); the RiPP card under
a Snakemake run (the rule runs the same `funsuite chemical-structure`).
