# T523 · Apply the user's decisions of 2026-10-29 on T480, T475, T484, T485 and T500 (board decision 61)

**Status:** done (t523-apply-decision-61-bundle, off `294ba217`, two commits: the bundle and the correction that the analogue counts the entries below the floor; unit tier 7,596 passed, 127 deselected, 0 failed, ruff 0; web tests 1,864 passed / 18 skipped / 0 failed, web build ok; Af293 base-against-branch on the cached T484 tree with no tool allowed to run: 1,980 mibig_entry_similarity rows become 392, and status, analogue, alternatives and known_cluster of the mibig_analogue are equal in 53 of 53 BGCs, the three exports byte for byte the base's, report 20.6 to 15.7 MB; unverified: a web job end to end and a browser render (no web view reads the analogue; only a type and a source-scan test changed)). The answers on T475, T484, T485 and T500 are recorded, no behaviour changed for them

**Feature:** BGC Annotate · `reference_homology` (T480), naming (T475), `transcription_factors` (T484), `tcdb` (T485), KofamScan licence (T500) · annotation pack 2026-10-28 · decision bundle

Python · effort S-M · depends on: T480, T475, T484, T485, T500 (all built or written; this card changes one behaviour, T480's, and records four answers) · spec §17 item 13, §23 item 14, §29, §21 item 10, §15 item 12, §27.6 · board decision 61

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-29; board decision 61)

The user answered the five decision cards that were waiting for him. Quoted answers are his words; the rest is the orchestrator's
record of the option he chose.

1. **T480, option B.** A `mibig_entry_similarity` BGC row is kept only when **at least 2** of the BGC's genes are matched one to one to
   the entry's genes (`TOOL_DEFAULTS["bgc_annotate"]["mibig_entry_min_matched_genes"] = 2`). The annotator's summary counts what the
   floor leaves out. A one-gene row can never be eligible under T479's rule (a reference of at least 3 genes and at least 50 %
   one-to-one), so the chosen `mibig_analogue` of every BGC must not change.
2. **T475, option A.** The six proposed equivalent names of `resources/naming/uninformative_products.yaml` (`conserved hypothetical
   protein`, `putative uncharacterized protein`, `uncharacterised protein`, `predicted protein`, `unnamed protein product`, `protein of
   unknown function`) are decided: the file is `curation_status: decided`.
3. **T484, option A**, chosen by the user against the orchestrator's recommendation. `tf_superfamily_only_counts_as_dbd` stays
   **true**: a DNA-binding family of InterPro homologous superfamilies counts by itself. It is no longer "the PI's undecided switch".
   No behaviour change.
4. **T485, option A.** `tcdb_family_min_t_coverage` stays **0.40**, decided by the user as **provisional until T282 calibrates it**. (The
   user also gave a new transporter rule; that is card T522, not this card: P7 is untouched here.)
