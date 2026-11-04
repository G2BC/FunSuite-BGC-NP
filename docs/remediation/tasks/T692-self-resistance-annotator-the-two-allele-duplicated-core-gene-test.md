# T692 · The `self_resistance` annotator: the two-allele duplicated-core-gene test (R2)

**Status:** done (branch `t692-self-resistance-annotator`; the annotator, its wiring, docs and 32 new unit tests; live on Af293: chromosome 6 in 17 s / 1.7 GB, the whole genome in 158 s / 3.4 GB, 17 candidate genes in 14 of 53 BGCs; not verified: a Linux run, a web-job run through `funsuite view`, the real taxonomy path of `describe()` outside a fake)

**Feature:** BGC Annotate (Step 2) · resistance submodule · annotator `self_resistance` (default)

The criterion with the real track record, built natively from HMMER plus arithmetic on assets FunSuite
controls. It is the one piece of the ARTS/FunARTS method FunSuite can own outright.

## Why this card exists

Of FunARTS's criteria, the duplication-plus-proximity test is the one with published successes; the
known-resistance-model criterion is bacterial Resfams (T689 evidence 1–3) and the phylogeny criterion is not
implemented by FunARTS at all. Reproducing the duplication test from pinned assets gives FunSuite the useful
half without the 6.57 GB image, the antiSMASH 6 pin or the unversioned bundle.

## Evidence

- The two-allele formulation — a cluster-resident copy **plus** at least one out-of-cluster copy of the same
  conserved gene — is the form with the track record; FRIGG's 72 families use it (`resistance_review.md` §4.3).
- FunARTS's own strict recall of duplication-plus-proximity on its 13 fungal positive controls is **2/13**,
  with four misses attributable to the coarse `ascomycota_odb10` core set. That figure is the number to beat,
  and T691's class-level sets are the intended improvement.
