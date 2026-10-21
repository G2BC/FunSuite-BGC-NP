# T355 · RiPP route: the precursor hunter does not run, and says nothing, when the RiPP BGC has no antiSMASH region

**Status:** todo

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

(empty until the card is run)