5. **T500, option A.** The KOfam profiles and `ko_list` stay a **default download** of `funsuite setup` with the printed KEGG notice
   (commercial users need KEGG's authorization). Still flagged for decision 13's public-release review.

## Why this card exists

Five cards ended with a question for the user: T480 (1,980 `mibig_entry_similarity` rows on Af293, 1,588 of them a single matched gene,
report 13.3 to 19.7 MB), T475 (the six names "for the user to confirm or trim"), T484 (the switch "the PI decides"), T485 (the 0.40 floor,
whose own acceptance it did not meet) and T500 (the KofamScan download). He has answered. One answer changes behaviour (T480); the
other four change the status of a text, a constant or a file and say so wherever the old wording ("proposed", "the PI decides",
"undecided") stands.

## Task

1. **T480 floor.** `TOOL_DEFAULTS["bgc_annotate"]["mibig_entry_min_matched_genes"]` = 2 (an integer of at least 1); `EntryRule` reads it
   and records it; `entry_rows` drops an entry with fewer matched genes than that; the summary says how many (BGC, entry) rows, entries
   and BGCs the floor left out, and per BGC; no new search, the cache and the cache key are unchanged.
2. **T480 proof.** A unit test over T479's rule: no (reference size, matched genes) with fewer than 2 matched genes is `true` or
   `borderline` under the defaults. On Af293 (cached rows, base `294ba217` against this branch): every BGC's `mibig_analogue` is
   byte-for-byte the same, and the new row count and report size are reported.
3. **T475.** `curation_status: decided`, the six names under `decided`, a version bump of the file (1.1.0), the loader accepts the
   result (`proposed` becomes optional and, when listed, must agree with `curation_status`), the spec §29, the T475 card and the code
   comments say decided.
4. **T484.** Record the answer in the T484 card, `TOOL_DEFAULTS`, `tf.py`, the spec §15 item 12 and §23, the data dictionary, README,
   `config/README.md` and CLAUDE.md. No behaviour change.
5. **T485.** Record the answer in the T485 card, the `TOOL_DEFAULTS` comment, spec §21 item 10 and wherever "T282 calibrates it" stands
   beside the number. No behaviour change, P7 untouched.
6. **T500.** A `## Decided` section in the card, its status `decided (option A ...)`; `docs/third_party_licenses.md` §3.4, `NOTICE`
   and spec §27.6 say it was decided and that the review of decision 13 stays open.

## Files

`src/funsuite_bgc_np/bgc_annotate/mibig_entry_similarity.py` · `src/funsuite_bgc_np/bgc_annotate/refhits.py` (one log line) ·
`src/funsuite_bgc_np/bgc_annotate/reconcile.py` and `runner.py` and `src/funsuite_bgc_np/consolidation/models.py` and `web/src/types/bgc.ts` (the correction: `judged_below_floor`) ·
`src/funsuite_bgc_np/defaults.py` · `src/funsuite_bgc_np/bgc_annotate/naming.py` ·
`src/funsuite_bgc_np/resources/naming/uninformative_products.yaml` · `src/funsuite_bgc_np/bgc_annotate/tf.py` ·
`tests/test_mibig_entry_similarity.py` · `tests/test_product_names.py` ·
`tests/test_pipeline_runner.py` · `tests/test_annotation_tf.py` · `web/src/tests/dataIngestion.test.mjs` · `docs/bgc_annotate.md` ·
`docs/data_dictionary.md` · `docs/third_party_licenses.md` · `NOTICE` · `README.md` · `config/README.md` · `CLAUDE.md` · the five cards

## Verify

```bash
python -m pytest tests/test_mibig_entry_similarity.py tests/test_product_names.py tests/test_annotation_tf.py tests/test_annotation_runner.py -q -m "not integration"
npm --prefix web test
```

## Acceptance

- Every Af293 BGC's `mibig_analogue` (status, analogue, alternatives, `known_cluster`) is unchanged; the Outcome gives the new row count and report size against 1,980 rows and 13.3 -> 19.7 MB.
- No file says "proposed" of the six names, "the PI decides" of the superfamily switch, "T282 calibrates it" without the user's answer, or
  leaves T500 undecided.

Commit: `feat(bgc-annotate): MIBiG 5 entry rows need 2 matched genes; record the answers on T475, T484, T485, T500 (T523)`

## Outcome

**What changed.**

- **T480 (behaviour).** `TOOL_DEFAULTS["bgc_annotate"]["mibig_entry_min_matched_genes"]` = 2 (a plain constant beside the other `mibig_entry_*`: no
  option, no config key; refused unless a whole number of at least 1). `mibig_entry_similarity.EntryRule` reads and records it;
  `entry_rows_with_left_out` (new; `entry_rows` is its first element) drops an entry whose maximum one-to-one matching pairs fewer genes, and the
  ranks count the rows kept; `derive_rows` adds `floor` to the annotator's summary (`rows_left_out`, `rows_before_floor`, `entries_left_out`,
  `bgcs_with_rows_left_out`, `rows_left_out_by_bgc`, a note) and `entries_with_a_row` beside `entries_with_a_pair` (now: before the floor); the
  run log has one line. No new search, the cache key and the vocabulary are unchanged. Tests: `TestTheFloorOnMatchedGenes` (9 tests: the
  default and its validation; one matched gene is no row and two are; the matching, not the hits, decides; a floor of 1 and of 3; the rank;
  **a row of one matched gene is never `true` or `borderline` for any reference size 1 to 60**; the floor removes no row that may name the BGC;
  the analogue is the same with and without it; the summary's counts), two runner tests (the default floor leaves the fixture's 61 one-gene
  rows out with no new search; the log line); the three runner tests that read the fixture's one-gene rows run with the floor at 1.
- **T475.** `uninformative_products.yaml` 1.1.0: `curation_status: decided`, the eight names under `names.decided`, `names.proposed: []`,
  `confirmed_by`; `naming.parse_uninformative_products` accepts `decided` or `proposed` and requires `decided` exactly when no name is
  proposed (`CURATION_STATUSES`). `tests/test_product_names.py` pins the eight names, the status and five new refusals.
- **T484, T485, T500 (records only).** The answers are written into the three cards, `TOOL_DEFAULTS` comments, `tf.py`, spec §15 item 12,
  §21 items 4 and 10, §9 and §27.6, the data dictionary, `docs/third_party_licenses.md`, `NOTICE`, `README.md`, `config/README.md` and `CLAUDE.md`,
  wherever "the PI decides", "T282 calibrates it" without the answer, or "flagged for card T500" stood. No code path changed.
