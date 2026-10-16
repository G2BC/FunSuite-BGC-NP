# T230 · Steps 3 and 4 carry the structure route and say why a compound-level value is absent

**Status:** done (t230-steps-3-and-4-carry-the-structure-route, stacked on t238 `9b0624e`; unit tier 3469 passed (base 3413), Step 2 to 4 tests with raichu site-packages 1165, ruff 0, web 760 + 17 skipped and the build, mutants 13/13; real A/B on the 116 BGCs, an older Step 2 report through Steps 3 and 4 and the ingestion test on two real merged datasets; not verified: BGC-MAC, ClassyFire and Deep-PK on real data (not run by rule), a Snakemake or web job end to end)

**Feature:** Structure routing

Structure routing phase 2a · effort M · depends on: T233 · spec: `docs/step_02_structure_routing.md` §3.2, §7.6

**Order.** The cards of this feature merge in the order T227, T228, T229, T233, T234, T230, T235, T231, T236 (T226 is done; T232 waits for the user's go). This card is position 6 of 9 and depends on T233: start its worktree from the branch of T233 (or from `origin/main` once that card is merged).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

**D1** (phase 2: carry the route into Steps 3 and 4 and the exports), **D14** (`SKIP` means no structure routing only: BGC-level tools, BGC-MAC, CHAMOIS and the bioactivity step, still run on `SKIP` loci). The compound-level rule is the existing one (T113): NP-Classifier, ClassyFire, the PIKAChU mass, ADMET-AI and Deep-PK see only a non-empty, non-partial SMILES.

**Approved on 2026-10-08 (D18, the 29 answers; the list is in card T226) and implemented here:** item 5 (only an `A_ASSEMBLE` locus has a SMILES, so on 115 of the 116 BGCs the compound-level values are empty and must say why), item 9 (the report still carries `tractability_tier`, the derived alias; this card reads `structure_route` and treats an older report without it as `null`) and D14 (`SKIP` is no structure routing only: BGC-level tools still run on the 40 `SKIP` loci).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, `docs/step_02_structure_routing.md` (the design; read the sections this card names) and the files the card lists. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. Rules that apply to every card: no downloads at run time; the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and old reports on disk must still load; `ruff check src workflow tests` stays at 0 findings.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-08, after T225)

Steps 3 and 4 do not read the tier: they read the SMILES (`None` for a bypassed record) and `structure_completeness` (`step3_chemical_classifier.py`, `step4_bioactivity_properties.py`; design section 3.2). After T233 most records have no SMILES (on the 116 BGCs 115 of 116 under the approved mapping: only demo BGC_008 keeps one; at T233 it was a flagged fragment, and since T238 (decision D19: the headline uses the first call RAIChU can draw) it is a whole cyclic tetrapeptide that Step 3 and Step 4 receive as any whole structure), and a record that merely lacks one says nothing about why: `metadata.withheld` exists only for a partial structure (T113), and a bypassed record has "nothing to withhold". A person reading the Step 3 or Step 4 table cannot tell "Class only" from "the SMILES was withheld". Step 4 has no BGC-level tool today (its bioactivity scores and targets are `null`), BGC-MAC and CHAMOIS read the region GenBank, not the Step 2 record, and Step 3's `funsuite_rule_based_class` comes from the consolidated class; none of that changes.

## Task card

**T230 · Carry `structure_route` and the reason into the Step 3 and Step 4 records and their TSVs** — M · spec §3.2, §7.6 —

Files (10): `src/funsuite_bgc_np/step3_chemical_classifier.py`, `src/funsuite_bgc_np/step4_bioactivity_properties.py`, `src/funsuite_bgc_np/consolidation/models.py` (`ChemicalClassification` and `BioactivityProperties`), `web/src/types/bgc.ts`, `docs/data_dictionary.md` (§8, §9), `web/src/tests/dataIngestion.test.mjs`, `tests/test_step3.py`, `tests/test_step4.py`, `docs/step_03_chemical_classification.md`, `docs/step_04_bioactivity_and_properties.md`.

