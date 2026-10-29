# T551 · Intact-model gate, locus tags and the Step 0 outputs (annotated GenBank, GFF3, proteins) that BGC Mining reads

**Status:** todo (waits for T544)

**Feature:** Step 0 · Gene Prediction · lane Core, position 3

Python · effort L · depends on: T544 (decided), T547, T549 · spec `docs/gene_prediction.md` §5–§6

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

The user's scope keeps only intact protein-coding genes; pseudogenes and models with internal stops are for a future module.
The gate makes that explicit and auditable. The outputs are what BGC Mining reads: their identity (locus tag, coordinates,
gene model, translation) must survive FunSuite's own readers unchanged on both input routes.

## Task

1. **Gate** (`gene_prediction/gate.py`, pure). It applies every T544 rule from `TOOL_DEFAULTS["gene_prediction"]["gate"]`
   (policy version 1.0.0):
   - translation with table 1 (Biopython, exactly as `genome_io.derive_cds_translation` derives it);
   - internal stop; ATG start and stop codon; length divisible by 3;
   - boundary-partial ends;
   - minimum CDS intron, and splice classes read from the sequence;
   - one representative transcript, taken from the predictor's own rank (*verify* what geneML's `transcript_variant` order
     means);
   - same-strand overlap resolution;
   - IUPAC `X` flags.

   Each rejection goes to `rejected_models.tsv` (source, coordinates, rule, value).
2. **Locus tags** (T544 D9) by start position. Test the `.`-in-tag question on the fixtures with antiSMASH 8.0.4, FunBGCeX,
   CASSIS and BiG-SCAPE (integration tier), and apply the decided fallback if one fails.
3. **Writers** (`gene_prediction/outputs.py`):
   - **`<sample>.gbk`:** the input record unchanged (its `source` feature and structured comments kept), plus `gene` /
     `mRNA` / `CDS` features with `/locus_tag`, `/codon_start`, `/transl_table=1`, `/translation` and `/inference`.
     Coordinates are converted to Biopython 0-based only inside `genome_io`.
   - **`<sample>.gff3`:** one `ID` per CDS group; no `Name` on `mRNA`/`CDS`; percent-encoded values.
   - **`<sample>.faa`:** headers carry the FunSuite sequence key.
   - **Report:** the `GenePredictionReport` fields of T547.
4. **Identity round trip.** FunSuite's own readers must read the same genes from both routes:
   - `extract_gene_identity` and `load_or_synthesize_genome_records` on the GenBank;
   - `read_gff3_gene_models` and `create_records_from_fasta_gff` on the FASTA + GFF3.

   "The same" means locus tags, coordinates, strands, segments and translations. No `translation unavailable` note may
   appear, no `/pseudo`, and no "more than one ID" note.

## Files

`src/funsuite_bgc_np/gene_prediction/gate.py` · `src/funsuite_bgc_np/gene_prediction/locus_tags.py` · `src/funsuite_bgc_np/gene_prediction/outputs.py` ·
`src/funsuite_bgc_np/defaults.py` · `tests/test_gene_prediction_gate.py` · `tests/test_gene_prediction_outputs.py` ·
`tests/test_gene_prediction_identity_roundtrip.py` · `docs/gene_prediction.md` §5–§6

## Verify

```bash
python -m pytest tests/test_gene_prediction_gate.py tests/test_gene_prediction_outputs.py tests/test_gene_prediction_identity_roundtrip.py -q
```

## Acceptance

- One synthetic test per gate rule:
  - an internal stop;
  - a 19-nt and a 20-nt intron;
  - GC–AG and AT–AC introns;
  - partials at both ends;
  - a non-ATG complete model;
  - a same-strand overlap;
  - an IUPAC codon;
  - a lesion-flagged homologue.
- The identity round trip holds on both routes.
- No exported CDS has an internal `*`.

Commit: `feat(gene-prediction): intact-model gate, locus tags and annotated outputs (T551)`

## Outcome

*Written by the session that runs this card.*
