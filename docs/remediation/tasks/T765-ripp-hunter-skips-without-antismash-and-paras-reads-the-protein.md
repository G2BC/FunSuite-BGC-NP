# T765 · The RiPP hunter is skipped where antiSMASH predicted nothing, and PARAS is given the gene's protein from the BGC Mining GenBank

**Status:** done (t765-ripp-hunter-skips-and-paras-whole-protein, this commit; unit tier 13,503 passed, ruff 0, web 3,341 tests 0 failed, build ok, live PARAS and Chemical Structure run on a 3-cluster cut of the Rickiella edulis tree; MASPR not given the GenBank protein, on purpose)

**Feature:** Chemical Structure

Chemical Structure · effort M · depends on: T430 (the `<tool>_error` keys), T631 and T634 (CHAMOIS and BGC-MAC skip a BGC antiSMASH did not predict), T243 and T453 (PARAS) · found on `results/Redulis_v2.2.1_nuclear_v6_final` (layout 2), the user, 2026-11-08

## What the user saw

The Chemical Structure page of *Rickiella edulis*:

- "RiPP precursor hunter: Failed" for BGC_040_Redu_c0032 and BGC_046_Redu_c0025. Both are class RiPP on the Partial route and no antiSMASH prediction covers them; the record's `metadata.ripp_hunter_error` was "RiPP precursor search not run, no antiSMASH region GenBank to read: no antiSMASH region file of scaffold ... (it has no antiSMASH evidence)" and `ripp_hunter_method` `not_computed`.
- "PARAS (A-domain predictor): Partly answered, answered for 5 of 6 clusters ... no protein sequence for REDUTMP_054110: PARAS was not asked about it" for BGC_042_Redu_c0043. Its one A domain `REDUTMP_054110_A1` came from f-BGM (`metadata.source` `f-BGM`, `original_domain` `AMP-binding`, `sequence_note` "no sequence: f-BGM wrote no translation for this domain ..."), with the gene's span as coordinates and no predictor call. The gene (L-2-aminoadipate reductase large subunit) has its `/translation` in `c_step1_bgc_mining/bgc_mining.gbk`.

## Decided (the user, 2026-11-08)

1. **"Skipped, like CHAMOIS."** The RiPP precursor hunter on a cluster no antiSMASH region covers is recorded as **skipped**, not failed, by CHAMOIS's own proof (`chemical_structure.antismash_region_search`, `antismash_predicted_nothing`): `metadata.ripp_hunter_error` is `skipped (no antiSMASH region: antiSMASH predicted no BGC here)`, there is no `ripp-hunter` warning, and the step status counts the BGC as not asked, not as a missing result. A cluster whose own antiSMASH evidence names a region the tree has no file of, a region file that cannot be read and a search that could not judge (no antiSMASH directory given) stay failures with their reasons. The page draws nothing for a skip (decision 73).
2. **"Give PARAS the protein."** When an A domain of a core has no protein sequence from its own source (the antiSMASH harvest), Chemical Structure reads the gene's translation from the BGC Mining GenBank by locus tag (identity data: the `/translation` BGC Annotate also reads) and asks PARAS about that whole protein. PARAS's call joins Chemical Structure's domain as before, by `(locus_tag, domain_nr)` with the coordinate check. For a domain whose source gave no sequence, so no place in the protein (f-BGM's gene span), it joins **only when the protein holds exactly one A domain both for PARAS and for Chemical Structure**, and the call records `join_method` `funsuite-heuristic:paras-single-a-domain-join`. Otherwise no call is joined and the warning says why (not "no protein sequence"). PARAS's own algorithm is unchanged and nothing downloads.

## Outcome

### What changed

