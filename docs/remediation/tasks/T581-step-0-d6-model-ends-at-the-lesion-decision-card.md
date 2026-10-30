# T581 · Step 0: should the gate flag a model that ends at the stop codon a lesion created, or holds the lesion inside its CDS? (decision card)

**Status:** done (decided 2026-10-30: option B; built on branch t581-d6-model-ends-at-lesion, policy 1.10.0; unit tier and the real lesion windows; the frameshift case is shown on an ORF derived from the window, no predictor's model of it exists)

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

## Decided (the user, 2026-10-30)

**Option B.** D6 also flags (kept, `possible_truncation_at_lesion`, no model dropped, no feature added):

- a model whose terminal stop codon is the site of a called in-frame stop;
- a model that holds a called frameshift inside its CDS.

The gate's rule gains those two cases, worded in the flag's reason (the gate's docstring, `docs/gene_prediction.md` §5, the data dictionary's `flags` row and the flag comment of `models.py`; the report text is unchanged). The orchestrator records the board decision.

## Outcome

Built on `t581-d6-model-ends-at-lesion`, from the T580 commit (Step 0 policy **1.10.0**; T580 is 1.9.0 and T569 1.8.0).

- **Rule** (`gene_prediction/gate.py`): `lesion_cases(model, consensus)` returns the cases that hold, in the order of `LESION_CASES`: `lesion_beyond_cds` (D6 as T551 built it, unchanged), `ends_at_called_stop` and `frameshift_in_cds`; the model is flagged when any holds (`_truncated_at_lesion`).
  - *Ends at a called stop:* a site of signal `internal_stop` on the model's strand whose extent is exactly the extent of the model's terminal stop codon (`terminal_stop_extent`: the last three coding bases in transcript order, the high end of the last segment on the plus strand and the low end of the first on the minus strand; for a stop codon an intron splits, from its first to its last base, which is how miniprot reads the site; `None` for a `partial_3` model). The consensus need not span the model: on the real stop copy it begins at 186 and the model at 63.
  - *Frameshift in the CDS:* a site of signal `frameshift` on the model's strand that shares a base with a coding segment of the model; a frameshift in a model's intron does not count (the lesion is not in the CDS). (Judged: the card said "inside its CDS"; the model's span between exons holds no coding base.)
  - The signal words are now the gate's (`SIGNAL_FRAMESHIFT`, `SIGNAL_STOP`); `miniprot.py` imports them. D7 is unchanged: a locus a kept model lies on is not a deferred lesion locus.
- **Real check:** on the six real 3 kb Af293 windows with the lesion calls of T580 (fraction 0.5): the model a predictor makes of the stop copy (63-821 and 943-1908) is now kept and flagged on `lesion_stop` and `lesion_stop_minus` (case `ends_at_called_stop`; terminal stop 1906-1908; no deferred locus); the full geneML model is still rejected (`internal_stop`) with its locus listed. For the frameshift copy no predictor model exists (no stop in the shifted frame of that gene),
  so the test uses an ORF DERIVED from the window's own sequence (ATG at 934, first stop in frame 1306-1308, holding the called deletion at 1276-1295): kept and flagged `frameshift_in_cds` on both strands. The intact window stays unflagged.
- **Tests:** `TestTheLesionAtTheModel` (cases on synthetic genes, both strands, the intron, the split stop codon, the shifted site, the other strand, `partial_3`, the cases adding up) and the real-window tests in `tests/test_gene_prediction_lesions.py`.
- **Docs:** `docs/gene_prediction.md` §4.9 and §5 (the three cases in a table), `docs/data_dictionary.md` (`flags`), `CLAUDE.md` (the miniprot variable row), `models.py` comment, `defaults.py` comment; `web/src/tests/genePrediction.report.json` regenerated (four version strings).
- **Not verified:** a predictor's own model of a frameshift copy (none exists on this window); a model in the web (the web draws no per-flag reason).
