# T693 · A curated fungal self-resistance target panel: the interpretation layer that does not exist anywhere

**Status:** done (t693-self-resistance-target-panel, the branch's one commit; the panel of 12 target families / 14 cases, each case read in its reference's text by the maintainer script and recorded; `self_resistance` applies it to candidate rows only, E3 unchanged; 30 new unit tests, unit tier 11,717 passed and 2 load-flaky failures that pass alone (below); live: T692's Af293 hits re-read in 2.0 s with no search, 0 of 17 candidates gain a family, with a STAND-IN for InterProScan's rows (InterPro's precomputed matches); not verified: a run of the real InterProScan 6 on the candidates, the web (no web change), the Linux host)

**Feature:** BGC Annotate (Step 2) · resistance submodule · curated resource + annotator extension

The highest-value new asset identified by the resistance review, and the card that makes T692's output readable
by a mycologist.

## Why this card exists

T692 can say *"duplicated BUSCO `123456at4890` inside BGC_017"*. What a user needs is *"duplicated CYP51
paralogue inside BGC_017, a configuration documented in the restricticin and lanomycin clusters"*. The panel's
purpose is **interpretation, not detection** — BUSCO already detects most of these proteins. No released model
set covers the fungal self-resistance target families, and building one is feasible.

## Evidence

`resistance_review.md` §3.3, §9.4:

- **No released model set** covers CYP51/ERG11, β-1,3-glucan synthase, succinate dehydrogenase subunits,
  HMG-CoA reductase, β-tubulin, methionine aminopeptidase, IMPDH, DHAD, acetolactate synthase, the proteasome
  β-subunits or the aminoacyl-tRNA synthetases **as fungal self-resistance target families**. This is the one
  component of the FunARTS method that cannot be sourced; it has to be built.
- The documented fungal target–resistance pairs number **fifteen to twenty**, by the review's own judgement of
  what counts as demonstrated — a stricter or looser reading moves it by several entries either way, so the
  panel must record the evidence type per entry rather than assert a count.
- FunSuite already curates one such pair: the CYP51 self-resistance copies of the restricticin and lanomycin
  clusters are in `resources/p450/housekeeping.yaml` as `bgc_self_resistance`, each with the PubMed ids that
  report it, and `build_housekeeping.py` **refuses an entry whose UniProt FUNCTION does not say so**. That
  curation pattern is the model for this panel and the P450 entries must be reconciled with it, not duplicated.

## Task

1. `resources/resistance/self_resistance_targets.yaml`: one entry per target family, each carrying the family
   name, the enzyme and its EC where defined, the identifying Pfam/InterPro accessions, the **compound** whose
   target it is, the **producing species**, the **primary reference with a resolvable DOI and PubMed id**, and
   an **evidence type** (`experimental_self_resistance`, `inferred_from_cluster_content`, `target_only`).
   Twenty families is a realistic first version. **No entry without a reference**, and a build-time check in
   the style of `build_housekeeping.py` that refuses an entry whose cited reference does not support it.
2. The existing `bgc_self_resistance` CYP51 entries of `resources/p450/housekeeping.yaml` are **referenced, not
   copied**: the panel points at them and the P450 annotator's behaviour (T278) is unchanged.
3. A `self_resistance_target` qualifier added to T692's rows: when a candidate's protein matches a panel
   family, the row gains `target_family`, `documented_compound`, `documented_species`, `evidence_type` and the
   reference. **The level does not change** — the panel interprets, it does not strengthen.
4. **The panel never creates a candidate on its own.** A panel match without the two-allele condition is not a
   candidate; it is an ordinary gene of that family. Asserted by a test.
5. A `predicted_target` field on the BGC-level block (T694) populated from the panel, worded as a
   *configuration documented elsewhere*, never as a mode-of-action claim for this cluster: R3 is not computable
   (T689 D1).
6. `docs/bgc_annotate.md` gains the panel section with the entry schema and the curation rule.

## Files

`src/funsuite_bgc_np/resources/resistance/self_resistance_targets.yaml`,
`src/funsuite_bgc_np/resources/resistance/build_self_resistance_targets.py`,
`src/funsuite_bgc_np/bgc_annotate/self_resistance.py`, `src/funsuite_bgc_np/annotation_vocab.yaml`,
`docs/bgc_annotate.md`, `tests/test_annotation_self_resistance_targets.py`.

## Acceptance

Every panel entry has a resolvable DOI and a PubMed id, checked by a unit test; a two-allele candidate whose
protein matches the CYP51 entry gains `target_family: CYP51/ERG11` with the restricticin and lanomycin
references and **the same E3 level** as before; a panel match without a second allele produces no candidate.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T683 is board **T693**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

## Decided

- **Decision 79 binds the card** (given with the brief): R3 (the target of this cluster's product) is NOT computable; the panel interprets, it never strengthens a level and never creates a candidate. Its wording is "a configuration documented elsewhere", never a mode of action of this cluster.
- Nothing else was decided by the user for this card. The choices below are the card agent's, recorded in `docs/bgc_annotate.md` §33.8 for the PI to review (`curation_status: proposed`): matching by InterPro family entries of the InterProScan `domain` rows of the same step run (not by Pfam alone, not by a new scan); the evidence type per case (never a count); the cases the references do not support are left out and listed in `not_in_panel` (beta-tubulin, acetyl-CoA carboxylase, prolyl-tRNA synthetase, SDH, HDAC / depudecin, squalene synthase).

## Outcome

**What was built.** `resources/resistance/self_resistance_targets.yaml` (version 1.0.0, `curation_status: proposed`): 12 target families and 14 documented cases, each case with at least one primary reference carrying a DOI **and** a PubMed id, an `evidence_type` (7 `experimental_self_resistance`, 7 `inferred_from_cluster_content`, none `target_only`) and the InterPro family entries that assign a protein to the family. `bgc_annotate/self_resistance_panel.py` (pure: table, checks, matcher, qualifiers, wording). `self_resistance` reads `interproscan_ingest`'s `domain` rows (`reads_rows`, optional) and adds `target_*` / `documented_*` qualifiers to a **candidate** row; `target_panel_status` is `matched`, `no_match` or `not_read`. `build_self_resistance_targets.py` (maintainer script) and its record `self_resistance_targets.verification.json`. Docs: `docs/bgc_annotate.md` §33.8 (and the status lines of §33), `docs/data_dictionary.md` §8.J5a, `README.md`, `CLAUDE.md`. No change to `annotation_vocab.yaml`, `models.py`, `web/`, the workflow or the policies: qualifiers are free-form, and the vocabulary and policy versions are not bumped.

**The check.** The script resolved every DOI (Crossref), every PubMed id (PubMed), found each case's terms in the PubMed abstract or the PubMed Central full text, checked 15 InterPro/Pfam accessions against InterPro, 11 EC numbers against the installed ENZYME release and the three housekeeping CYP51 cases against UniProt (`ECO:0000269` on the FUNCTION comment): 15 references, 0 problems. What it found while the panel was built: the pack's pairs the references do not support were dropped (SDH, squalestatin, the fumagillin and citreoviridin papers' ABSTRACTS say nothing of a cluster copy, so those two cases rest on the full text, `text_source: full_text`); Yeh 2016 and Chan 2025 turned out experimental (inpE deletion; a yeast transformant expressing ptsB), not inferred as the review's weak group suggested; the pyranonigrin A cluster's IMPDH copy is documented NOT to be self-resistance and is a caveat of the IMPDH entry.

**Verified.** Unit tier (`python -m pytest -m "not integration" -q`, 13 min on a loaded host): 11,717 passed, 225 deselected, 2 failed: `tests/test_starbase_batch.py` `test_ctrl_c_with_two_starships_running_cancels_both_and_they_run_again_on_the_next_start` and `test_ctrl_c_still_works_when_a_library_replaced_pythons_handler_below_python` (signal timing while two other agents ran their own tiers); the whole file passes alone, 43 passed in 7 s on the branch and 43 passed on the base. `ruff check src workflow tests`: 0. The new tests are offline (30 tests, about 2 s). Four mutants of the code and the panel (the panel on every row type, `not_read` reported as `no_match`, a reading key without the matched rows, a P450 domain accepted as CYP51) are each caught by a test.

**Live (2026-11-05).** T692's Af293 tree (53 BGCs, 145 rows) re-read by the real annotator with a stand-in `interproscan_ingest` whose rows are InterPro's precomputed matches for the UniProt entries of those genes (115 of 145 sequences identical to the tree's, none of the 17 candidates among the 29 that differ): 2.0 s, no search, `chunks_reread` 1; 0 of the 17 candidates gain a family (all `no_match`), the beta-tubulin `AFUA_7G00250` included, and the fumagillin cluster's MetAP-2 `AFUA_8G00410`, in a panel family, gets no row because it is no marker of the class-level BUSCO set. **Not a run of InterProScan 6.0.3.0.**

**Cost of a re-run.** The cache key is unchanged; the reading key gained the panel, so a tree annotated before is re-read once (2.0 s on Af293, no search), and so is a tree whose InterProScan rows move a match.

**Handed to T694.** `predicted_target` is T694's contract change: §33.8 "What T694 should lift" says which row qualifiers to lift, verbatim, and how to word the block.

**New cards / follow-ups.** None created. For the PI: review the 12 families and the 7 inferred cases; SDH (harzianopyridone / atpenin B, Bat-Erdene 2020, Kong 2026) and the ALS homologues of harzianic acid and chlorflavonin need reference texts read to enter; T696's measurements decide whether the family assignment needs more than the InterPro family entry.
