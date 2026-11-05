# T698 · The two-allele test against the host assembly, for a Step 0 Starship whose host was found

**Status:** todo (planning card from decision 79, T689 D5; after T692)

**Feature:** BGC Annotate (Step 2) · resistance submodule · `self_resistance` (T692) extended

The user's answer to T689 D5 (2026-11-04): on a single-sequence Step 0 input the two-allele test is not assessable (undefined, never
negative), and a separate card plans the test against the host assembly. This is that card.

## Why this card exists

T692's test asks for a copy of a conserved single-copy gene inside a BGC **and** a second copy outside every BGC in the same assembly. A
Step 0 input is one Starship element, so the second copy is not in the input (`claude_science_pack_2026-11-04/evidence/resistance_review.md`
§5.7). For the curated-Starship batch, R2 then says nothing on any of the 368 elements. Step 0 already looks for the host assembly that carries
the element (T564: `host_models`, `gene_prediction/ncbi_fetch.py`, the one decided run-time download exception, user 2026-10-29), so the host
proteome can, where it was found, stand in as "the rest of the assembly".

## What changes, and what must be decided in the card

1. **The unit of analysis changes.** A candidate then means "a BGC gene of this element whose conserved family has another copy in the host
   genome outside the element". The row says so (`allele_source: host_assembly`, the assembly accession, how the element was placed on it)
   and is never worded as the single-assembly test.
2. **The element's own copy must be excluded** from the host's proteome by the placement coordinates (the element is part of the host
   assembly), or every gene would find itself.
3. **Where the host proteome comes from.** Step 0's retrieval keeps the host's annotation in `FUNSUITE_NCBI_CACHE_DIR`; check whether it holds
   the proteins (the genome package) or only windows, and whether fetching the host proteome stays inside the decided exception. If it does
   not, ask the user before any new run-time download.
4. **Only when the host was placed.** A Starship with no sequenced host (T653), a lookup that failed or an `--offline` run stays
   `not_assessable` with the reason, exactly as T692 records today.
5. The host's own annotation is identity data from another assembly: read only its protein sequences (decision 34's rule for input
   annotation applies), never its product names or functions.
6. Level: E3 like T692's row, flagged as a host-assembly allele; calibrated with T696.

## Files

`src/funsuite_bgc_np/bgc_annotate/self_resistance.py`, `src/funsuite_bgc_np/gene_prediction/ncbi_fetch.py` (read only, unless item 3 needs
more), `docs/bgc_annotate.md`, `tests/test_annotation_self_resistance.py`.

## Decided

(empty until the user decides)

## Outcome

(empty until the card is run)
