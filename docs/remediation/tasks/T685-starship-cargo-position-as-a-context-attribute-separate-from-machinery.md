# T685 · Starship cargo position, for genes and for predicted BGCs, recorded as a context attribute

**Status:** done (t685-starship-cargo-position; the evidence rows `starship_cargo_position` and `starship_cargo_bgc` written by `context_ingest` (INGEST_VERSION 5) from the pure rule `bgc_annotate/starship_cargo.py`, on a Step 0 input only (the input record is the element); a genome input is not assessable and says why in the annotator's summary; 47 new tests, 11 of 11 mutants killed; unit tier 11,609 passed and 2 failed (tests/test_starbase_batch.py ctrl-c tests, order-dependent and passing alone, as T680 reported on the base); ruff 0; live on the real Step 0 tree SSB000003.1 (23 cargo genes, 1 whole-sequence BGC row) and the same tree read as a genome; no web or contract change, so no web gate; the summary fields and the conjunctive sentence are T686's; see Outcome)

**Feature:** BGC Annotate (Step 2) · virulence submodule · annotator `context_ingest` (T269) extended

Makes the conjunctive claim the user's motivation actually supports — *"this gene is Starship cargo **and**
independently carries virulence evidence"* — without letting cargo position imply anything about function.
**The cargo unit is the gene *and* the predicted BGC** (the user, 2026-11-04): a cluster that lies inside a
Starship element is itself cargo, and that is the configuration the *A. fumigatus* literature documents.

## Why this card exists

FunSuite records the Starship **machinery** (the captain and starfish's other five families get the role
`starship_machinery`, T621/T628) and records nothing about **cargo**. Cargo position is the other half, and it
is what a user scanning a Starship wants to see next to a virulence call.

## Evidence

Established, verified in `effector_review.md` §9.1 and §9.3:

- *ToxA* and ~14 kb of surrounding DNA form a type II DNA transposon with terminal inverted repeats, **ToxhAT**,
  shared by *Parastagonospora nodorum*, *Pyrenophora tritici-repentis* and *Bipolaris sorokiniana*
  (McDonald et al. 2019, *mBio*, doi:10.1128/mBio.01515-19); the original transfer producing a new disease is
  Friesen et al. 2006, *Nature Genetics*, doi:10.1038/ng1839.
- starfish recovers known Starships at **95 % combined precision and recall** across 2,899 genomes and
  partitions diversity into **11 families** whose cargo "changes rapidly such that elements from the same
  family differ substantially in their functional repertoires" (Gluck-Thaler et al. 2024, *NAR*,
  doi:10.1093/nar/gkae327).
- In a **human** pathogen: 519 *A. fumigatus* strains, **20 distinct Starships**, whose mobilised genes encode
  diverse functions "including known biofilm-related virulence factors and **biosynthetic gene clusters**"
  (Gluck-Thaler et al. 2025, *mBio*, doi:10.1128/mbio.01092-25). This is the direct warrant for the BGC-scope
  row: a Starship-borne BGC is a documented configuration, and for these organisms the virulence statement for
  such a locus comes from the **metabolite** — FunSuite's own Steps 1–5 output — not from an effector
  predictor.

**Not** established, and therefore forbidden to the annotation:

- That Starship cargo is **enriched** for effectors or virulence factors as a general rule. The documented cases
  are individual elements; the *A. fumigatus* result is that cargo is functionally diverse and *includes*
  virulence factors, which is weaker than enrichment.
- That being cargo is evidence a gene **is** a virulence factor. It is evidence about how the gene arrived.
- That horizontal transfer of a given gene occurred, **from a single assembly**. Every HGT inference in the
  cited work compares multiple assemblies, usually long-read, with flanking non-coding sequence. A
  single-sequence Step 0 run cannot support it.

## Task

1. New feature type **`starship_cargo_position`** (owner: this card), gene scope, evidence class
   `genomic_context`, **`level_hint` E5 — recorded, informing no level and no role**, written by
   `context_ingest` from the starfish element boundaries Step 1 already holds. A gene inside an element that is
   not itself a starfish family gene gets the row; a machinery gene does not (it has its own role).
2. `qualifiers` carry the element id, its family, the gene's position relative to the captain, the distance to
   each element boundary, and `assembly_accession` — because Starships vary among isolates of the same nominal
   reference strain, every cargo claim is anchored to the assembly analysed, never to the species
   (`effector_review.md` §9.3 implication 3).
