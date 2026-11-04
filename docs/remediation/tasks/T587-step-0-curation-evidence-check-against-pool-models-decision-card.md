# T587 · Step 0 host-model curation: does the protein evidence also defend a pool model the consensus did not select? (decision card)

**Status:** todo (found by T565; nothing decided; the card T565 built the literal rule of T561 N2, the evidence check against consensus models only)

**Feature:** Step 0 · Gene Prediction · gene prediction pack 2026-10-29 · touches T565

This is a decision card. Nothing in it is decided until the user answers. A decision card changes no code.

## Finding

T561 N2 compares an intact host model with the **consensus** models (TSEBRA's or EVM's) that overlap it: it replaces them unless more intact miniprot alignments have the
prediction's intron chain than the host model's. T565 built exactly that. A model of a predictor that the consensus did **not** select is not looked at: where no consensus
model overlaps the host model, the host model is `host_recovered`, it is protected, and the rescue (which runs after the curation) adopts nothing that overlaps it. So a pool
model that intact alignments defend against the host model's chain loses without a check; the same model would have been kept, flagged `host_model_conflict`, if TSEBRA had
selected it.

Measured on the three Starbase exports (2026-10-30, intact alignments of the real runs): on SSB000003.1 (RefSeq, 17 intact host models), SSB000004.1 and SSB000002.1 the check would change
nothing: no pool model that a host model replaced or displaced has more exact-chain alignments than that host model (798 intact alignments on SSB000003.1; the only pool-favoured
pairs are the ones against the already-recorded conflict). SSB000003.1 shows what the rule does where the evidence is silent: at 21,847-23,892 four predictors propose one
seven-exon gene (no alignment has its chain), the host annotation has two genes there (ASPZODRAFT_77821 and ASPZODRAFT_1668687, no alignment has either chain); the host models are
adopted and the fused prediction is listed as not kept. The user's rule that agreement between predictors does not count against a host model (T561 N2) is what decides it.

SSB000002.1 (GenBank host) shows the same at 26,341-27,361: five predictors propose one three-exon gene (26,341-27,952; 14 intact alignments overlap it and share its introns inside the overlap), the host model
OQE13490.1 (PENFLA_c047G07749) has a 6-nt last exon (27,356-27,361) and is adopted, because no alignment has either exact chain. Whether a host model of that shape is an annotation error is a question for the reader
of `host_model_defects.tsv` and Starbase: the rule, as decided, cannot see it. Option B would not change this case either (the exact-chain counts are 0 and 0); only a looser evidence rule would.

## Options

- **A (as built):** the evidence check is against consensus models only; a pool model overlapped by an intact host model loses to it.
- **B:** the same evidence check also covers the pool models that overlap a host model where no consensus model does: if more intact alignments have such a model's intron chain than the host
  model's, the host model is not adopted, the pool model is kept and the pair is a `host_model_conflict` (listed in `host_model_conflicts.tsv`). Where several pool models overlap, the one the
  rescue's preference rule ranks first is compared.

## Task (after the answer)

Record `## Decided`; option B changes `curation.curate` (it takes the pool beside the consensus) and its tests, and bumps the Step 0 policy version.

## Board review (2026-11-04)

Still undecided and unchanged in the code (`curation.curate` checks consensus models only). The review's suggestion: keep A (as built) unless the batch shows a case where B would change a gene.
