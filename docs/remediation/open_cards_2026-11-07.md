# Open cards, 2026-11-07

This file orders every open card of the board on `main` `6ab59956` (v0.2.1 recorded). It replaces
[`open_cards_2026-11-04.md`](open_cards_2026-11-04.md), which stays as history (its card texts, tiers and recommendations still hold where this
file does not change them). Status still lives in each task file's `**Status:**` line
(`grep -H -m1 '^\*\*Status:\*\*' docs/remediation/tasks/T*.md`). Nothing here is a new decision: the cards are only re-sorted by whether they can
run without the user or the PI.

## What changed since 2026-11-04

- **Done:** T306 (Phobius), T668 (setup asks which licensed tools), T657 (DeepTMHMM2 native on Linux), T443 part (d) (detector tiers), T665 and
  T495 part 1 (TCDB re-pinned, ENZYME checked), T662 (Snakemake cassis/icsbgc envs on Linux), T673 (setup falls back to the Zenodo record of the
  pinned data), T721 (export accepts the embedded curated drawing), T722 (release v0.2.1), and the whole virulence and resistance pack T677–T696
  (decisions 79–82) except T688.
- **New and still open:** T697 (parked by the user), T698 (host part waits for the recount), T700 (deferred to the next PHI-base pin), T718
  (item 1 waits for compute approval). T684 was withdrawn.
- **58 cards are open.** 29 of them, or parts of them, need nothing from the user or the PI and are ordered below; the rest wait for a decision,
  the PI, compute approval or the Linux host.

## Runs without you: three lanes now

Each lane is a chain: one card per agent, each card based on the previous card's branch, so the lane's last branch holds the whole lane. The lanes
touch different code; they are integrated on one branch, with the full gates, before a pull request.

