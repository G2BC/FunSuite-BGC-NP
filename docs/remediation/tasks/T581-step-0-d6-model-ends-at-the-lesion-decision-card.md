# T581 · Step 0: should the gate flag a model that ends at the stop codon a lesion created, or holds the lesion inside its CDS? (decision card)

**Status:** todo (found by T558 on real lesioned copies; waits for the user)

**Feature:** Step 0 · Gene Prediction · gene prediction pack 2026-10-29 · touches T544 D6, T551 `gate.py`, T558

This is a decision card. Nothing in it is decided until the user answers. The orchestrator records the answer in a `## Decided`
section of this file (date, the user's words, the option), sets the `**Status:**` line to `todo (decided <date>: ...)` and adds the board
decision to `docs/remediation/README.md`. A decision card changes code only as the chosen option says.

## Why this card exists

T544 D6 (decided 2026-10-29, option A, with its positional rule): a kept model that a consensus of lesion-flagged alignments spans, with a flagged site that **lies outside the model's CDS** but inside the consensus ("the model stops short of it"), is flagged
`possible_truncation_at_lesion`. T551 built it as written (`gate._truncated_at_lesion`: `site.end < model.start or site.start > model.end`). T558 now produces real lesion calls, and the two cases a predictor really makes of a lesioned gene both put the site **inside** the model:

- **a new stop codon** (a RIP-type C -> T): the predictor ends the gene at the new in-frame stop, so the lesion is the model's own last codon;
- **a frameshift:** the predictor follows the shifted frame to the first downstream stop, so the site lies between the model's start and end.

Only a model that ends before the site (a predictor that gave up early) is flagged. D7 does not list the locus either, because a kept model lies on it.

## Evidence

- **Real lesioned copies** (`tests/fixtures/gene_prediction/real/miniprot_af293_locus3k/`, miniprot 0.18-r281, a real geneML model of the gene, 63-821 and 943-2418 on the plus strand, with its mirror on the minus strand), `tests/test_gene_prediction_lesions.py`:
  - intact window: the model is kept, unflagged, no lesion call (the one false frameshift has a single reference);
  - the stop copy (CAA -> TAA at 1906-1908, in frame): the full model is rejected (`internal_stop`) and one deferred lesion locus is listed, as D7 intends; **the model a predictor would make of the copy, 63-821 and 943-1908 (ends at the new stop), is kept, with no flag and no deferred locus**, although six alignments of four organisms
    flag the stop at 1906-1908 and the consensus spans 186-2388 (the references continue 480 nt past the model);
  - the frameshift copy: the full model is rejected and the locus listed; a model that followed the shifted frame to a downstream stop was not built (no such stop exists in the window).
- The truncated gene is a degraded model: a protein cut at a lesion. D10 keeps pseudogenes and degraded models out of Step 0, but D6 chose to keep an intact-looking model and flag it; the flag is what lets QC tell it from a complete gene.

## Options

- **A (the current behaviour, D6 as written):** the lesion must lie outside the model's CDS. Documented; misses the two cases above.
- **B:** also flag a model whose terminal stop codon is the site of a called in-frame stop (the lesion is where the model ends) and a model that holds a called frameshift inside its CDS. Both are `possible_truncation_at_lesion`; no model is dropped and no feature is added. The gate's rule gains two conditions and the report text is unchanged.
- **C:** B, and the model is also listed as a deferred lesion locus ("uncalled") so QC sees the lesion once whatever the model is. Changes D7's meaning (a locus with a kept model).
- **D:** drop the model as degraded (D6's option B, which the user did not choose).

## Recommendation

B, because it is D6's own intent (keep, flag) applied to the cases a predictor produces. This card does not decide it.