- `chemical_structure.py`: `RIPP_HUNTER_NO_ANTISMASH_REGION_REASON` (CHAMOIS's text, a test keeps the three equal) and, in `_partial_record`, the skip on `antismash_region_search(...).antismash_predicted_nothing` with no region; the failure branch is unchanged for every case the search does not prove. `GenbankProteins` reads the gene's `/translation` from the GenBank BGC Mining wrote beside the report (once per sample, in the PARAS pre-pass of `process_sample`; named by `in_p.with_suffix(".gbk")`, so layout 1 and 2 alike), `ChemicalStructurePredictor._paras_proteins` adds it to the harvest's proteins, and `ParasRunner._join` joins a domain with no sequence of its own only when the protein holds exactly one A domain for PARAS and for Chemical Structure (`PARAS_SINGLE_A_DOMAIN_JOIN`).
- `consolidation/genome_io.py` `read_gene_translations` / `GenBankHoldsNoRecord`: the reader moved out of `bgc_annotate/runner.py` (`_read_translations` now delegates to it, errors unchanged), so BGC Annotate and Chemical Structure read a gene's protein the same way.
- Contract: `PredictorCall.join_method` (optional, left out when unset), `paras_domain.join_method`, `metadata.paras.domains_joined_single_a_domain` (only when nonzero): `models.py` -> `web/src/types/bgc.ts` -> `docs/data_dictionary.md` -> `dataIngestion.test.mjs`. An older report loads and is written back as it was.
- Web: nothing new is drawn for a skipped hunter (the readers already took the `skipped (` prefix: `structureToolState`, `step_status.structure_status`, decision 73); the core table prints `[joined by <method>]` beside a call joined by the single-A-domain rule (`structureRoute.ts` `joinMethod`); the domain table prints a dash for the producer's `N/A` signature code (`domainCalls.signatureCodeOf`), which the real f-BGM domain showed.
- Docs: `docs/chemical_structure.md`, `docs/data_dictionary.md`, `docs/features_and_rules.md` (CS-15, CS-16), `docs/web_app.md`, `CLAUDE.md`, `CHANGELOG.md`.

### Checked

- Every reader of `ripp_hunter_error`: the web (`toolStates.ts` `recordedMiss` / `isSkippedReason`, `rippCardShown` and `partialRouteReason` do not read the error), `step_status.structure_status` (a `skipped (` hunter is `add_not_asked`, so the tool is `not_requested` when every RiPP is skipped and its eligible items count only the others), the web job's "ripp" card (a skipped BGC adds no warning to its message), the CLI summary (warning counts). No change was needed beyond the producer.
- Live, on a scratch tree cut to BGC_040, BGC_042 and BGC_046 of the *Rickiella edulis* results (read-only symlinks to its GenBank and tool folders; 2 CPUs, 11 s): `funsuite chemical-structure --skip-bgc-map` ends `complete`; BGC_040 and BGC_046 record `skipped (no antiSMASH region: ...)` with no warning and keep FunBGCeX's call; the PARAS driver of `funsuite-paras` is asked about REDUTMP_054110's 1,424-residue protein from `bgc_mining.gbk` and calls its one A domain `2-aminoadipic acid` (0.883) with `join_method` `funsuite-heuristic:paras-single-a-domain-join`. The three real records are the `redulis` scenario of `chemicalStructure.scenarios.json` (golden counts in `stepStatus.golden.json`, which `tests/test_step_status.py` pins `step_status.py` to).

### Not done

- MASPR (`--engine maspr`, opt-in) still reads the harvest's proteins alone: the user's answer names PARAS.
- The Snakemake rule `chemical_structure` does not declare the GenBank as an input (as `bgc_annotate` does not); both read it beside the report.


### Test results

- Unit tier (`-m "not integration"`, once, under load from another agent): 13,503 passed, 3 failed. The two ctrl-c tests of `tests/test_starbase_batch.py` are the known timing flakes (they pass alone). The third was a real regression of my change, a stand-in `Paras` of `tests/test_chemical_structure.py` that lacked the new `note_no_protein` method; the stand-in has it now and the test passes.
- `ruff check src workflow tests`: 0. `npm --prefix web test`: 3,341 tests, 3,323 passed, 0 failed, 18 skipped (as on the base); `npm --prefix web run build`: ok. No workflow file or config key changed, so the Snakemake dry runs were not repeated.
- Mutants: 7 of the PARAS join, GenBank protein and header rules in `tests/test_chemical_structure_paras.py`, 4 of the skip rule in `tests/test_ripp.py`; each fails its guard.
