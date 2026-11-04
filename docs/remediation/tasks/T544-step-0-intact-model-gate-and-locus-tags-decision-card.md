# T544 · Step 0 intact-model gate (what a kept gene model is) and its locus tags (decision card)

**Status:** done (board review of 2026-11-04, decision 77: D1-D10 built by T551, T558, T580 and T581)

**Feature:** Step 0 · Gene Prediction · gene prediction pack 2026-10-29 · blocks T551, T558

This is a decision card. Nothing in it is decided until the user answers. The orchestrator records the answer in a `## Decided`
section of this file (date, the user's words, the option per item), sets the `**Status:**` line to `todo (decided <date>: …)` and
adds the board decision to `docs/remediation/README.md`. A decision card changes no code.

## Decided (the user, 2026-10-29)

The user's words: "approved" for the card, and "confirmed" for the scope item (D10). Every item takes its option **A**.

- Pseudogenes and degraded models with internal stops stay out of Step 0's scope (D10).
- The same gate also applies to the host-genome models that T561 brings in: a host model that fails it is a
  `host_model_defect`, never adopted (T561 N2, T564).
- The benchmark-v2 references in D3 and D6 were removed with benchmark v2 (T545). D6 now uses a positional rule: the
  lesion lies outside the model's CDS, inside the span of the lesion-flagged alignments.

## Why this card exists

The user's scope for the gene set (2026-10-29, stated for Starbase and carried to Step 0 here; item D10 confirms it):
"out of scope: pseudo genes and degraded gene models with internal stops. addressed in future". FunSuite already refuses to
annotate a protein with an internal `*`:

- it gives no sequence key, level E5 and the flag `no_usable_translation` (`bgc_annotate.md` §1.5);
- its exports write `/pseudo` with `translation unavailable` (data dictionary §12).

Step 0 therefore writes only models that pass an explicit, parameterised gate. Nine edges of that gate, and the locus-tag
scheme, need the user's choice.

## Evidence

- **MetaEuk 7** never reports lesions. With `--min-intron 1` it hides them as fake introns of ≤14 nt: 90% of RIP-type stops
  and 16–36% of frameshifts, in Claude Science's homology pilot of 2026-10-26 (80 intact genes with simulated lesions).
- **miniprot 0.18** flagged 100% of the simulated lesions.
  - With its default output thresholds it kept only 25–36 of 80 mutated copies; `--outs 0.3 -p 0.3 -N 100 --outn 100` kept
    80 of 80.
  - On intact genes, 8.7–25% of single alignments carry a false frameshift or stop, mostly at reference introns (missed
    splicing).
- **Truth v3 representatives** have 3,521 CDS introns (computed 2026-10-29).
  - Quantiles: minimum 10 nt, 0.1% 12 nt, 0.5% 20 nt, 1% 26 nt, 5% 44 nt; median 56 nt; maximum 3,478 nt.
  - 17 gaps are shorter than 20 nt, in 17 submitter-annotated genes. None is flagged `indel_affected`, and none carries an
    `exception` attribute; whether they are real micro-introns is unknown.
- **geneML** writes up to 5 transcripts per locus (`--max-transcripts` default 5). On the smoke Starship SSB002260.1 it gave
  65 transcripts for 46 genes. Benchmark v1 counted a gene as found when any transcript matched.
- **FunSuite's GFF3 rule (T409):** the `CDS` lines of one protein share one `ID`.
- **Scaffold names (§4.1.1 of `bgc_mining.md`).** antiSMASH and icsBGC use the VERSION id, and FunBGCeX the LOCUS name.
  Starbase's export makes both the versioned accession.

## Options (as offered on 2026-10-29; the Decided section above records the answer)

Option A is the recommendation for every item.

**D1 · Transcripts per gene.**

- **A:** one representative transcript per gene. When the predictor ranks its transcripts, use the predictor's own first
  rank; the order of geneML's `transcript_variant` must be verified in its documentation before it is used, never assumed.
- B: keep every transcript as an isoform.

**D2 · Models cut by the sequence end.**

- **A:** keep them as partial: `<`/`>`, `/codon_start`, GFF3 `partial`/`start_range`/`end_range`, flag `boundary_partial`.
  A gene cut by the Starship boundary is truncated, not degraded.
- B: drop them.

**D3 · Minimum CDS intron.**

- **A:** 20 nt, the 0.5% quantile of the truth introns.
- B: no minimum.
- C: 15 nt (MetaEuk's default).

**D4 · Splice-site classes.**

- **A:** GT–AG, GC–AG and AT–AC only. Claude Science measures the truth dinucleotides first; if other classes exceed 0.1%,
  this item comes back.
- B: any.

**D5 · Start and stop.**

- **A:** a complete model has an ATG start and a stop codon. Only D2 partials are exempt.
- B: allow non-ATG starts.

**D6 · Intact-looking models at a lesion locus** (a lesion-flagged miniprot consensus spans the model, and the lesion lies
outside the model's CDS: the model stops short of it).

- **A:** keep, flagged `possible_truncation_at_lesion`.
- B: drop as degraded.
- C: keep, unflagged.

**D7 · Deferred lesion loci.**

- **A:** list them in the report as `deferred_lesion_loci`, with coordinates and evidence and no feature, labelled
  "uncalled". This lets QC tell a missed gene from a deferred pseudogene.
- B: do not record them.

**D8 · Ambiguity codes.**

- **A:** allowed; such codons translate to `X`, flagged `ambiguous_residues`.
- B: refuse the model.

**D9 · Locus tags** (FunSuite's gene key).

- **A:** `<record id>_g<NNNNN>`, a 5-digit ordinal in steps of 10 by start position (e.g. `SSB000001.1_g00010`).
  - The card tests that antiSMASH 8.0.4, FunBGCeX, CASSIS and BiG-SCAPE accept a `.` inside a locus tag.
  - If any does not, it falls back to B and says so.
- B: `<record id with "." replaced by "_">_g<NNNNN>`.

**D10 · Scope confirmation.**

- **A:** pseudogenes and models with internal stops or frameshifts are out of Step 0 (future work), as the user stated for
  Starbase on 2026-10-29.
- B: another scope.

## Task

1. `## Decided` is written (2026-10-29).
2. T551 encodes every value in `TOOL_DEFAULTS["gene_prediction"]["gate"]` (policy version 1.0.0), with one test per rule.

## Board review (2026-11-04)

Closed as done. Not found in the review: a record of D4's promised measurement of the truth splice dinucleotides (come back if a class other than GT-AG, GC-AG, AT-AC exceeds 0.1%).
