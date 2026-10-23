# T442 · antiSMASH region GenBanks: one shared parser for the fuzzy `Orig. start` / `Orig. end`

**Status:** done (branch `t442-antismash-fuzzy-orig-coordinates`, this commit; pytest 5681 passed, ruff 0; 43 Af293 region files: 16 changed, 0 raised; Chemical Structure re-run + `structure_routes.tsv` diff left for the merge round)

**Feature:** BGC Mining

## Why (audit C01)

antiSMASH writes the region's Biopython location into the `Orig. start` / `Orig. end` of a region GenBank, with fuzzy markers (`Orig. start :: <2273972` in `NC_007199.1.region004`). `chemical_structure._antismash_orig_bounds` did `int(...)` on the raw text, so the value raised, was swallowed and the file was read as having no origin: its domains, CDS and region span were file-relative (origin 0). 16 of the 43 region files of the Af293 run were read that way, which feeds the region selection by overlap, the A-domain coordinates and the routing evidence (`routing_evidence.read_region_evidence`). Only the consolidation parser stripped the markers.

## Outcome

- New `src/funsuite_bgc_np/antismash_region_comment.py`: `read_region_bounds(record, source)` returns `RegionBounds(start, end, start_fuzzy, end_fuzzy)` (`.span` is the 1-based inclusive span) or `None` when the record has neither key; `parse_orig_coordinate` accepts digits after one optional `<` / `>`.
- A comment that is there and cannot be read (another text, an empty value, only one of the two keys) raises `AntismashRegionCommentError` (a `ValueError`) naming the file; nothing falls back to origin 0.
- Used by `chemical_structure` (`antismash_region_origin`, `antismash_region_span`; the old private `_antismash_orig_bounds` is gone), `routing_evidence.read_region_evidence`, and `consolidation/parsers/antismash.py` `_region_span` (its own strip is gone). BiG-SCAPE's staging only tests that the key exists (`_REGION_EXTRACT_KEY`), it reads no number, so it is unchanged.
- Callers: the harvest and `read_region_evidence` already report a `ValueError` by file name; `antismash_region_lookup` returns `(None, reason naming the file)`; the consolidation drops the region with a note.
- The fuzzy flag is returned by the parser but NOT recorded in any report: no field exists for it, and adding one is a data-contract change (`models.py` + `web/src/types/bgc.ts` + `docs/data_dictionary.md`), left for a decision.
- Tests: `tests/test_antismash_region_comment.py` (synthetic region GenBank with the real comment shape; every reader; unparseable comments raise; lookup names the file). Docs: `docs/chemical_structure.md` §5 rule.
- Measured, read-only: the 43 region files of `results/GCF_000002655.1/antismash/`: 16 change from `None` to their real bounds (all 16 fuzzy), 0 raise.
- Not done: re-running Chemical Structure on the Af293 run and diffing `structure_routes.tsv` before/after (acceptance step for the merge round).
