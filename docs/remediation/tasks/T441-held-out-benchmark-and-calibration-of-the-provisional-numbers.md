# T441 · The held-out benchmark: leave-own-species and leave-own-genus-out reference sets, and the calibration of the provisional numbers

**Status:** todo (written in the board review of 2026-11-04, decision 77; part (a) needs nothing; parts (b) and (c) wait for the PI's genome list and truth sets and for the user's approval of the compute)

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

*Written by the session that runs this card.*