- **Docs and contract.** Spec §17 item 13 (the floor, its proof and measurement), §23 item 14, §29; data dictionary §1.C, §8 (the feature type table and the report's metadata row) and §8.J1;
  `web/src/tests/dataIngestion.test.mjs` pins the constant and its dictionary mention. The first commit touched no contract (the summary is a
  free dictionary); the correction below adds `MibigAnalogue.judged_below_floor` (optional, so no old report is affected).

**Af293 (T480 floor).** Base `294ba217` and this branch, each a `cp -c -R` clone of the T484 cached tree, BGC Annotate with every tool forbidden
to run (`reference_homology` too: its cache hit), 40 s and 1.9 GB each (`$SCRATCH/T523/scripts/compare_trees.py`):

| | base | branch |
| --- | --- | --- |
| `mibig_entry_similarity` rows | 1,980 (1,588 of one matched gene) | **392** (exactly the base's rows with 2 or more matched genes, row for row but for the rank) |
| rows `true` / `borderline` | 22 / 2 | 22 / 2 (0 of the 1,588 dropped were eligible) |
| BGCs with a row / entries that are a row | 52 / 400 | 31 / 216 (184 entries are a row in no BGC) |
| `bgc_annotate.json` | 20.61 MB | **15.69 MB** |
| `evidence/reference_homology.bgc.tsv` | 3.23 MB | 0.75 MB |
| chosen `mibig_analogue` (status, analogue, alternatives) and `known_cluster` | | **equal in 53 of 53 BGCs** (13 from MIBiG 5, BGC_044 gliotoxin BGC0003307 at 100 % of 12 genes; 40 none eligible; `known_cluster` 13 `curated_match`, 39 `weak_similarity`, 1 `null`, as the base) |
| gene summaries | | 0 of 1,066 differ |
| BGC summaries, the three exports | | no field differs but the analogue's `judged` (52 BGCs: fewer rows) and the new `judged_below_floor`; the exports are byte for byte the base's |

**Correction (second commit of this card, the orchestrator's instruction).** The first commit let `known_cluster` go from `weak_similarity` to
`null` in the 18 BGCs whose only MIBiG 5 entries were one-gene ones, because the analogue judged only the rows that exist. The user's decision
was to drop the rows and COUNT them, not to change any BGC's status (`null` reads "not assessed" although the search ran). So the analogue now
counts them: `MibigAnalogue.judged_below_floor` (additive, `null` in a summary written before: "not recorded"), per source, from the summary's
`floor.rows_left_out_by_bgc` (`below_floor_by_bgc`; the runner hands it to `reconcile(mibig_below_floor=)`, which gives it to `choose_analogue`),
and the entries below the floor count as hits judged for `known_cluster`. Contract: `models.py` -> `web/src/types/bgc.ts` -> data dictionary
§8.E1 -> `dataIngestion.test.mjs` (which compares the field names), no vocabulary change (the 1.14.0 reserved for it was not needed). Re-run of the
Af293 A/B (`$SCRATCH/T523/scripts/compare_analogue.py`, a fresh clone of the T484 tree, 53 s, 1.9 GB): rows still **392**; `status`, `analogue`,
`alternatives`, `sources`, `eligible` and **`known_cluster` equal to the base in 53 of 53**; `judged + judged_below_floor` equals the base's `judged`
in every BGC and source (1,588 in 52 BGCs); the three exports **byte for byte** the base's (the one differing column of the first commit is
gone); 0 of 1,066 gene summaries differ; the fields of `mibig_analogue` that differ are `judged`, the new `judged_below_floor` and the `rule` text.
New tests: `TestTheEntriesBelowTheFloorAreStillJudged` (9), `TestTheRunnerKeepsTheWeakSimilarity` (3) and `TestTheBelowFloorCountMutants` (6: the
runner hands no counts, reconciliation ignores them, the analogue records but does not judge by them, the floor leaves out without counting, the
summary forgets the counts by BGC; each changes what the run says of a BGC whose only entries were below the floor, and each test also checks the
run still produced both summaries, so a mutant that breaks the run is not a pass).

`reconciliation_version` and the `reconciliation` metadata differ only by the naming list (version 1.1.0, `decided`, new sha256). The T480
integration test (`FUNSUITE_AF293_RESULTS`) passes on the branch tree.

**Verify.**

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_mibig_entry_similarity.py tests/test_product_names.py tests/test_annotation_tf.py tests/test_pipeline_runner.py -q -m "not integration"
npm --prefix web test
# the Af293 proof, on a tree whose reference_homology cache was built (the default floor of 2 makes the 392 rows; set 1 in TOOL_DEFAULTS to see the 1,980):
funsuite bgc-annotate results/GCF_000002655.1 --annotators antismash_harvest,context_ingest,reference_homology --cpus 4
FUNSUITE_AF293_RESULTS=results/GCF_000002655.1 python -m pytest -m integration tests/test_mibig_entry_similarity.py -q
```

**Left.** Nothing of the five decisions. T503 (the denominator) changes `mibig_entry_query_coverage_basis` in the same module and constant block; the
floor does not depend on it (one-to-one similarity is unchanged by the basis). The user's new transporter rule is T522's.
