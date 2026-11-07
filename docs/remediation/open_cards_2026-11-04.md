# Open cards, 2026-11-04

**Superseded on 2026-11-07** by [`open_cards_2026-11-07.md`](open_cards_2026-11-07.md) as the order of work; this file stays as history.

This file orders every open card of the board. It replaces [`development_plan_2026-10-27.md`](development_plan_2026-10-27.md) (state of 2026-10-28)
and [`BACKLOG.md`](BACKLOG.md) (state of 2026-10-08) as the order of work; those two stay as history. Status still lives in each task file's
`**Status:**` line (`grep -H -m1 '^\*\*Status:\*\*' docs/remediation/tasks/T*.md`), and the user's answers of this review are board decision 77.

## How it was made

All 75 cards that were not `done` on `main` `b2695045` (v0.2.0, 2026-11-04) were read whole and checked against the code: whether the files,
functions and fields they name still exist, whether the defect is still there, and whether a later card built it. Five reviewers worked read-only,
by area, and the claims that changed a priority were checked again by hand. The user then answered which cards to close (decision 77).

- **23 cards closed.** Done by later cards: T232, T285, T496, T500, T533, T542, T543, T544, T545, T561, T568, T572, T608, T612, T621, T622.
  Superseded or not wanted: T214, T284, T286, T291, T337, T434, T646. Item 1 of T537 is closed too.