Do:
0. Check T233 merged; re-verify references.
1. Step 3 and Step 4 read `structure_route` and `route_reasons` from the Step 2 record they already read, and write them on their own record (`structure_route`, `structure_route_reason`: the first reason code and its message). A Step 2 report without a route (older) gives `null`, never an inferred route.
2. A compound-level value left empty because the route has no SMILES says so in `metadata.withheld[<consumer>]` (`route <name>: no structure is predicted for this route`), in the T113 pattern and for the same consumers (`npclassifier`, `classyfire`, `molecular_weight`, `admet_ai`, `deeppk`); a partial structure keeps its own reason. Nothing is withheld for a BGC-level tool.
3. BGC-level tools run for every route, `SKIP` included: a test feeds a `SKIP` record through Step 3 and checks that BGC-MAC and CHAMOIS get their inputs and that `funsuite_rule_based_class` is unchanged.
4. TSVs: `chemical_classification.tsv` and `bioactivity_predictions.tsv` get a `structure_route` column appended at the end; every existing column keeps its place and name.
5. Dictionary and guides (`docs/step_03_*`, `docs/step_04_*`) say what the new fields mean, that Step 4 has no BGC-level tool today, and that the value is the Step 2 route and not a Step 3 or Step 4 judgement.

Verify:

```bash
python -m pytest -m "not integration" -q tests/test_step3.py tests/test_step4.py
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web ci && npm --prefix web test
# real data (the harnesses below): Step 2 of the merged backend first, then Steps 3 and 4 on the demo copy
fs "$WT" structure "$S/branch/NC_007199.1" --skip-bgc-map --log-dir "$(mktemp -d)"
fr "$WT" classify "$S/branch/NC_007199.1" --skip-bgc-mac --skip-npclassifier --skip-classyfire --log-dir "$(mktemp -d)"
fr "$WT" bioactivity "$S/branch/NC_007199.1" --log-dir "$(mktemp -d)"            # without --deeppk; ADMET-AI through FUNSUITE_ADMET_AI_ENV
column -t -s$'\t' "$S/branch/NC_007199.1/classification/chemical_classification.tsv" | cut -c1-200
```

Done when: every Step 3 and Step 4 record of the demo carries its route, an empty compound-level value names the route as its reason, a `SKIP` record still reaches the BGC-level tools, an older Step 2 report gives `null`, and the gates pass.

Commit: `feat(steps3-4): carry the Step 2 structure route and say why a compound-level value is absent`

## Real-data A/B this card must run (approved on 2026-10-08)

The four samples are the 116 BGCs of the author's host: the demo `NC_007199.1` (9) and `NC_007198.1` (1) under `~/funsuite-demo/results-full/`, `Rickiella_edulis` (39) and `GCF_000585535.1` (67) under `results/` of the main checkout. They are read only through copies; the expected figures are those of `docs/step_02_structure_routing_impact.md`.

### The harness

```bash
# Real-data harness. A scratch directory, read-only copies: never the main checkout, never ~/funsuite-demo itself.
# Step 2 runs in the funsuite-raichu env (T87). WT = this card's worktree. The base is the tip of the card this one depends on:
# `git archive HEAD` run in $WT BEFORE the card's commit (HEAD is then the base; use HEAD~1 after the commit).
WT=/path/to/your/worktree; PY="$HOME/miniforge3/envs/funsuite-raichu/bin/python"
S=$(mktemp -d) && cd "$S" && mkdir branch base
for d in branch base; do
  for s in NC_007199.1 NC_007198.1; do rsync -a "$HOME/funsuite-demo/results-full/$s" "$d/"; done
  for s in Rickiella_edulis GCF_000585535.1; do rsync -a --exclude cassis --exclude icsbgc "/Users/alexandre/Documents/work/dev/FunSuite-BGC-NP/results/$s" "$d/"; done
done                                          # cassis/ (14 GB) and icsbgc/ (1.3 GB) are left out; copy them if a run asks for them
git -C "$WT" archive HEAD --prefix=src-base/ | tar -x -C "$S"
fs() { PYTHONPATH="$1/src" "$HOME/miniforge3/envs/funsuite-raichu/bin/funsuite" "${@:2}"; }     # fs "$WT" structure ...   |   fs "$S/src-base" structure ...
norm() { jq -S "del(.created_at) | $2" "$1" | sed "s#$3#<ROOT>#g"; }                          # norm FILE JQ_FILTER ROOT: drops the run time, rewrites the copy's root
PYTHONPATH="$WT/src" "$PY" -c 'import funsuite_bgc_np; print(funsuite_bgc_np.__file__)'       # must print a path under $WT, else the main checkout's code would run
```