- **This is not a reimplementation of a wrapped tool's core algorithm**: it is HMMER plus copy counting plus an
  interval test, and it carries `method: funsuite-heuristic:two-allele-core-duplication` accordingly (the
  project's rule 1).
- **Duplication is background in fungi.** Lineage-specific expansion of CYP51, SDH, HMG-CoA reductase and the
  transporter families means a copy-number threshold is crossed routinely for reasons unconnected to chemistry.
  Copy-number thresholds alone must not be used; the two-allele condition plus the recorded family is the rule.
- ARTS identified **undefined cluster boundaries** as a principal false-positive source, which is directly
  measurable and is T696 measurement 4.

## Task

1. Annotator `self_resistance`, default, running `hmmsearch` (HMMER 3.4) with the **lineage dataset's own
   per-model score cutoffs** against the sample's predicted proteome — the whole proteome, not only the BGC
   scope, because the out-of-cluster allele is the point.
2. New feature type **`self_resistance_candidate`** (owner: this card), gene scope, evidence class
   `genomic_context`. A row is emitted **only when the two-allele condition holds**: the gene is inside a
   consolidated BGC, it matches a BUSCO model above that model's cutoff, and **at least one further copy of the
   same model lies outside every BGC in the same assembly**.
3. `qualifiers` record, per row: the BUSCO model id, the lineage dataset and its version, the genome-wide copy
   count, the number of in-BGC and out-of-BGC copies, the bitscore of each, **the distance from the gene to
   the nearest region boundary**, and the BGC id. The boundary distance is recorded on every row so T696
   measurement 4 is computable from the output alone.
4. **`level_hint` E3, and the row never sets a role** (T689 D1/D3). It flags the **cluster**, not the gene: the
   gene keeps whatever role its own functional evidence gives it (commonly `tailoring`, `transport` or
   `housekeeping_likely`).
5. **A separate, weaker row for proximity without duplication.** A conserved single-copy gene inside a BGC with
   no second allele gets `feature_type` `bgc_colocation`, **E4**, recorded and never a candidate. This keeps
   the two signals distinguishable in the output instead of collapsing them.
6. **Single-sequence input (T689 D5).** On a Step 0 single-Starship input the out-of-cluster allele is not in
   the input. The annotator emits **no candidate** and records `not_assessable: single_sequence_input` in the
   tool-run record. The call is undefined, not negative, and the report must say which.
7. **No HGT / phylogenetic-incongruence criterion is implemented.** FunARTS does not implement it; in
   Pezizomycotina, and especially in Starship-bearing genomes, incongruence indicates **mobility rather than
   resistance**; and it would add RAxML, MAFFT, trimAl, ASTRAL and RANGER-DTL to the dependency surface for a
   signal with no fungal validation. The card records this as a decided exclusion.
8. **No domain-of-unknown-function mode** (FunARTS's): 369 MB of models producing candidates with no resistance
   evidence of any kind.

## Files

`src/funsuite_bgc_np/bgc_annotate/self_resistance.py`, `src/funsuite_bgc_np/bgc_annotate/runner.py`,
`src/funsuite_bgc_np/annotation_vocab.yaml`, `src/funsuite_bgc_np/defaults.py`,
`workflow/envs/self_resistance.yaml`, `workflow/scripts/adapters/self_resistance.py`,
`workflow/scripts/factory.py`, `src/funsuite_bgc_np/server/pipeline_runner.py`, `docs/bgc_annotate.md`,
`tests/test_annotation_self_resistance.py`.

## Acceptance

On a synthetic assembly with one BUSCO model present twice — once inside a BGC and once outside — exactly one
`self_resistance_candidate` row is written at E3 with both copy coordinates, the copy count and the boundary
distance, and the gene's role is unchanged; with the second copy removed, a `bgc_colocation` row at E4 is
written instead; on a single-sequence Step 0 input neither is written and the run records
`not_assessable: single_sequence_input`. Unit tests use a cut-down 20-model HMM set and run well under a second.

Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `npm --prefix web test`; `npm --prefix web run build` (web cards only).

## Board import (2026-11-04)

Imported by the board on 2026-11-04 (decision 79). The pack's provisional ids moved by ten, because T667 and T668 were already board cards: pack T682 is board **T692**, and every pack id in this file is the board's. The pack's README, the two reviews and the measured tables are in [`../claude_science_pack_2026-11-04/`](../claude_science_pack_2026-11-04/README.md); `effector_review.md` and `resistance_review.md` are the reviews the card cites.

The out-of-cluster allele needs the whole proteome of the assembly, while BGC Annotate's scope is the BGC genes (plus every Step 0 gene since T614). Read the assembly's proteins from the input the consolidation read (`genome_io`) and record the proteome's size and source in the tool run. On a Step 0 input the test is not assessable (D5); T698 plans the host-assembly test.

## Decided

(empty until the user decides)

## Outcome

Built 2026-11-04 on `vr-pack-wave2`. The annotator, `src/funsuite_bgc_np/bgc_annotate/self_resistance.py` (spec `docs/bgc_annotate.md` §33.7, `docs/data_dictionary.md` §8.J4).

**What it does.** Default, no switch. `describe()` picks the BUSCO odb12.2 dataset of the sample's lineage (the consolidated report's taxon resolved by `taxon_relation.TaxonResolver`, then `busco_lineages.select_lineage_for_taxid`; a fallback is recorded in the summary and in every row) and reads its `scores_cutoff`
and `lengths_cutoff`. `annotate()` reads **every protein of the assembly** from `consolidated/fungi_bgc_consolidated.gbk` (the complete assembly the consolidation read, translations kept; the scope has only the BGC genes) with the scope's own rules (first CDS of a locus tag: isoforms are
not copies), runs `pyhmmer.hmmsearch` of the dataset's profiles over it with HMMER's defaults (what BUSCO runs) and keeps each hit at or above the marker's cutoff. A gene of a BGC is a `self_resistance_candidate` (E3) when at least one further counted copy of its marker lies outside
every BGC, else a `bgc_colocation` (E4); both are `genomic_context`, method `funsuite-heuristic:two-allele-core-duplication`, and set no role, level, class or flag (a test compares the genes of a run with and without the rows). Each row records the marker and dataset, the lineage status, the cutoff, the length class, the
genome-wide copy count and the counts inside and outside BGCs, **every copy** (coordinates, strand, bit score, E-value, score fraction of the top copy, length class, identity to the row's gene, distance to the row's BGC) and, for each BGC, **the distance from the gene to the nearer boundary of the span**, which boundary, genes from the boundary and
core membership. On a Step 0 input (`metadata.input_from_step` = `gene_prediction`, new field `AnnotatorContext.input_from_step`) nothing is read or searched and the tool run is `not_requested` with `not_assessable: single_sequence_input: ... undefined, not negative ...`.