3. **A BGC-scope companion row** (the user, 2026-11-04): new feature type **`starship_cargo_bgc`**, owner this
   card, **BGC scope** (`evidence/<annotator>.bgc.tsv`, §3.2, genome coordinates with
   `"coord_system": "genome"`), evidence class `genomic_context`, **`level_hint` E5**. One row per consolidated
   BGC that overlaps a starfish element, with `qualifiers` carrying the element id and family, the
   **containment** (`contained` when the whole BGC lies inside the element, `partial` with the overlapping
   fraction otherwise), the BGC's distance to each element boundary, the captain's position relative to the
   BGC and `assembly_accession`.
   - **Containment is reported, never rounded to "inside".** A BGC that only partly overlaps an element is a
     different observation from one wholly carried by it, and on a union-boundary consolidated BGC (whose
     extent is the union of the Step 1 tools' predictions) the distinction matters.
   - The row is written for a **whole-sequence BGC** too (the Step 0 no-detection case, T589), where it is
     trivially `contained`; the qualifier `whole_sequence: true` keeps it from being read as a detection.
   - `BgcAnnotationSummary` carries the element id, family and containment, so the BGC page can state it; the
     BGC's class, tier and detectors are untouched.
4. **The conjunctive summary.** Reconciliation (T686) writes, for a gene that has both a cargo row and a
   virulence evidence row, a summary sentence of exactly this shape: *"lies within Starship element <id>
   (<family>) and carries <evidence class> at <level>"*. It must not say, or allow the web to say, that the
   gene is an effector because it is cargo.
5. **Forbidden phrasings, encoded as a test.** A unit test over the summary templates and the web strings
   asserts that no generated sentence contains "horizontally transferred", "acquired by horizontal transfer" or
   "effector cargo" for a single-sample run, and that cargo position never appears as a reason in a role
   decision.
6. `docs/bgc_annotate.md` §13 (the context ingest) gains the cargo subsection stating all of the above,
   including the three not-established points, so the limits travel with the code.

## Files

`src/funsuite_bgc_np/bgc_annotate/context_ingest.py`, `src/funsuite_bgc_np/annotation_vocab.yaml`,
`src/funsuite_bgc_np/consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md`,
`src/funsuite_bgc_np/bgc_annotate/reconcile.py`, `src/funsuite_bgc_np/resources/annotation_policies.yaml`,
`docs/bgc_annotate.md`, `tests/test_annotation_context.py`.

## Acceptance

On a Step 0 Starship fixture, every non-machinery gene inside the element gets one `starship_cargo_position`
row at E5 with the element id and the assembly accession, and the captain gets none; a BGC wholly inside the
element gets one `starship_cargo_bgc` row with `containment: contained`, and a BGC overlapping an element edge
gets `containment: partial` with the overlapping fraction; the whole-sequence BGC of a Step 0 run gets its row
with `whole_sequence: true`; a gene with both a cargo row and a `virulence_family` row gets the conjunctive
summary sentence; the forbidden-phrasing test passes.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T675 is board **T685**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

**Correction: FunSuite records no Starship element boundaries on a genome input.** starfish's element search needs empty insertion sites in other genomes, so a single-genome run delimits none (`starfish.py`, "no element boundaries"; the model's `boundaries` stays `None`). The cargo unit is therefore:
- **Step 0 input** (`metadata.input_from_step` `gene_prediction`): the input sequence is the element. Its identity comes from the `##Starbase-Data##` comment when there is one (`starship.parse_starbase_comment`: accession, family, navis, haplotype; Starbase's boundary rows are all kept and none is canonical, Starbase OQ-004), and the distances are to the record's ends, with that basis recorded in the qualifiers. Every gene that is not a starfish family gene is cargo; every BGC is `contained` (the whole-sequence BGC with `whole_sequence: true`).
- **Genome input:** not assessable. No row is written, and the tool run says why (no element is delimited on a single genome), never "not cargo".
- The "captain position" qualifier reads Step 0's captains (`starship.captains_of`, T628): every starfish YR call is a captain and none is *the* captain, so record the position relative to each captain.

## Decided

(empty until the user decides)

## Outcome

**Built: the evidence rows.** `bgc_annotate/starship_cargo.py` (the pure rule: element identity, containment, distances, the place against every captain) and `context_ingest` (`INGEST_VERSION` 5) write `starship_cargo_position` (gene scope) and `starship_cargo_bgc` (BGC scope), both `genomic_context` at E5, methods `funsuite-heuristic:starship-cargo-position` / `...-bgc`, rule version 1. Both were already in `never_informs_level` and carry their E5 caps (T677); **no vocabulary or policies bump** (the base's 1.24.0 and 1.34.0 stand). `docs/bgc_annotate.md` §13 item 10 (the specification, with the three points the literature does not establish), §32.8 (what T686 and T687 read), §4.1, §32.4 and §32.6; two status cells of `docs/data_dictionary.md`; `CLAUDE.md`. No `models.py`, `bgc.ts` or web change (T686 owns the summary fields, the conjunctive sentence and every contract change).

**The element, as the board import corrects it.** starfish delimits no element on a genome input. **Genome input:** no row; `metadata.annotator_summaries.context_ingest.sources.starship_cargo` is `{"status": "not_assessable", "input": "genome", "why": GENOME_NOT_ASSESSABLE}`, no warning (a property of the input). **Step 0 input** (`metadata.input_from_step` `gene_prediction`): the input record IS the element; `element_id` is the `##Starbase-Data##` accession (else the record id), `element_family` the comment's `Family` (null without it; starfish's captain profiles are listed apart as `captain_families` and never written as the family), distances to the record's two ends with `boundary_basis` `input_record_ends` and the basis in words, `captain_positions` for EVERY starfish captain (`starship.captains_of`; none is the captain), every BGC `contained` (the general rule also gives `partial` with `overlap_fraction` and signed distances), the whole-sequence BGC `whole_sequence: true`. The cache key now also holds Step 0's report hash, the input record and length and the hash of the Starbase comment, so a changed report or comment makes the rows again; a tree annotated before is ingested once more (no tool runs).

**Machinery is not cargo, conservatively.** A captain, a Pfam captain-family candidate, a gene of any of the six family loci in any state and at any coverage, and another model on such a locus get no cargo row. This is a superset of "the genes with a machinery row": a gene with family evidence under the coverage floor has no `starship_machinery` row (so no role) and, deliberately, no cargo row either (a cargo row says the gene is not machinery, which is not known for it); the summary lists those genes (`machinery_evidence_without_a_machinery_row`) so nothing disappears silently.

**Findings to read.** (1) **The "tool run says why" is the annotator's per-source record, not an `AnnotationToolRun`.** A `done` run cannot carry a `reason` (`models.py`), and giving `context_ingest` several tool runs would force every row's tool (CoreFinder, f-BGM, starfish ...) to be listed and would make the web call every genome run `partial`; the annotator's summary has always said, per source, what the report records, and the cargo source follows it. (2) **`assembly_accession` is the record analysed, not the host assembly.** On a Step 0 input the sequence analysed is the Starship record; the assembly it was cut from is Starbase's `Host-Assembly`, kept apart as `host_assembly` (verbatim; `host_assembly_is_insdc` says whether it is a `GCA_` / `GCF_` accession). T686's sentence should say which it names. (3) **A row belongs to a protein**, so two loci with one protein have a cargo row each and the evidence table lists both at both loci; a reader takes a gene's own row by `locus_tags` (the test pins it). (4) **A cargo row is not in a gene's `evidence_ids`** (they list the rows a decision rests on); T686's block must cite it by id. A BGC's row is in `context_rows`. (5) The summary and the rows carry no forbidden phrase; `tests/test_starship_cargo.py` scans every string a row and the module write and every source file of `src/` and `web/src` for "horizontally transferred", "acquired by horizontal transfer" and "effector cargo".

**Verified.** 47 new tests in `tests/test_starship_cargo.py` (synthetic reports, a tiny results tree and the real consolidation of the 3 kb synthetic Step 0 sample with only the BGC-Finder process stood in for); 11 of 11 mutants of the rule and the writer are killed. Live: the real Step 0 tree of SSB000003.1 (a copy of the batch's three files in the scratchpad, `--annotators context_ingest`, no tool): 23 cargo genes (26 genes less the captain and the two family genes), 1 BGC row (`contained`, `whole_sequence` true), the element `SSB000003.1` Prometheus; the same tree read as a genome: no row, `not_assessable`, no warning.

**Not verified / not done.** No web change, so no web gate; the BGC page does not show a cargo row (T687). Not run: the full Snakemake or a web job (the annotator was already wired).
