# T441 · The held-out benchmark: leave-own-species and leave-own-genus-out reference sets, and the calibration of the provisional numbers

**Status:** in progress (part (a), the hold-out mode, done on branch `t441a-holdout-mode-and-minimum-n`; the minimum-n rule of T460 moved to card T723; parts (b) and (c) wait for the PI's genome list and truth sets and for the user's approval of the compute; T282 stays open; the user's answer of 2026-11-07, board decision 84: "the 95 % neighbours" stay as built, option A)

**Feature:** Validation (held-out genomes)

Python, benchmark · effort XL plus compute · depends on: T437 (done), T458 (done), T459 (done), T607 (done), T348 (the PI's class-map review, before any role metric) · spec: `docs/remediation/development_plan_2026-10-27.md` section 7, "Q8, T441: held-out genomes" (board decision 56)

## Why

The scientific assessment of 2026-10-23 named T441 (decision 56, Q8) and the plan ordered it, but its card text was never imported, so no task file
existed until this one. The code waits on it: these numbers are provisional "until T441" (or "T441 and T282") and none has been measured on held-out
data.

| Number | Where |
| --- | --- |
| The core extent's three constants (`min_detector_types`, `run_gap_genes`, `backbone_in_core`) | `defaults.py`, `TOOL_DEFAULTS["core_extent"]` (T443 b) |
| PARAS's vote-fraction floor 0.60 (the precision-against-vote-fraction curve) | `TOOL_DEFAULTS["substrate_selection"]`, `substrate_selection.py` |
| `starship_min_domain_coverage` 0.5 (Step 0 and BGC Annotate) | `TOOL_DEFAULTS["bgc_annotate"]` |
| The EC consensus (`ec_*`, `ec_consensus_min_families`, the family rows of `ec_depth_by_relation`, HIT-EC's `hitec_min_probability` sweep 0.4 / 0.5 / 0.7 / 0.9) | `TOOL_DEFAULTS["bgc_annotate"]`, `bgc_annotate/ec_calibration.py` |
| P18's product-name floors | `TOOL_DEFAULTS["bgc_annotate"]` (T476) |
| The MIBiG and FunBGCs entry-similarity numbers | `TOOL_DEFAULTS["bgc_annotate"]` (T480, T598) |
| miniprot's `lesion_min_fraction` 0.5 | `defaults.py` (T580), `gene_prediction/miniprot.py` |
| ConTP's `contp_max_distance` 0.55 (with T282 / T538) | `TOOL_DEFAULTS["bgc_annotate"]` |

`bgc_annotate/ec_calibration.py` says it outright: "T441 builds the held-out sets and T460 sets the minimum number of items a cell needs; neither is
built". This card holds what the board review folded into it: **T460** (minimum-n reporting, never carded), **T282**'s remaining scope (its gold set,
report and CI lock: T282 stays open as this card's gold-set part), **T507 item 1**, **T512 part 1** and **T535 item 1** (`--exclude-reference-taxon`).

Not in it: the curated-match validation (T607 built its hold-out modes on Af293; T619 runs them on the held-out genomes) and f-BGM's absolute
threshold (T647). Both use the same genomes, so run them together.

## The design decided in decision 56 (Q8)

- **Genomes** (the PI confirms the list; *F. fujikuroi* or *Alternaria* are alternatives, *A. niger* GCF_000002855.4 the reserve):
  *A. nidulans* FGSC A4 GCF_000011425.1 (227321), *A. terreus* NIH2624 GCF_000149615.1 (341663), *P. rubens* Wisconsin 54-1255 GCF_028828025.1
  (500485, the strain; 1108849 the species), *F. graminearum* PH-1 GCF_000240135.3 (229533), *B. cinerea* B05.10 GCF_000143535.2 (332648).
- **Leakage**: f-BGM, BGC-MAC/MAP and CoreFinder were trained on data that holds these genomes' clusters, so no clean evaluation of them is possible
  (say so in the report); the reference databases are the ones the hold-out modes clean.
- **Ground truth**: two classes, `experimentally_bounded` and `literature_gene_set`, never pooled unnamed; each cluster has a primary DOI, a locus-tag
  mapping and its class; a backbone-only cluster counts for recall only. The PI signs each genome's set.
- **Hold-out modes**: leave-own-species-out (LOSO) and leave-own-genus-out (LOGO) beside the production numbers. Filter Swiss-Prot Fungi, MIBiG, MITE
  and FunBGCs, and their neighbours at 95 % identity or more; do not filter TCDB or MEROPS. Search again (the audit's LOSO numbers are provisional).
- **Metrics** (T460): each stage has a statistic and a minimum n; below it the report prints "not assessed at this depth", never a number.
- **Reduced profile `calibration_reduced`**: antiSMASH, FunBGCeX, f-BGM, the consolidation, the KCB search, Chemical Structure's routing and
  predictors, `reference_homology`, `catalytic_integrity` run; eggNOG-mapper, DeepLoc, SignalP, CUPP, Deep-PK and CHAMOIS are off. About 2.5 to 4 h
  per genome (the assessment's estimate, not measured here).

## Task

Split it into commits (or cards, if a part grows beyond about ten files):

- **(a) The mechanism, no compute.** A hold-out mode for the reference databases: `--exclude-reference-taxon <taxid>` and a `--holdout {none,species,genus}`
  (CLI, Snakemake key, a reading key of the annotators whose rows read references, so a mode change re-reads kept DIAMOND tables where the code
  allows), built on T437's taxon relation and the 95 %-neighbour filter of the `<db>_benchmark` databases (`resources/refhits/leakage.tsv`); reuse
  `bgc_annotate/curated_holdout.py` (T607) rather than a second rule. The minimum-n rule of T460 in one place, read by every report.
- **(b) The runs.** After the PI's list and truth sets and the user's approval of the compute: production, LOSO and LOGO on each genome at the reduced
  profile; keep every run's tree for re-reading.
- **(c) The calibration.** One maintainer script per number under `tests/benchmark/`, each writing a JSON record that a unit test keeps equal to
  `TOOL_DEFAULTS` (the `resources/tcdb/floor_calibration.json` pattern of T538). A number moves only with the user's approval, and each moved number
  says what it changes on Af293 and on the held-out genomes.

## Acceptance

- `funsuite bgc-annotate --holdout species` on a tiny synthetic sample leaves every reference of the sample's species and its 95 % neighbours out, and
  the report records the mode (unit test, synthetic databases; AGENTS.md's Fast & Cheap Tests rule).
- A report cell under its minimum n prints "not assessed at this depth" (unit test).
- For each calibrated number: its record, its unit test, and a line in `docs/bgc_annotate.md` (or `docs/gene_prediction.md`, `docs/chemical_structure.md`)
  saying it is calibrated, on what and when; `provisional until T441` is removed from that number's comment and from `CLAUDE.md`.

## Outcome

### Part (a), the hold-out mode (2026-11-07, branch `t441a-holdout-mode-and-minimum-n`)

Built: `funsuite bgc-annotate --holdout {none,species,genus}` and `--exclude-reference-taxon <taxid>` (repeatable), the same two options on the standalone `funsuite refhits` (plus `--tax-id` for a `--fasta`,
which is also the genome-taxon half of T535 item 5), the Snakemake keys `bgc_annotate.holdout` and `bgc_annotate.exclude_reference_taxon` (in `BGC_ANNOTATE_CONFIG_KEYS`, checked at parse time, shipped as `none` and `[]`
in `config/config.yaml`), and the record `metadata.reference_holdout` of every report (`none` for production). Code: `bgc_annotate/reference_holdout.py` (new, pure), `refhits.py` (`hit_rows`/`search_rows`/`reading_parameters`/
`ReferenceHomology`), `curated_match_annotator.py`, `runner.py`, `cli.py`, the strategy, rule and script of Snakemake, `server/pipeline_runner.py` (job parameters only). Docs: `docs/bgc_annotate.md` §17 item 17,
`docs/data_dictionary.md` §8.J3a, `config/README.md`, `README.md`, `CLAUDE.md`. Tests: `tests/test_reference_holdout.py` (29).

How it works, and what it decided:

- **No second rule.** The taxon rule is T437's relation through T607's `curated_holdout.excluded_relations` (`species` R0-R2, `genus` R0-R3); the neighbour rule is the `<db>_benchmark` one
  (`refhits_db.BENCHMARK_NEIGHBOUR_MIN_PIDENT`, 95 %), applied to the genome's proteins: **the query is the held-out protein and a reference at >= 95 % identity to it is its neighbour**, whatever its organism.
  This reading of "their 95 % neighbours" needs no reference-to-reference comparison and no new compute; the alternative (neighbours of the REMOVED references, which needs a DIAMOND run of the removed set
  against the rest at setup) is stricter in one direction and looser in the other. The PI may prefer it: a change would be a setup step, not a mode.
- **Applied when the kept tables are read.** The hold-out is in `reading_parameters` only when asked for, so production's reading key and bytes are unchanged, a change of the mode re-reads the cached chunks
  (`ReferenceHomology.reread`) and runs no DIAMOND, and going back to `none` gives the production bytes (unit-tested). `raw/` is never filtered.
- **The limit that stays:** DIAMOND keeps 25 targets per query and database, so a re-read cannot backfill a reference that would now rank; `holdout.tally.queries_possibly_depleted` counts the queries whose table
  was full and lost a hit. For an exact hold-out part (b) should search again (the card said "Search again"); the mode already supports it (the cache key does not hold the hold-out, a fresh `raw/` would).
- **Refused, never run as `none`:** a genome with no resolvable taxon (CLI usage error when the report records neither `tax_id` nor organism; the annotator fails with the reason otherwise), a taxid the pinned
  taxonomy does not know, a hold-out without `reference_homology` in the run. A reference whose own taxon does not resolve is KEPT and counted (`hits_kept_taxon_not_assessed`).
- **A web job runs production** (decision 21): `metadata.parameters.bgc_annotate.reference_holdout` is `{"mode": "none", "exclude_reference_taxon": []}`; no launcher control, no request field.
- `curated_match` takes the mode as T607's own exclusion of the entries; the entry-similarity rows are derived from the held-out `ref_hit` rows; `p450`'s cache key already digests the rows it reads.

Not held out, and listed in every record (`not_held_out`): TCDB and MEROPS (by design), eggNOG-mapper, PHI-base, and **BGC Mining's KnownClusterBlast hits of MIBiG 4.0** (consolidation's `mibig_top_hit`,
`context_ingest`'s `mibig_hit` rows and the analogue reconciliation picks among them). The last one is a real leak for a held-out genome whose species has MIBiG entries: **part (b) must hold it out (or run
BGC Mining's search on a filtered KnownClusterBlast) before a held-out MIBiG or `known_cluster` number is quoted.**

Verified: the unit tier (see the commit), `ruff check src workflow tests`, `snakemake -n`, `snakefmt`. Not run: a live DIAMOND search of the installed databases with a hold-out (the unit tests use DIAMOND 2.2.8's real tables of
nine Af293 proteins and a synthetic taxonomy), and no held-out genome (part (b)).

### Moved to T723

The minimum-n rule of T460 (the second item of part (a) and its second acceptance line) is card T723: the hold-out mode alone already touched about twenty files (mechanical wiring through the CLI, Snakemake, the
web job and the docs), past the card's own limit. T723 holds what a read of the code found (the three places that have a minimum n or print a statistic below any) and the one number that needs the PI.

### Parts (b) and (c)

Unchanged: they wait for the PI's genome list and signed truth sets and for the user's approval of the compute. Part (b) should also decide the three things above (the neighbour reading, the search-again for an
exact hold-out, the KnownClusterBlast leak).

## Decided (the user, 2026-11-07, board decision 84)

The user's answer: "A". The hold-out's neighbour rule stays as built: a reference at least 95 % identical to one of the genome's own held-out proteins
is removed with the held-out taxon, whatever its organism (`refhits_db.BENCHMARK_NEIGHBOUR_MIN_PIDENT`, the `<db>_benchmark` rule applied to the genome's
proteins). The alternative (neighbours of the REMOVED references, a DIAMOND run at setup) is not built. Parts (b) and (c) still wait for the PI's genome
list, the truth sets and the user's approval of the compute.