- **9 cards written.** Seven were named in the plan of 2026-10-27 and never got a task file (T441, T444, T448, T450, T454, T456, T457 keep the
  plan's ids); T667 was found in this review, and T668 records the user's rule for licensed tools (it replaces T306's item 3).
- **Folded into T441:** T460 (minimum-n reporting), T282's remaining scope (T282 stays open as its gold-set part), item 1 of T507, part 1 of T512
  and item 1 of T535.
- **Rewritten or decided:** T588 is now a Linux check of the existing Step 0 goldens; T443 part (d) is detector tiers only; T306 installs Phobius
  from the user's licensed copy and T657 brings DeepTMHMM2 to Linux without containers, both required for the next release (the running batch
  stays without a transmembrane source, which the user accepts).
- **Every kept card whose text went stale** has a `## Board review (2026-11-04)` section saying what changed.

**61 cards are open.** Efforts: XS < half a day, S < 1 day, M 1–3 days, L 3–7 days, XL more. "Batch" marks what touches the curated-Starship
batch on the Linux host (v0.2.0, all 368 Starships, DeepTMHMM2 off) or a new install.

## Tier 0: the virulence and resistance pack (decision 79, high priority)

The Claude Science pack of 2026-11-04, imported as T677–T698 (decision 79; the pack's README, reviews and tables are in
[`claude_science_pack_2026-11-04/`](claude_science_pack_2026-11-04/README.md)). It adds 21 open cards (T684 is withdrawn) and closes T288. Its
base is `main` with the recovery of 2026-11-04 (T668, T657, T662, T665 and T495 part 1, whose pull requests had been merged into branches that
were already merged). Two lanes after one foundation branch; each lane is in order.

| # | Card | What | Effort | Waits for |
| --- | --- | --- | --- | --- |
| 0a | **T677** + **T689** | Foundation: `host_context` on every path; one vocabulary bump with every new feature type of both tracks; P6 rewritten; the decisions in `docs/bgc_annotate.md` | M | none |
| 0b | **T678**, **T691** | The two setup assets: PHI-base 4.19 in two host-track partitions; BUSCO odb12.2 class-level lineage datasets | M + M | none (parallel to 0a) |
| V1 | **T680** | `virulence_families`: curated Pfam / InterPro / MEROPS families read from rows the pipeline already writes | S–M | 0a |
| V2 | **T679** | `phibase`: virulence-phenotype homology transfer (never function) | M | 0a, T678 |
| V3 | **T681** | TargetP 2.0 as a licensed tool (T668's rule); the secretion class gates strength, never existence | M | 0a; your TargetP copy for the live check |
| V3b | **T706** | TargetP on macOS through a linux/amd64 container, the licence file recorded, a pre-flight that refuses a program that cannot load | M | T681 |
| V4 | **T685** | Starship cargo position (genes and BGCs) on a Step 0 input | S–M | 0a |
| V5 | **T686** | Reconciliation P19, the gene `virulence` block, the contract, the exports | M–L | V1–V4 |
| V6 | **T682**, **T683** | EffectorP 3.0 (plant track) and FunVFPred (animal track), default and host-gated | M + M | V5 |
| V6b | **T715** | FunVFPred: the forest retrained from the MIT feature matrix as the default model (decision 81), the training set for T688's measurement 3, throughput | M | T683 |
| V7 | **T687** | Web: the virulence panel | M | V5; your answer on decision 73 |
| V8 | **T688** | Calibration: five measurements and the release gate | L + compute | V6; your compute approval for measurement 5 |
| R1 | **T690** | antiSMASH's Resfams `resistance` call as a bacterial AMR model hit at E5 | S | 0a |
| R2 | **T692** | `self_resistance`: the two-allele duplicated-core-gene test | M | 0a, T691 |
| R2b | **T701** | BUSCO: the eight fungal datasets of decision 80, a lean install, no BUSCO for a Step 0 run | S–M | T692 |
| R3 | **T693** | The curated fungal self-resistance target panel | M | R2 |
| R4 | **T694** | P6 in reconciliation, the BGC resistance-candidate block, the contract, the exports | M | R1–R3; after T686 (same contract places) |
| R5 | **T695** | Web: self-resistance and clinical resistance told apart | S–M | R4; your answer on decision 73 |
| R6 | **T696** | Resistance calibration: six measurements and the release gate | L + compute | R4; your compute approval |
| later | **T697**, **T698** | Clinical antifungal-resistance markers apart (licence first); the two-allele test against a Step 0 Starship's host assembly | M, M | your go; T692 |

## Tier 1: now

| # | Card | What | Effort | Waits for | Batch |
| --- | --- | --- | --- | --- | --- |
| 1 | **T665** + **T495** part 1 | Pinned upstream data no longer served: TCDB changed and `funsuite setup --tools tcdb` fails on a fresh host; the ENZYME pin (release 2026-09-02, one URL, no archive) will fail the same way when ExPASy moves. Decide both together, with one public archive (e.g. Zenodo) if archiving is chosen. | S–M | your choice: A, A′ or B (in T665) | every new install |
| 2 | **T306** + **T668** | T306: Phobius from your licensed copy, for the container and the native Linux route. T668 (replaces T306's item 3): `funsuite setup` first asks which licensed tools to use (DTU's tools, Phobius, possibly others), you give the licence files of each one chosen, and only a chosen tool is required. Both for the next release. | M + M | none: your Phobius 1.01 archive is available (T306 records its files) | no: the next release |
| 3 | **T657** | DeepTMHMM2 without containers on Linux. Required for the next release. | L | none | no: the next release |
| 4 | **T443** part (d) | Detector tiers (`multi_evidence`, `single_evidence`, `anchor_only`) replace the tool-count tier that every final output writes as `tier` ('High' is unreachable today). | M | none | the final outputs' `tier` |
| 5 | **PI session** | One session for T348 (class map), T386, T476 (naming tables), T571, T535 item 6, T457 item 2, the `proposed` / `auto` resource files (listed in T348's review note), and the held-out genome list and truth sets T441 and T619 share. | the PI's time | the PI | the roles and names in every output |
| 5b | **PI review of the two curated tables of the virulence and resistance submodule** | Eight questions with the options and a recommendation each, written out in [`pi_review_virulence_resistance.md`](pi_review_virulence_resistance.md): MEROPS S08 at family level, HsbA, KP4 and CVNH; the panel's two evidence types, its three unread exclusions and its matching basis; and the review of both tables. Every answer is a field of a YAML file. | the PI's time | the PI |

Items 2 and 3: with DeepTMHMM2 off and no Phobius, a run has no transmembrane predictor, so `tm_count` is null, transport roles are withheld or
flagged `tm_unchecked` and secretion is `topology not assessed`. The running batch is in that state, and the user accepts it for this run (2026-11-04):
its trees are not re-run. The next release must have a transmembrane source on Linux, which is what T306 and T657 give.

## Tier 2: scientific validity, after the batch

These need the PI's truth sets, compute you approve, or both. Run the three compute cards on the same held-out genomes.

| # | Card | What | Effort | Waits for |
| --- | --- | --- | --- | --- |
| 6 | **T441** (with **T282**) | The held-out benchmark (leave-own-species and leave-own-genus-out reference sets) and the calibration of every provisional number. Part (a), the hold-out mechanism and the minimum-n rule, needs no compute and can start now. | XL + compute (the plan's 2.5–4 h per genome and mode at the reduced profile: about 40–60 h for five genomes and three modes, an estimate) | the PI's list and truth sets; your compute approval |
| 7 | **T619** | Curated matching on the held-out genomes. S2's precision was 1/2 on Af293 against the revert floor 0.80 of D-C2. | M + compute | the PI's truth sets; compute |
| 8 | **T647** | f-BGM's calibrated absolute threshold for Step 0 inputs (f-BGM runs on every Starship). | L + about 30 h | your compute approval |
| 9 | **T535** items 2–5 | `self_match` / `conspecific_match`, `fs_level_independent` in the exports, the dashboard tiles, `funsuite refhits --tax-id`. | M | none |
| 10 | **T454** | An untailored structure is a "core scaffold"; `wildcard_status` beside `structure_scope` (decision 56). | S–M | none |
| 11 | **T444** | The MIBiG search's translation fallback honours `/codon_start` and `/transl_table`; each BGC's search status reaches the report. | S | none |
| 12 | **T510** | The RiPP adaptation of the MIBiG label rule, from the entry classes `curated_bgc` now holds. | S | none |
| 13 | **T512** part 2 | Widen the compound-stem list of the product-name test. | S | none |
| 14 | **T507** item 4 | The `7.` EC prefixes of `tcdb_transport_system` in the class map. | S | none |
| 15 | **T469** | Part 2: the fungal substrate reference from `curated_bgc`. Part 1: the acid starter after module 1. | S–M | part 1: your choice (recommended: leave it) |
| 16 | **T330** | The PTS1/PTS2 extensions: T282's gold set cannot measure them, so choose A or B now. | S | your choice |

## Tier 3: Linux, reproducibility, robustness

| # | Card | What | Effort | Waits for |
| --- | --- | --- | --- | --- |
| 17 | **T588** | Run the three Step 0 goldens (recorded on macOS) on the Linux host and record whether they hold. | S | you run the commands on the Linux host |
| 18 | **T662** | Snakemake's copies of the `cassis` and `icsbgc` environments build on Linux (a Linux twin spec, the `helixer_linux.yaml` way). | S–M | none |
| 19 | **T450** | Locked environments (`.pin.txt`) with every env-file change already owed (DIAMOND 2.2.8, the DeepLoc comment, T300's three comments, T662 if not merged). Every host runs `funsuite setup` once. | L | after the batch |
| 20 | **T448** + **T651** | The rest of the per-sample run manifest (what a CLI or Snakemake run asked for, versions, environments); the commit in each step report. | L + M | none |
| 21 | **T527** + **T436** item 2 | A default annotator's "not requested" reason names its own switch (one function, `runner.not_requested_reason`). | S | none |
| 22 | **T217** | GenBank exports read back a long unbroken qualifier with a blank (now five writers). | S | your choice: a writer subclass or document it |
| 23 | **T495** parts 2–4 | EC follow-ups: `reconcile._consistent` on raw ECs, CUPP's `0` serial, a preliminary EC's name. | S | none |
| 24 | **T652**, **T587**, **T667** | Step 0's host-of-site reading; the curation evidence check against pool models (recommended: keep A); the guide's four repeated sections. | S, S, XS | T587: your choice |
| 25 | **T457** | Optional: eggNOG-mapper labelled a pre-release, README citations (item 2 is the PI's). | S | none |
| 26 | **T300** | Old step numbers in log lines and help texts ("Step 2" now means BGC Annotate). Run it last: it touches many files. | M | the other cards merged |

## Tier 4: web polish and accessibility

Every web card extends `web/src/tests/frontendGuidelines.test.mjs`, so stack them or merge them one at a time. A star marks a small design choice
the card asks you for.

| Lane | Cards |
| --- | --- |
| Dialogs | **T219** (a keyboard user can Tab out of the fullscreen structure viewer; reuse T415's `<dialog>`), T421 |
| Genomic track | T208 (M), T209, T418, T518, T220\*, T221\* |
| Chemical-space scatter | T210, T211\* |
| Figure export | T223, T224 |
| SVG focus ring | T222\* |
| States and completion | T436 items 1, 3, 4\* (decision 73 narrows item 1), T466\* |
| Structure tab | T213\* (recommended: delete the header sentences) |
| Launcher | T541 (the ConTP box; check the home page still fits one screen) |
| Gene table | T467\* (is a detector-support column wanted in the one gene table?) |
| Server and routing | T456 (`Cache-Control` on `index.html`; one scroll rule for BGC links) |

All are S except T208 and T467 (M).

## Tier 5: parked, until you say go

T283 (a fungal SM-family HMM library; the PI curates seeds), T287 (Foldseek / ProstT5 / ESMFold; needs a GPU; with T684's evidence, the later 3D package), T289 (promoter motifs; the STREME question), T290 (FunOrder), T324 (a second gold-label source), T470 (the
opt-in CHAMOIS and BGC-MAC on the core; its review note proposes reducing it to the carried scope), T537 items 2–3 (one Fusarium isoform; MIBiG 5.0
final).

## What waits for you

| Card | Question | The card's recommendation |
| --- | --- | --- |
| T665 + T495 | Archive the pinned TCDB and ENZYME files (A), only TCDB's two changed tables (A′), or re-pin and recalibrate (B); and where. | A or A′ on a public archive |
| T441, T619, T647 | Compute approval (and the PI's list for the first two). | |
| T217 | A writer subclass, or keep Biopython's wrap and document it. | open |
| T330 | PTS extensions: A or B now, or a PTS truth set in T441. | open |
| T469 part 1 | Leave the acid starter as recorded, reorder modules, or ask RAIChU's authors. | leave it |
| T587 | Protect a pool model the miniprot evidence defends? | keep A (as built) |
| T470 | Core slices for two opt-in tools, or only carry the scope. | carry the scope |
| T213, T220, T221, T222, T211, T436, T466, T467 | Small web design choices, each in its card. | in each card |

## What waits for the PI

The PI session of Tier 1: T348 (gates T282's role metrics), T386, T476, T571, T535 item 6, T457 item 2, about a dozen resource files still
`proposed` or `auto`, and one held-out genome list with signed truth sets for T441 and T619.

## Files several cards touch

- `web/src/tests/frontendGuidelines.test.mjs`: every Tier 4 card.
- `workflow/envs/*`: T450, T662 and T300's three comments. One batch, or every host rebuilds twice.
- `bgc_annotate/runner.py` `not_requested_reason`: T527 and T436 item 2.
- The reference-reading annotators and their reading keys: T441, T535, T512, T507.
- `tcdb_db.py`, `enzyme_db.py`, setup: T665 and T495.

## Recorded, not carded

- `--paras-output` was never built (from T232).
- From the plan of 2026-10-28, not re-checked here: should an opt-in PARAS failure record and continue like Deep-PK (decision 53); the structure
  viewer's "Download SVG" saves the raw RAIChU file.
- T544's promised measurement of the truth splice dinucleotides is not traceable.
- The AGPL public-release review of decision 13, still open (the licences flagged for it include KOfam, MEROPS, TCDB and ConTP).

Next free card id: **T669**.
