# T386 · BGC Annotate: CDD's fungal TF middle homology region (cd12148) is not read as the PI's PF04082 (decision card)

**Status:** todo (decision needed: should the TF annotator count CDD's `cd12148` as the PI's `PF04082`? see "The question")

**Feature:** BGC Annotate (Step 2) / the transcription-factor annotator (T276, T331)

Annotation (`resources/tf/tf_domains.tsv`, `bgc_annotate/tf.py`) · effort S once decided · found by T371 (decision 42, C353) ·
spec: `docs/bgc_annotate.md` §6.2 P12 and §15, decision 39 (T276's TF roles as proposed), decision 42 (T331: the six
recommendations accepted)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §6.2 P12 and §15, and the files
listed under **Files**.

## Why this card exists

T371 checked, gene by gene on Af293 chromosome 6 (`NC_007199.1`, every default annotator, T342's cached tree), whether BGC
Annotate's reconciled role already gives the role the user asked the views to show ("transcription factor gliZ must stay as
Regulator. TCDB + deeptmhmm2 hits are transporters", decision 42, C353). It does for the user's examples: every gene with a
`tf_candidate` `tf` row is `regulation` (11 of 11, gliZ at E1), and every gene with a TCDB family and DeepTMHMM2 helices is
`transport` (13 of 13). One gene a submitter calls a transcription factor is not: **`AFUA_6G11930`** ("transcription factor
domain-containing protein", BGC_008), `unknown_conserved` at E3, with no row of the TF annotator at all.

Its InterProScan 6.0.3.0 rows (InterPro 110.0) are `PTHR47785` (PANTHER family "ZN(II)2CYS6 TRANSCRIPTION FACTOR
(EUROFUNG)-RELATED-RELATED", envelope 174-745), `cd12148` (CDD, `fungal_TF_MHR`, "fungal transcription factor regulatory middle
homology region"), and three MobiDB-lite disorder rows; no Pfam row, no DNA-binding domain. `cd12148` carries no InterPro entry in
that run (the row has no `interpro` qualifier), so it reaches no entry of the PI's list.

The PI's list counts the same region when Pfam finds it: `PF04082` ("Fungal specific transcription factor domain", MycoCosm),
`tf_role` `dbd`, flag `tf_specific_non_dbd`, rationale "Fungal-specific TF middle homology region: not DNA-binding but
TF-specific; counts as TF evidence", `curation_status` `confirmed`. On the same chromosome `AFUA_6G12020`, whose only TF row is
`PF04082`, is `regulation` (E3). So whether a protein with the middle homology region becomes a regulator depends on which member
database found the region: Pfam's model counts, CDD's does not.

## The question

Should the TF annotator read CDD's `cd12148` (and any other member model of the same region the PI names) as `PF04082`?

- **A.** Yes: add `cd12148` to the `match_accessions` of `PF04082` in `tf_domains.tsv` (a curated mapping, with its source), so
  `AFUA_6G11930` gets `tf_candidate` `tf` and P12 gives it `regulation`. Needs the PI's (or the user's) confirmation, since the
  list is the PI's (decision 39, T331).
- **B.** No: the list names Pfam's model on purpose (a CDD hit to the middle homology region alone is weaker evidence); the gene
  stays `unknown_conserved`, and the list's documentation says so.
- **C.** Ask the PI with T331's open question 6 (genome-wide family counts) and decide both together.

Recommendation: C, then A if the PI agrees: the rationale the PI gave for `PF04082` ("counts as TF evidence") is about the region,
not the model that found it, and CDD's `cd12148` is that region.

## Files

`src/funsuite_bgc_np/resources/tf/tf_domains.tsv`, `src/funsuite_bgc_np/bgc_annotate/tf.py` (`read_run`: how a member signature is
matched to the list), `tests/test_annotation_tf.py`, `docs/bgc_annotate.md` §15, `docs/tf_list_validation.md`.

## Outcome

(empty until the card is run)

## Board review (2026-11-04)

`cd12148` is still mapped nowhere. Option C ('ask with T331 Q6') is stale: Q6 is answered. It is a yes or no for the PI (about one gene per genome, e.g. AFUA_6G11930), in the PI session of T348.
