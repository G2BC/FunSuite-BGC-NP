# T457 · Three small audit items: eggNOG-mapper labelled a pre-release, a context-dependent DMATS role, README citations

**Status:** partly done (t745-t457-t733-backend-small-batch, this commit): items 1 (C18) and 3 (C24) are done and verified; item 2 (C22, the DMATS role) is the PI's and is NOT built (written in the board review of 2026-11-04, decision 77)

**Feature:** Audit follow-ups (labels and citations)

Docs + Python · effort S · depends on: the PI for item 2 · audit rows C18, C22, C24 of `docs/remediation/audit_2026-10-23/`

## Why and task

1. **C18.** eggNOG-mapper 3.0.0-beta6 is a pre-release by upstream's own word (`eggnog.py`'s docstring says so), but the version a run records and the
   web shows does not. Record it as MIBiG 5.0rc1 is (`5.0rc1 (pre-release)`: a label beside the version, in the run record and the summary).
2. **C22.** The DMATS role does not depend on context: on Af293 89 % of genes are E3 and none E4 (the audit's count, 2026-10-23). Decision 56 Q9.5
   leaves the rule to the PI (with T443 b, done). Ask the PI in the session of T348; build only what the PI decides.
3. **C24.** The audit found tools cited in `README.md` without their papers (2026-10-23; not re-checked in the board review). Check that each tool of
   `docs/third_party_licenses.md` has its citation in the README, and add the missing ones.

## Verify

`python -m pytest -m "not integration" -q -k eggnog` · `npm --prefix web test`

## Outcome

**Item 1 (C18), done.** eggNOG-mapper 3.0.0-beta6 is a pre-release by upstream's own word (the tag's release notes call it a beta "For testing"; its README says v3 "has not been officially released"; `docs/bgc_annotate.md` §18 item 1). `eggnog.release_label()` (`EMAPPER_PRE_RELEASE`) gives `3.0.0-beta6 (pre-release)`, the pattern of `kcb_mibig5.release_label`, and it is what a person reads: the run record's `tool_version` (`AnnotatorDescription.tool_version_label`, `recorded_version`, used by the two places the runner builds a single-tool `AnnotationToolRun`; so also `metadata.bgc_annotate.tool_runs` of the dataset and the manifest's `run.annotators`), the annotator summary's new `version_label` beside the bare `version`, the run log, `funsuite eggnog` (help, header and record `tool_version_label`), the pre-flight's `versions` and the setup download message. **Deliberately not changed:** the cache key (it holds the bare `tool_version`: a tree searched before is served, not searched again; a test compares the two keys), the chunk manifests, and every evidence row, because `AnnotationEvidence` requires the version in a row's `method` to be its own `tool_version` and the evidence id hashes it; so the web's evidence table still prints `eggNOG-mapper 3.0.0-beta6` for a row. README, `docs/bgc_annotate.md`, `docs/third_party_licenses.md`, `docs/data_dictionary.md` §8.F and CLAUDE.md say it.

**Item 3 (C24), done.** Every tool of `docs/third_party_licenses.md` §3.3 against the README's "Tool integration status & references" table: the 11 tools of Step 0 (geneML, Tiberius, Vipsania, Helixer with HelixerPost, ANNEVO, MetaEuk, miniprot, TSEBRA, EVidenceModeler, minimap2, GenomeTools) had no row, and the MEME Suite, Nextflow, MUSCLE and HMMER 2 had none either; 12 rows were added (one for TSEBRA and EVidenceModeler, one for minimap2 and GenomeTools, one for MUSCLE and HMMER 2). The 15 DOIs were taken from `docs/third_party_licenses.md` where it states them (the Step 0 tools) or are the tools' canonical papers (MEME Suite: Bailey et al. 2015, Nextflow: Di Tommaso et al. 2017, MUSCLE: Edgar 2004, HMMER 2: Eddy 1998), and **each was resolved against the Crossref API on 2026-11-07, the first author, year, journal and pages read from the record** (geneML Vader et al. bioRxiv 2026; Tiberius Gabriel et al. *Bioinformatics* 40: btae685; Vipsania Krieg et al. bioRxiv 2026, five authors, not the "Krieg and Stanke" of the licences file; Helixer Holst et al. *Nat. Methods* 23: 732-739, online 2025-11-24; ANNEVO Zhang et al. *Nat. Methods* 23: 740-748; MetaEuk Levy Karin et al. *Microbiome* 8: 48; TSEBRA Gabriel et al. *BMC Bioinformatics* 22: 566; EVidenceModeler Haas et al. *Genome Biol.* 9: R7; miniprot Li *Bioinformatics* 39: btad014; minimap2 Li *Bioinformatics* 34: 3094-3100; GenomeTools Gremme et al. *IEEE/ACM TCBB* 10: 645-656). The rows name the step by its function, not a number. Not done, on purpose: the About page (`AboutPipelinePage.tsx`, which the README says it keeps in sync) lists the five analysis steps' tools and has no Step 0 section, so the new rows are on the README alone and the README's sentence says so; adding a Step 0 section to the About page is a UI card. Perl, BioPerl, the CPAN modules and OpenJDK are libraries and runtimes, not tools of the pipeline, and have no row.

**Item 2 (C22), not built.** The DMATS role rule is the PI's (decision 56 Q9.5): ask in the session of T348 and build only what the PI decides.

**Verified.** `tests/test_annotation_eggnog.py` (the label, the unchanged cache key and rows, the help, the setup pins; 3 pins updated) and the other eggNOG, BGC Annotate and runner tests (505 passed); `npm --prefix web test` (3,177 passed, 18 skipped as before). Not run: a real eggNOG-mapper search (the label is a string; the cache key equality is tested).