**How BUSCO's cutoffs are applied (read, not guessed).** BUSCO 6.1.0 `src/busco/busco_tools/hmmer.py` (GitLab `ezlab/busco`, commit `2494e27634`; tag 6.1.0 and head are the same bytes, sha256 `aaa518ae...`): `hmmsearch --domtblout --cpu 1` per marker with HMMER defaults; a target counts at a full-sequence bit score **at or above** `scores_cutoff`; odb12.2 length rule on `tlen`
(`lower = min(0.9 median, median - min(25, 2 smad), 0.8 qlen)`, `upper = 1.5 median`: complete / very large / fragmented); a gene is kept for one marker (best class, then best score); complete and very-large matches are the copies, a fragmented match is no duplicate. **Applied exactly: those four. Not applied: BUSCO's 85 %-of-the-top filter**
(`_remove_low_scoring_matches`), which would drop a diverged second allele, the very thing sought; `score_fraction_of_top` is recorded on every copy so T696 can measure what it would change. A decision for the user or T696: whether to apply it.

**Cache.** One chunk; raw files `proteome.tsv`, `hmmsearch_hits.tsv`, `search.json` kept under `raw/self_resistance/<chunk>/`. Cache key = dataset (name, release, version, md5, content digest, sha256 of `scores_cutoff`), pyhmmer, HMMER options, cutoff rule, sha256 of the consolidated GenBank. Reading key (T333) = the rule's constants, sha256 of
`lengths_cutoff`, the lineage choice, the BGCs and the scope. So a new constant or a re-consolidated BGC set re-reads the kept hits (`reread`) and runs no search. A scope that gains a gene searches again (the runner's cache is per protein).

**Wiring.** `bgc_annotate/__init__.py` import; `annotation_vocab.yaml` (`built: false` deleted, no version bump: 1.24.0 declared everything); `defaults.py` (`TOOL_DEFAULTS["self_resistance"]`, a `FIXED_SECTIONS` entry); `AnnotatorContext.input_from_step` + `runner.py` (one line); `workflow/rules/common.smk` (both tuples), `config/config.yaml` and the integration config (the list and a comment), `cli.py` help,
`web/src/utils/annotationRecord.ts` (`ANNOTATORS`). Pre-flight: `required_tools = (busco_lineages, taxdump)`. **Not made, on purpose:** `workflow/envs/self_resistance.yaml`, the adapter and the factory entry (T691 chose pyhmmer in the root environment; `tests/test_setup_busco_lineages.py` pins that no such env exists), and any HGT, phylogeny or DUF mode (items 7 and 8, decided exclusions, written in the module docstring and §33.6/§33.7).
Docs: `docs/bgc_annotate.md` (§4.1 rows, §8 table, §33 status and table, new §33.7), `docs/data_dictionary.md` (§8 tables, new §8.J4), `README.md`, `CLAUDE.md`, `config/README.md`, `docs/third_party_licenses.md` (BUSCO's MIT code is not used).

**Tests.** `tests/test_annotation_self_resistance.py` (32 tests, 1.5 s, with `tests/self_resistance_testkit.py`: a twenty-marker synthetic dataset of real pyhmmer-built profiles, 90-residue proteins, a fake taxonomy): BUSCO's length rule and assignment, the decision, the boundary context, the proteome rules, the search at and below the cutoff, **the card's acceptance** (one marker twice: exactly one E3 row with both copy
coordinates, the counts and the boundary distance, role unchanged; second copy removed: an E4 co-location; Step 0: neither, `not_assessable: single_sequence_input`), the lineage fallbacks, the cache and the re-read. Existing tests updated for the new default annotator (`test_annotation_runner.py`, `test_pipeline_runner.py`, `test_config_step_keys.py`, `test_workflow_patterns.py`, `test_virulence_resistance_foundation.py`: a `BUILT` set,
`web/src/tests/annotationRecord.test.mjs`).

**Live (Af293, scratch only; the older consolidated tree of 2026-10-22 in `~/Downloads`, read only; the BUSCO datasets installed by T691 in scratch; pyhmmer 0.12.3, 3 CPUs).** Chromosome 6 (1,248 proteins, 9 BGCs): 16.2 s of search, 17.1 s in all, peak 1.7 GB; 472 hits, **3 candidates in 2 BGCs, 27 co-location genes**. Whole genome (9,823 proteins, 8 sequences, 53 BGCs): 155.7 s of search, 158.4 s in all, peak 3.4 GB; 3,498 hits of 3,489 proteins at the cutoffs;
**17 candidate genes (15 markers) in 14 of 53 BGCs, 128 co-location genes**; 22 of the 145 rows within 1 kb of the BGC boundary, 14 at distance 0; no fragmented match. The candidates are the background the review warned of (an ABC transporter marker with 10 copies, beta-glucosidase, glucanase, Zn2Cys6 TF, kinase, ankyrin and acyl-CoA synthetase families) plus a beta-tubulin (AFUA_7G00250, BGC_047) and gliK (AFUA_6G09700) of the
gliotoxin region. A second run is served from the cache in 1.9 s, and a changed constant re-reads the kept hits in 1.9 s with no search. **A finding to carry to T695/T696:** OrthoDB's description of a BUSCO marker names the group and not each member; marker `320901at147545` is called "Large ribosomal subunit protein uL2" and its profile matches the gamma-glutamylcyclotransferase gliK (142.7 bits against a cutoff of 130.4, E 7e-46), so
a row's `feature_label` says `BUSCO marker <id> (OrthoDB group: <description>)` and no view may print the description as the gene's function.

**A latent defect this card exposed, fixed here.** `PipelineReporter.start_tool` names a tool's log file after the tool's name, and BGC Annotate's label lists every annotator it runs: with `self_resistance` the default list made `tool_01_annotation_runner_<18 names>.log` 258 characters, past the 255 bytes APFS and ext4 allow, and `funsuite bgc-annotate` failed with `OSError: File name too long` (seen as five unit failures). `reporting.LOG_NAME_MAX_CHARS` (120) now cuts a longer name (the hunk of T680's commit `742a5e5d`, applied byte for byte at the orchestrator's request so that the two lanes merge cleanly; `tests/test_reporting.py` has a test of the 18-name label); a name that fits is unchanged. Any card that adds a default annotator (T680 ...) needs it.

**Unverified.** A Linux or Intel Mac run; a web job through `funsuite view` (the web job's pre-flight list is tested with stand-ins, `tests/test_pipeline_runner.py`); the real `Taxonomy.open_installed()` path was exercised live (Af293 resolved to Eurotiomycetes) but the unit tests use a fake; the pre-flight verification of the datasets by `ensure_tool_ready` (T691's own tests cover it); a Starship (Step 0) tree run live (the not-assessable path is tested, not run on a real Step 0 tree).

**Follow-ups / notices for the orchestrator.** (1) A host that ran `funsuite setup` before T691 must run `funsuite setup --tools busco_lineages` (4.2 GB) before any BGC Annotate run, including a batch of Step 0 Starships that will record `not_assessable` anyway: the pre-flight lists the annotator's tools whatever the input. Decide whether a Step 0 job should leave the annotator out of its list. (2) The 85 % filter (above). (3) T694 reads these rows for the BGC block (`contexts`, `copies`, `orthodb_group_description`); T695's wording must not call a marker "essential" and must say not-assessable is undefined, not negative.