| Lane | Order | Area | Why this order |
| --- | --- | --- | --- |
| **A** | **T441** part (a) → **T535** items 2–5 → **T512** part 2 → **T507** item 4 → **T510** | BGC Annotate's reference reading | T441 (a) is the hold-out mechanism every calibration needs (Tier 2, first); the four others read the same references and reading keys, so they follow it in one chain |
| **B** | **T444** → **T454** → **T469** part 2 → **T495** parts 2–4 → **T652** → **T667** | BGC Mining, Chemical Structure, EC and Step 0 follow-ups | correctness first (the MIBiG search's translation, the "core scaffold" wording), then the small follow-ups and the guide's duplicated sections |
| **C** | **T219** → **T421** → **T518** → **T456** → **T418** → **T210** → **T223** → **T224** → **T209** → **T208** → **T541** | Web | every card extends `frontendGuidelines.test.mjs`, so they go one at a time; keyboard and dialog defects first, then the track and the exports |

What each card does (efforts from the 2026-11-04 review: XS < half a day, S < 1 day, M 1–3 days, L 3–7 days):

| Card | What | Effort |
| --- | --- | --- |
| T441 (a) | `--holdout {none,species,genus}` and `--exclude-reference-taxon` for the reference databases (re-read, not re-searched), and T460's minimum-n rule in one place. Parts (b) and (c) wait for the PI and compute. | M–L |
| T535 items 2–5 | `self_match` / `conspecific_match`, `fs_level_independent` in the exports, the dashboard tiles, `funsuite refhits --tax-id` | M |
| T512 part 2 | Widen `mibig_compound_stems.yaml` (part 1 moved to T441) | S |
| T507 item 4 | The `7.` EC prefixes of `tcdb_transport_system` in the class map | S |
| T510 | The RiPP adaptation of the MIBiG label rule, from the entry classes `curated_bgc` holds | S |
| T444 | The MIBiG search's translation fallback honours `/codon_start` and `/transl_table`; each BGC's search status reaches the report | S |
| T454 | An untailored structure is a "core scaffold"; `wildcard_status` beside `structure_scope` (decision 56) | S–M |
| T469 part 2 | A per-domain fungal substrate reference read from `curated_bgc` | S–M |
| T495 parts 2–4 | `reconcile._consistent` on normalised ECs, CUPP's `0` serial, a preliminary EC's name | S |
| T652 | Step 0's `_host_of_site` reads the host model the site outweighed | S |
| T667 | `docs/gene_prediction.md` repeats four sections | XS |
| T219 | The fullscreen structure viewer becomes a modal `<dialog>` (T415's helpers) | S |
| T421 | The completion dialog under 400 px of height keeps its Close button | S |
| T518 | A negative SVG `<rect>` width at 320 px on the BGC page | S |
| T456 | `index.html` never cached; one scroll rule for BGC links | S |
| T418 | The CASSIS island names the prediction it draws | S |
| T210 | The scatter's popover is placed from the point on the screen | S |
| T223 | An exported SVG carries none of the page's interactive scaffolding | S |
| T224 | One PNG sheet, one header band | S |
| T209 | The genomic track pans by touch | S |
| T208 | Track 3's tool names on a phone canvas | M |
| T541 | The launcher's ConTP box (the home page must still fit one screen) | S |

## Runs without you: after the lanes

In this order, each on the integrated branch of the lanes it touches:

1. **T688 measurement 3**: FunVFPred on the *A. fumigatus* gold proteins, with the retrained forest that runs (T715); the environment and assets
   are installed on the Mac, and it needs no genome. Measurements 4 and 5 still wait for compute approval.
2. **T527** + **T436** items 2 and 3: a default annotator's "not requested" reason names its own switch (`runner.not_requested_reason`, now also
   the host-gated annotators' `host_gate_reason`), and the stale README sentence. Item 1 waits for your confirmation (see below), item 4 is a
   design choice.
3. **T448** + **T651**: the rest of the per-sample run manifest, and the commit in each step report. L + M.
4. **T457** items 1 and 3 (optional): eggNOG-mapper labelled a pre-release, the README citations.
5. **T300** last: old step numbers in log lines and help texts; it touches many files.

## Waits for you

| Card | What is needed | The card's recommendation |
| --- | --- | --- |
| T450 | Your go: locked environments in one batch make every host (the Mac and EBC) run `funsuite setup` once; the batch it waited for has ended. | after the two v0.2.1 re-runs |
| T718 item 1, T688 measurements 4–5, T441 (b)(c), T619, T647 | Compute approval (and, for T441 and T619, the PI's genome list and truth sets). | run them on the same held-out genomes |
| T588 | You run the three Step 0 goldens on the Linux host. | |
| T217 | A GenBank writer subclass, or keep Biopython's wrap and document it. | open |
| T330 | PTS extensions: A or B now, or a PTS truth set in T441. | open |
| T469 part 1 | The acid starter after module 1: leave it, reorder, or ask RAIChU's authors. | leave it |
| T587 | Protect a pool model the miniprot evidence defends? | keep A (as built) |
| T470 | Core slices for the two opt-in tools, or only carry the scope. | carry the scope |
| T436 item 1 | Confirm that, under decision 73, a listing cell names only a failed reconciliation's recorded cause and draws no "Not computed" sentence. | yes |
| T436 item 4, T213, T220, T221, T222, T211, T466, T467 | Small web design choices, each in its card. | in each card |
| ENZYME re-pin (not carded) | ExPASy published release 04-Nov-2026; setup reads the pinned 02-Sep-2026 files from the Zenodo record (T673). Re-pin and recalibrate, or keep the pin. | keep the pin until a reason to move |
| Zenodo record version 2 (not carded) | Its README was edited after `SHA256SUMS`, so `shasum -c` fails on `README.md` alone; fix it in a later version. Setup reads version 1 and is not affected. | |
| EBC (your side) | Re-run SSB002279.1 and SSB001884.1 with v0.2.1, and check T673's fallback once on the Linux host. | |

## Decided on 2026-11-07 (board decision 83)

T726's retry is said in the log only; the whole-sequence BGC stays a BGC for the two-allele test (T698); a shared record id is a self-match (T731
item 3); curated entries of the genome's own strain are retrieved when their genes are near-identical, other strains within the similarity thresholds
(new card **T737**, lane A, after T731); the benchmark hold-out also removes KnownClusterBlast hits (T731 item 4, lane A); T734: the strip's tabs open a page at the top (lane C); T698's host-assembly part is parked; T723's minimum n is 30 (lane A).

## State at the end of 2026-11-07

Every decision-free card of this file is built, in three pull requests to merge in order: **#503** (lanes A, B and C: T441 part a, T535,
T512 part 2, T507 item 4, T510, T731 items 1, 3 and 4, T737, T723, T444, T454, T469 part 2, T495 parts 2-4, T652, T667, T219, T421, T518,
T456, T418, T210, T223, T224, T739, T734, T209, T208, T541), **#504** (wave 2: T527, T436 items 2-3, T730 part 1, T736, T448, T651, T688
measurement 3) and **wave 3** (T745, T457 items 1 and 3, T733's aliasing, T729, T731 item 2, T746, T747, T300).

**Open and decision-free:** T748 (BGC Mining's toolchain record under Snakemake).

**Waits for the user** (each card states the options and a recommendation):

| Card | Question | Recommendation |
| --- | --- | --- |
| T737 | Keep the 3-gene floor, the supercluster cap and the backbone check under the own-strain rule? | keep all three |
| T742 | Pinch to zoom the genomic track (gives up the page's pinch-zoom over it)? | leave it |
| T730 part 2 | A-domain substrate calls for a class-only locus? | no |
| T436 items 1 and 4 | Confirm the listing cells' wording; a test hook for a real reconciliation failure? | yes; only if wanted |
| T441 | "The 95 % neighbours": as built (references >= 95 % identical to the genome's protein) or neighbours of the removed references (a setup search)? | as built |
| T300 follow-up | Should the "Step 0" prose (about 1,150 lines) say "Gene Prediction"? | your call |
| CUPP / ENZYME names (T495) | Read CUPP's `x.y.z.0` as `x.y.z.-`? Refuse preliminary ECs in product names? | leave both |
| T450, T217, T330, T469 part 1, T587, T470, T588, ENZYME re-pin, compute approvals | as in the table above | as above |
| Small web choices | T213, T220, T221, T222, T211, T466, T467 | in each card |

**Answered on 2026-11-07, evening (board decision 84):** every question of the table above. Being built: T330, T217, T470 and T748 (one branch);
T213, T220, T221, T211, T466, T467, T436 item 1 and T222 (one branch); then T750 (the supercluster split) with T587 (same-strain host models),
T450 with T751 (the ENZYME re-pin; every host runs `funsuite setup` once), and T752 (the "Step 0" prose) last, alone, because it touches most files.
Closed with no code: T441's neighbours (as built), T730 part 2, T469 part 1, T742, T436 item 4, T495 parts 3 and 4. T753 is the local CI runner (`scripts/local_ci.py`): GitHub Actions has no minutes left for November 2026. T754 (pin the specs with a `pip:` section) waits until after November. Next free card id: **T755**.

## Waits for the PI

T348 (class map; gates T282's role metrics), T386, T476 (the naming tables), T571, T535 item 6, T457 item 2, T282 (the gold set, with T441),
[`pi_review_virulence_resistance.md`](pi_review_virulence_resistance.md) (eight questions), the `proposed` / `auto` resource files, and one held-out
genome list with signed truth sets for T441 and T619.

## Parked, until you say go

T283, T287, T289, T290, T324, T697 (clinical antifungal-resistance markers), T698's host-assembly part (parked 2026-11-07 after the recount), T700 (with the next PHI-base pin), T537 items 2–3.

## Files several cards touch

- `web/src/tests/frontendGuidelines.test.mjs`: every lane C card, T436, T541.
- The reference-reading annotators and their reading keys: lane A (T441, T535, T512, T507, T510).
- `bgc_annotate/runner.py` `not_requested_reason`: T527 and T436 item 2.
- `workflow/envs/*`: T450 and T300's three comments, in one batch.
- `CLAUDE.md` and `docs/data_dictionary.md`: most cards; integrate the lanes on one branch.

Next free card id: **T750** (T723-T749 were taken or reserved by the work of 2026-11-07).