```bash
# Same harness as above, plus the root env for Steps 3 and 4 (it holds the funsuite package, ClassyFire's RDKit and the web server):
fr() { PYTHONPATH="$1/src" "$HOME/miniforge3/envs/funsuite-bgc-np/bin/funsuite" "${@:2}"; }    # fr "$WT" classify ...
export FUNSUITE_ADMET_AI_ENV="$HOME/miniforge3/envs/funsuite-admet-ai"                            # Step 4's ADMET-AI (T86); Step 3 needs the tool envs it runs: pass --skip-* for the rest
```

### What the data must show (the approved appendix, sections 4 and 5)

- 115 of the 116 BGCs have no SMILES: each record's `metadata.withheld[<consumer>]` names its route (`route <name>: no structure is predicted for this route`). Demo BGC_008 keeps a SMILES, a whole one since T238 (decision D19), so none of its compound-level values is withheld on account of the route or of a partial structure (its record carries `structure_alternatives`, among them the `4clBza` fragment, and Steps 3 and 4 read none of them); re-measure the expected counts of this card with that whole structure in the A/B.
- The 40 `SKIP` loci (36 in GCF_000585535.1, 3 in Rickiella_edulis, 1 in demo NC_007198.1) still reach the BGC-level tools: BGC-MAC and CHAMOIS get their inputs and `funsuite_rule_based_class` is unchanged (a test feeds a `SKIP` record through Step 3; on the demo, check `classification/` for BGC_001's neighbours that are `B_CLASS`).
- An older Step 2 report (the base build's file) gives `structure_route: null`, never an inferred route.

## Outcome

Done on 2026-10-09, one commit on `t230-steps-3-and-4-carry-the-structure-route` (base `t238-step2-top-k-within-the-cap-and-first-drawable-headline`, `9b0624e`). Backend, contract and docs only: no web component was added; one wording of an existing web summary was made true (below).

**What changed.**
- `src/funsuite_bgc_np/tool_scope.py` (new, pure): the scoping rule in one function (`reaches_compound_tools`: a non-empty, non-partial SMILES; the route is not an input), the route reason text (`route_withheld_reason`), `carried_route` (the route, the source and the first of `route_reasons` of a Step 2 record, a Step 3 record or a Step 1 `structure_prediction`; anything not documented is `None`, never an inferred route) and `count_route_withheld`.
- `models.py`: `ChemicalClassification` and `BioactivityProperties` gain `structure_route`, `structure_source` and `structure_route_reason` (the first `RouteReason`, unchanged: `code`, `gate`, `core`, `message`), default `None`.
- `step3_chemical_classifier.py`, `step4_bioactivity_properties.py`: the three fields are copied; a record whose route is known and is not `A_ASSEMBLE` and that holds no SMILES records `route <name>: no structure is predicted for this route` in `metadata.withheld` for the consumers that would have run (NP-Classifier and ClassyFire not skipped; the PIKAChU mass always, ADMET-AI not skipped, Deep-PK requested); both TSVs get `structure_route` and `structure_source` appended (`N/A` for an older report); the reports gain `route_counts` and `route_withheld`; the compound-level gating uses the one predicate. BGC-level producers are untouched: they never looked at the route and still do not.
- `web/src/types/bgc.ts` (types only), `docs/data_dictionary.md` (§8, §9), `web/src/tests/dataIngestion.test.mjs` (a T230 test and a conformance check on real output), the Step 2, 3 and 4 guides, the design (§1.3, §7.6, §8), the impact appendix (section 14), `README.md`, `CLAUDE.md`.
- Web wording: `DeepPkSampleSummary` said every withheld Deep-PK record was "a partial structure (a wildcard atom)", which is false for a route-withheld record; it now says "not sent (a partial structure with a wildcard atom, or a route that predicts no structure)" (`DeepPkProfileCard.tsx`, `deeppk.ts` comment, `frontendGuidelines.test.mjs`).

**Where the card or the brief and the approved design disagree, and what was done.**
1. Design §7.6 gave `structures/structure_routes.tsv` to T230; the card (and the design's own section 8) give it to T235. Not done here; the sentence of §7.6 is corrected.
2. The card says a `structure_route` column in each TSV; the brief of this run also asked for `structure_source`. Both are appended (the card's `Do 4` is a subset).
3. Empty cells: both TSVs spell "no value" `N/A` in every column (and their dictionary entries say so), so the new columns say `N/A` for an older Step 2 report, not an empty string.
4. The card's `route_reasons` field is one reason (the first). It is carried as the whole first `RouteReason`, not a joined string. It is not always the reason that decided the route (9 of the 116 BGCs): follow-up decision card T240. **Superseded by T240 (answered 2026-10-16, option 2): the record now carries the reason that decided the route (12 of the 116 BGCs differ from this first entry); this card's text is left as it was.**
5. **An old key moves.** The card's `metadata.withheld` for a route is the T113 pattern, and the T141 contract (the dictionary and `dataIngestion.test.mjs`, which checks real output) says a withheld value keeps its reason in `metadata.withheld` alone and not in `metadata.<service>_error`. So on the 115 route-withheld records `metadata.npclassifier_error` (`no predicted SMILES`) is replaced by `metadata.withheld.npclassifier`; this is the only old key that differs in the real-data A/B (Step 4: none). Keeping both would fail that check.
6. The old counters `npclassifier_withheld`, `classyfire_withheld`, `molecular_weights_withheld`, `admet_ai_withheld` and `deeppk_withheld` mean "partial structure" and the CLI and the web runner print them so; they still count partial structures only (the code now says so), and the route-withheld records are counted apart in `route_withheld`.

**Real data (the 116 BGCs; read-only copies; Step 2 of the T238 build once, then Steps 3 and 4 with the base build and the branch on the same Step 2 report).** Section 14 of `docs/step_02_structure_routing_impact.md` has the table. 116 of 116 records carry the route (1 / 20 / 18 / 27 / 10 / 40); 115 have their compound-level values withheld by route and demo BGC_008 reaches both steps (NP-Classifier `Cyclic peptides`, mass 399.45, and with ADMET-AI QED 0.4752, logP -0.277). Step 4 JSON identical to the base with the new keys deleted (0 lines differ), first 17 TSV columns identical; Step 3 identical but for the 115 moved `npclassifier_error` lines, first 18 TSV columns identical. The stored Step 2 reports written before the route existed (demo, `Rickiella_edulis`, `GCF_000585535.1`: 115 records) go through both steps with the new fields `null` / `N/A`, `route_counts` `{"not_recorded": N}`, no route reason, every other key identical to the base, and their partial structures keep their T113 reasons; the stored older Step 3 and Step 4 reports load with the new models. Step 4 reads the route from a Step 3 report, a Step 2 report and a Step 1 report with structures alike. The web build serves the branch output: the Step 3 tab says "NPClassifier was not asked: route B_CLASS: no structure is predicted for this route", and the Step 4 table shows the existing amber "Withheld" (reason as tooltip) in the MW column of the 8 BGCs without a structure.

**Not verified.** BGC-MAC and CHAMOIS on real data (BGC-MAC is never run in Step 3 here; a unit test feeds a `SKIP` record through Step 3 with BGC-MAC patched and through the CHAMOIS fake env and compares them with a record of an older report), ClassyFire and Deep-PK live (network), a Snakemake or web job end to end (no workflow or runner file changed; the runner calls the same `process_sample`), the pages in a mobile or dark render beyond the 1280 px light and dark screenshots.

**New card.** T240 (decision: which reason the record carries). Next free id T241.

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found.
