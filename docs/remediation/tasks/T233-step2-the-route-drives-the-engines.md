# T233 · Step 2: the structure route drives the engines, `tractability_tier` becomes a derived alias, and T204's rule retires

**Status:** done (t233-step2-the-route-drives-the-engines, one commit on t229-step2-analog-hit-and-hint-smiles 8d11424, nothing pushed; verified: unit tier 3288 passed (T229 base 3268), the Step 2/RiPP/routing/pipeline-runner tests with RAIChU importable pass and the real-RAIChU integration tier of `tests/test_step2.py` passes (24 tests), ruff 0, `snakefmt --check` unchanged and `snakemake -n` ok, web 752 passed + 17 skipped and `npm run build`, headless Chrome renders of the BGC page Step 2 tab for every route type in both themes, and a real-data A/B on the 116 BGCs of the four samples (routes unchanged 1 / 20 / 18 / 27 / 10 / 40; alias 35 to 21 with the 14 BGCs the card names; 1 SMILES survives, demo BGC_008; every other key of every record `jq -S` byte-identical; surviving record, TSV rows and SVGs identical; RAIChU log line for BGC_008 only; Step 3 and Step 4 run on the new reports; `--engine antismash|maspr|raichu` and `funsuite maspr` follow the route; BGC-MAP run live on a synthetic whole copy of BGC_008); not verified: a web job and a Snakemake run end to end (both call `funsuite structure`), 320/390 px widths of the changed texts, BGC-MAP on a real whole SMILES (the four samples hold none from an `A_ASSEMBLE` route))

**Feature:** Structure routing

Structure routing phase 1d · effort L · depends on: T229 · spec: `docs/step_02_structure_routing.md` §3.2, §5.2, §7.3

**Order.** The cards of this feature merge in the order T227, T228, T229, T233, T234, T230, T235, T231, T236 (T226 is done; T232 waits for the user's go). This card is position 4 of 9 and depends on T229: start its worktree from the branch of T229 (or from `origin/main` once that card is merged).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

**D3** (`tractability_tier` is a derived alias kept until the next minor version (item 9): Tier A = assembled or partial, Bypassed = the rest), **D11** (RiPP is `A_PARTIAL`, core-peptide candidates only, no SMILES), **D12** (NRPS-like is `A_PARTIAL`, substrate only, no SMILES; the 13 stored one-residue SMILES disappear), **D14** (`SKIP` means no structure routing only), **D1** (nothing half-wired: this is the card that makes the route act), and the settled point that T204's iterative-PKS rule is subsumed (HR-, NR- and PR-PKS and the PKS part of a fused PKS-NRPS go to `B_HOMOLOGY`).

**Approved on 2026-10-08 (D18, the 29 answers; the list is in card T226) and implemented here:** item 5 (RAIChU runs only when the **locus** route is `A_ASSEMBLE`: in a mixed locus such as demo BGC_007 no engine runs on the `A_ASSEMBLE` cores), item 9 (the alias `tractability_tier` is derived and kept until the next minor version; the repository is 0.1.0 and has no tag), item 10 (this is the engine flip split from T228) and item 28 (a fungal RiPP is `A_PARTIAL` only with a precursor ORF, otherwise `REVIEW`, and the hunter keeps its core-peptide candidates).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, `docs/step_02_structure_routing.md` (the design; read the sections this card names) and the files the card lists. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. Rules that apply to every card: no downloads at run time; the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and old reports on disk must still load; `ruff check src workflow tests` stays at 0 findings.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-08, after T225)

After T228 and T229 every record carries a route, routing evidence, an analog hit and a hint, but the old `TractabilityGate` still decides the engines (`predict_bgc` returns a bypassed record before any harvest, `step2_structure_predictor.py:3356-3388`; the MASPR pre-pass `:2037-2038` and `:4013-4014`; the RiPP branch `:3390-3542`). This card, split from the user's T228, is the switch. Expected effect on the 116 BGCs of the author's host (the impact appendix under the approved mapping): Tier A falls from 35 to 21 (the derived alias: 1 `A_ASSEMBLE` and 20 `A_PARTIAL`), 14 BGCs leave Tier A and none enters it, 32 of the 33 stored SMILES go (16 whole, 16 fragments), 1 stays (demo BGC_008, a flagged fragment), and the 5 GCF BGCs that were Tier A only through a CoreFinder class become `SKIP` (D10).

## Task card

**T233 · Run the engines from the route, derive `tractability_tier`, retire the iterative-PKS gate and rewrite its tests** — L · spec §3.2, §5.2, §7.3 —

Files (10, plus the guide): `src/funsuite_bgc_np/step2_structure_predictor.py` (the engines follow the route; `TractabilityGate.route_bgc` becomes a thin wrapper over the router; the T204 metadata goes), `src/funsuite_bgc_np/consolidation/models.py` (report counts; `IterativePksEvidence` stays loadable for older reports and is no longer written), `src/funsuite_bgc_np/cli.py` (the summary line `cli.py:3031`), `tests/test_step2_iterative_pks.py` (rewritten as route tests: the 95 tests of T204 are replaced by the equivalents on the route), `tests/test_step2.py`, `tests/test_ripp.py`, `web/src/tests/frontendGuidelines.test.mjs` (the pins to `TractabilityGate.TIER_A_CLASSES` and to the guide's §2.1 to §2.3 sentences follow the new guide), `web/src/utils/bypassReason.ts` (only what that test needs; T231 does the rest), `docs/step_02_structure_prediction.md` (§2 rewritten), `docs/data_dictionary.md` (§7).

Do:
0. Check T229 merged and re-verify references.
1. Engine selection from the route: the antiSMASH harvest and Stachelhaus-NN for every NRPS core and every NRPS-like core; MASPR (when asked) only for cores that passed G1, G3, G4 and G6 and for `A_PARTIAL` NRPS-like cores (design section 5.2); RAIChU only when the locus route is `A_ASSEMBLE` (item 5: in a mixed locus no engine runs); BGC-MAP only on a whole SMILES (T113); the RiPP hunter keeps its core-peptide candidates and RAIChU's linear peptide goes (D11); nothing runs for `B_*`, `REVIEW` and `SKIP`.
2. `tractability_tier` is derived from `structure_route` in one place and `status` gets one display string per route (an old report keeps the three old strings); `tier_a_eligible_count` and `tier_a_bypassed_count` count the alias.
3. Retire `ITERATIVE_PKS_CLASSES`, `iterative_pks_evidence`, `bypass_metadata` and the web pins that read them; the rule's cases survive as route tests: every label spelling of `LABEL_TABLE` and every real cluster of `REAL` in T204's test file maps to the same decision it had (HR-PKS, NR-PKS to `B_HOMOLOGY`), and the cases T204 left Tier A (PR-PKS, PKS-NRPS, NRPS-PKS) now route as D5 and the card say.
4. Keep the "one code path" tests: the web `step2_command` and the Snakemake `EnsembleStructureStrategy` both shell out to `funsuite structure`; `predict_bgc`, `process_sample` and `predict_sample_with_maspr` all ask the router; no other module spells the labels.
5. Steps 3 and 4 are untouched: a record without a SMILES already gets nothing to classify (check this on the real output, do not assume it).
6. A/B on the four samples (below). Docs: the guide's §2 states the route as the gate, §2.3 what a record holds per route.

Verify:

```bash
python -m pytest -m "not integration" -q tests/test_step2_iterative_pks.py tests/test_step2.py tests/test_ripp.py tests/test_pipeline_runner.py
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
# A/B on the four samples (the harness of the next section; --skip-bgc-map in both runs, see the hazards of the protocol)
for s in NC_007199.1 NC_007198.1 Rickiella_edulis GCF_000585535.1; do
  fs "$S/src-base" structure "$S/base/$s" --skip-bgc-map --log-dir "$(mktemp -d)"
  fs "$WT" structure "$S/branch/$s" --skip-bgc-map --log-dir "$(mktemp -d)"
  for d in base branch; do
    jq -r '.predictions[] | [.bgc_id, .tractability_tier, .structure_route, (.predicted_structure_smiles // "-")] | @tsv' "$S/$d/$s/structures/step2_predictions.json" > "$S/$d-$s.tsv"
  done
  jq '[.predictions[] | select(.tractability_tier == "Tier A")] | length' "$S/base/$s/structures/step2_predictions.json" "$S/branch/$s/structures/step2_predictions.json"
done
```

Done when: the alias counts of the four samples equal the impact appendix's under the approved mapping (35 to 21: demo NC_007199.1 5 to 4, demo NC_007198.1 0, Rickiella_edulis 9 to 6, GCF_000585535.1 21 to 11), the SMILES that remain are exactly those of `A_ASSEMBLE` routes, no engine runs for another route (checked in the tool logs), every difference from the appendix is explained, and the Python and frontend gates pass.

Commit: `feat(step2): the structure route decides which engines run; tractability_tier is derived from it`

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

### What the four samples must show (the approved appendix, sections 2 to 5)

| Sample | Tier A before (T229 tip, today's gate) | Tier A after (the alias) | Stored SMILES (reports on disk) | SMILES after |
| :-- | --: | --: | --: | --: |
| demo NC_007199.1 | 5 | 4 | 5 | 1 (BGC_008, a flagged fragment) |
| demo NC_007198.1 | 0 | 0 | 0 | 0 |
| Rickiella_edulis | 9 | 6 | 15 | 0 |
| GCF_000585535.1 | 21 | 11 | 13 | 0 |
| **All** | **35** | **21** | **33** | **1** |

- The 14 BGCs that leave Tier A: demo 007199 BGC_007; Rickiella BGC_007, 027, 030; GCF BGC_003, 017, 019, 023, 027, 028, 041, 045, 052, 064. No BGC enters it.
- RAIChU runs for BGC_008 only (check the tool logs: no RAIChU line for any other BGC). The 32 stored SMILES that go are those of every locus that is not `A_ASSEMBLE`: 14 `A_PARTIAL` (the NRPS-like one-residue structures), 15 `B_HOMOLOGY` (13 fragments and the two whole siderophore structures of Rickiella BGC_027 and GCF BGC_019) and 3 `B_CLASS`. A re-run of the base build already drops the 11 fragments of the BGCs T204 bypasses (it keeps 22 of the 33), so compare the branch with the stored reports as well as with the base re-run. The RiPP records keep their candidates and have no SMILES.
- `route_counts` stays 1 / 20 / 18 / 27 / 10 / 40 (T228's table). Every difference from the appendix is explained in the Outcome.

## Outcome

Done on 2026-10-08. Branch `t233-step2-the-route-drives-the-engines`, one commit on `t229-step2-analog-hit-and-hint-smiles` (8d11424), nothing pushed. Guide: `docs/step_02_structure_prediction.md` §2 (2.1 the route as the gate, 2.2 what each route runs and records, 2.3 the web texts, 2.4 older reports); dictionary: `docs/data_dictionary.md` §7.B and §7.A; design: `docs/step_02_structure_routing.md` (status, Code row, §7.2, T233 row) and a new §11 in the impact appendix with the per-sample table below.

**What was built.**

- `structure_routing.py`: `EnginePlan` and `plan_engines(result)` (the one place that says which engines a locus route runs: `A_ASSEMBLE` assembles with RAIChU and queues BGC-MAP, `A_PARTIAL` asks the A-domain predictors for its NRPS-like substrates or runs the RiPP hunter, the other four run nothing beyond the evidence harvest); `RoutingResult.maspr_loci` (the NRPS line when G5 was reached, plus the NRPS-like cores of an `A_PARTIAL` locus); `tractability_tier_for(route)` (the alias, one place), `structure_source_for(smiles)`; `bypass_reason(result)` and `iterative_pks_evidence(cores, tool_predictions)` (T204's three metadata keys, now derived from the route evidence and kept only so the web's bypass note keeps naming who said "iterative PKS"). A core that the roll-up excludes (DMATS, PT, PPPS, primary) keeps its class route and does not count in the locus (`excluded_from_roll_up`).
- `step2_structure_predictor.py`: `predict_bgc` harvests the evidence first, routes, then dispatches (`_predict_routed` to `_assembled_record`, `_partial_record` or `_bypassed_record`); `process_sample` harvests everything up front and the MASPR pre-pass asks only the cores the route allows (`_maspr_loci_for`); G5 reads the A-domain calls lazily (`RoutingInputs.a_domains`) only when G1, G3, G4 and G6 pass, and under MASPR it asks MASPR for the line first; `TractabilityGate` is reduced to the three `status` strings and the retired T204 reason text (`ITERATIVE_PKS_CLASSES`, `route_bgc`, `bypass_metadata` are gone). `predict_sample_with_maspr` (`funsuite maspr`) and `--engine maspr` use the same function. If the router itself raises, the BGC is bypassed with a recorded reason and a warning, and no engine runs.
- `models.py`, `bgc.ts`, `data_dictionary.md`: `structure_source` (`assembled` | `none` | null for an older report); `tractability_tier` documented as the derived alias (kept until 0.2.0); `a_domains` of an `A_PARTIAL` NRPS-like core are flagged `low_confidence`; `IterativePksEvidence` documented as derived. All other keys and `status` spellings are unchanged.
- `cli.py` (labels `routed: ...`, a route-count progress line, the `maspr` help and messages), `server/pipeline_runner.py` (SVGs embedded only for an assembled record, the tractability card text, the RAIChU card counts the BGCs routed to assembly, the hunter count by engine name), `workflow/scripts/strategies/structure_strategies.py` (docstring).
- Web, wording only (no new UI): `BypassedNotice` ("Step 2 bypassed this cluster" for a routed record, "The Tractability Gate bypassed..." for an older report), `utils/step2Record.ts` (four strings that were false for a routed record, see below), `RippPrecursorViewer` ("The RiPP precursor hunter did not run for this cluster." when it did not; the product note in its own paragraph), `TractabilityFunnel` description, the Help and About pages (the statements that PKS clusters are Tier A and that a gate runs first). `utils/bypassReason.ts` stays the only reader of `structure_route` in the web (a test pins it).

**Real-data A/B** (`funsuite structure <copy> --skip-bgc-map` in `funsuite-raichu`, `PYTHONPATH` the tree under test with `__file__` asserted, base = `git archive` of 8d11424, read-only scratch copies; each sample takes 0 to 3 s):

| | demo 199 | demo 198 | Rickiella | GCF | all | the card |
| :-- | --: | --: | --: | --: | --: | --: |
| BGCs | 9 | 1 | 39 | 67 | 116 | 116 |
| `tractability_tier` Tier A, base to branch | 5 to 4 | 0 to 0 | 9 to 6 | 21 to 11 | **35 to 21** | 35 to 21 |
| BGCs that leave Tier A / enter it | 1 / 0 | 0 / 0 | 3 / 0 | 10 / 0 | **14 / 0** | 14 / 0 |
| SMILES stored on disk before | 5 | 0 | 15 | 13 | 33 | 33 |
| SMILES of a base re-run (T227-T229 build) | 4 | 0 | 7 | 11 | 22 | |
| SMILES of the branch | 1 (BGC_008, a flagged fragment) | 0 | 0 | 0 | **1** | 1 |
| `structure_route` equal to the base | 9 of 9 | 1 of 1 | 39 of 39 | 67 of 67 | 116 of 116 | |

Routes: `A_ASSEMBLE` 1, `A_PARTIAL` 20, `B_HOMOLOGY` 18, `B_CLASS` 27, `REVIEW` 10, `SKIP` 40 (T228's table). The 14 that leave are exactly the card's list (demo BGC_007; Rickiella BGC_007, 027, 030; GCF BGC_003, 017, 019, 023, 027, 028, 041, 045, 052, 064). Of the 33 SMILES on disk, 11 are already gone in a re-run of the base build (T227's wildcard rule), and the branch drops 21 of the remaining 22. By branch route the 33 on disk were `B_HOMOLOGY` 15 (13 fragments and the two whole siderophores of Rickiella BGC_027 and GCF BGC_019), `A_PARTIAL` 14, `B_CLASS` 3 and `A_ASSEMBLE` 1; only the last survives. Engines: the log of the branch run has `RAIChU synthesized 1 chemical structure(s)` for demo BGC_008 and no RAIChU line for any other BGC of the four samples; each BGC logs `structure route R, <plan>` (for example `BGC_007 (NRPS): structure route B_CLASS, no engine runs (the evidence harvest only)`).

**Byte identity, base against branch** (`jq -S` of `structures/step2_predictions.json`, `created_at` and the copy's root normalised): with the keys the route changes deleted (`tractability_tier`, `status`, `a_domains`, `predicted_monomer_sequence`, `predicted_structure_smiles`, `predicted_structure_cyclic_smiles`, `structure_completeness`, `raichu_pathway_svg`, `raichu_product_svg`, `raichu_details`, `bgc_map_match_score`, `method`, `structure_source`, `metadata`) and the report-level `tier_a_*_count`, `metadata` and `specificity_tsv_path`, **every other key of every record is identical on all four samples**, and so are the report-level keys (`total_bgcs`, `route_counts`, routing provenance). The one surviving `A_ASSEMBLE` record (demo BGC_008) is identical but for the new `structure_source`; its rows of `stachelhaus_nn_predictions.tsv` are byte-identical, its pathway SVG is byte-identical and its product SVG is identical after normalising the date and matplotlib clip ids. The branch TSV rows are a subset of the base's (0 rows only in the branch; 3, 7 and 10 rows of the dropped BGCs only in the base, for demo, Rickiella and GCF).

**Other runs on the real demo (`NC_007199.1`).**

- `--engine antismash`, `--engine raichu`, `--engine maspr`: the same `structure route R, <plan>` lines and the same records' routes. `--engine maspr` asked MASPR for 6 sequences and 9 conditional follow-ups (the line of BGC_008 and the NRPS-like cores of the `A_PARTIAL` loci; nothing for BGC_007, whose locus is `B_CLASS`).
- `funsuite maspr results/<sample> --k 5` (standalone) asks for the same 6 sequences and writes the same file as the engine mode does.
- BGC-MAP: `funsuite structure` without `--skip-bgc-map` queues it only on a whole SMILES: for demo BGC_008 the log says `BGC-MAP not run ... incomplete structure: the SMILES has 1 wildcard atom(s)`. No BGC on the four samples had a whole SMILES from an `A_ASSEMBLE` route at T233 (since T238, decision D19, BGC_008's headline is whole: it takes the first call RAIChU can draw, so BGC-MAP is exercised on a real whole structure), so the scorer was exercised on a **synthetic** copy of the report in which BGC_008's SMILES was replaced by a whole structure (scratch only): the live BGC-MAP driver scored it 0.3259 (about 7 GB of memory for one region). This checks the wiring, not a result on a real whole structure.
- Step 3 (`funsuite classify -i ... --skip-bgc-mac --skip-npclassifier --skip-classyfire`) and Step 4 (`funsuite bioactivity -i ... --skip-admet-ai`) ran on the branch reports of all four samples: a record without a SMILES gets nothing to classify (item 5), the one fragment is withheld (`1 partial structure(s) with a wildcard atom: sent to no service`). NP-Classifier, ClassyFire, BGC-MAC and ADMET-AI were skipped (network or heavy envs), so their scoring of a SMILES is not re-checked here.

**Rendered check** (headless Chrome 154 via CDP on a copy of the build, `funsuite view` on scratch ports, 1280 px, light and dark; the demo's BGC page Step 2 tab for `A_ASSEMBLE` BGC_008, `A_PARTIAL` NRPS-like BGC_003, `A_PARTIAL` RiPP BGC_002, `B_CLASS` BGC_001 and the mixed BGC_007, `REVIEW` BGC_005, `B_HOMOLOGY` iterative PKS (Rickiella BGC_003/007/027), `SKIP` (demo 198 and Rickiella BGC_008) and a record of an older report with the Tractability Gate's `metadata`). Findings: the texts the old build wrote for a gate were **false** for a routed record in four places and were reworded (nothing else changed, no new component): (1) "Bypassed by the Tractability Gate" over a record that the router bypassed; (2) the empty ribbon, domain table and BGC-MAP card saying that "no prediction/specificity predictor ran" for a mixed locus such as BGC_007, where the harvest and the G5 read of the A-domain calls had run; (3) the RiPP card saying that "no motif supported a core peptide" when the hunter had not run; (4) the Help and About pages saying that PKS clusters are Tier A and that a gate runs first. After the rewording every text on every route type was read against its record and is true; layout is unchanged in both themes. Not rendered: 390 and 320 px (the strings are one to two lines longer than before in three cards; the cards wrap, the existing width tests apply, but no screenshot at those widths was taken).

**Tests adapted, with the reason.**

- `tests/test_step2_iterative_pks.py` (rewritten): T204's `LABEL_TABLE` and `REAL` cases survive as route tests (HR-PKS, NR-PKS to `B_HOMOLOGY`; PR-PKS, PKS-NRPS, NRPS-PKS now route as D5 says), the evidence derivation, the record metadata, the one-code-path tests (the web `step2_command` and the Snakemake strategy shell out to `funsuite structure`; `predict_bgc`, `process_sample` and `predict_sample_with_maspr` all ask the router; no other module spells the labels) and "the alias is derived in one place".
- `tests/test_step2.py`: an autouse `routes_by_class` fixture gives a synthetic BGC (which has no region files to harvest) the route a real run would give it from its class (`tests/routing_testkit.py`), so the many engine tests keep testing the engine; `TestTheRouteDrivesTheEngines` and the MASPR route tests test the router for real on fabricated cores; the standalone-MASPR and CLI stub tests follow the new signatures.
- `tests/test_step2_route_engines.py` (new, 27 tests): `plan_engines`, a record per route, which engine runs per route, the excluded core, `maspr_loci`, `bypass_reason`.
- `tests/test_ripp.py`, `test_routing_evidence.py`, `test_routing_analog_hint.py`, `test_structure_routing.py` (`TestTheRecordFollowsTheRoute`), `test_pipeline_runner.py`: a RiPP is now `A_PARTIAL` with candidates and no RAIChU; a hybrid fixture is `B_HOMOLOGY`, so the tests that need an assembled line use a second NRPS copy.
- Web: `step2Record.test.mjs` (records NRPS_LIKE, RIPP_CANDIDATES, BYPASSED_ROUTED and the new strings), `frontendGuidelines.test.mjs` (T188 `groundsFindings` reads `_bypassed_record` and the mapping's routes; the T204 block runs on route-driven records and keeps an older-report record; T203 reads the builders; a new T233 block for the RiPP card, Help, About, the funnel and the types, each with a mutant that must fail), `dataIngestion.test.mjs` (the dictionary/type/model triple for `structure_source` and the alias, and `bypassReason.ts` as the only reader of `structure_route`).

**Decisions of this card, for the reviewer.**

1. *`status` keeps its three strings* (`Eligible - Processed`, `Eligible - RiPP Precursor Assembly`, `Bypassed - Non-tractable assembly line`), as the orchestrator's brief says ("existing spelling"); the card's "one display string per route" would have changed what an older report's reader and the web match on. The route itself is in `structure_route`.
2. *An `A_PARTIAL` record is `Tier A` / `Eligible`* (the alias is A_ASSEMBLE or A_PARTIAL, D3), with no SMILES and `structure_source: none`; `Tier A` therefore no longer means "has a structure": use `structure_source` or the SMILES.
3. *B_HOMOLOGY runs no A-domain predictor*, also for the NRPS module of a fused PKS-NRPS. Design §3.2's table lists "the NRPS module of a fused PKS-NRPS core (its `A_PARTIAL` contribution)" under `B_HOMOLOGY`; the brief says `B_HOMOLOGY` runs nothing beyond the harvest. I followed the brief. A follow-up card could add the A-domain calls of that module (see below). **Corrected by T237** (`docs/remediation/tasks/T237-step2-a-domain-calls-for-the-nrps-module-of-a-fused-pks-nrps.md`): the brief was narrower than the design and the user's decision, so the A-domain calls of the NRPS module of a fused PKS-NRPS core were missing; T237 adds them, in a `B_HOMOLOGY` locus (demo: `Rickiella_edulis` BGC_007).
4. *MASPR reads the route per core, but the A_ASSEMBLE decision is per line.* `maspr_loci` is the whole NRPS line when G5 was reached (so G5 may be decided from MASPR's calls, D17) plus the NRPS-like cores of an `A_PARTIAL` locus; a locus whose line fails G1/G3/G4/G6 never reaches MASPR. This is the reading of "only for cores that passed G1, G3, G4 and G6" at the level the gates are decided (all NRPS_MODULAR proteins are one group).
5. *If the router raises*, the record is bypassed with `metadata.reason` = "The structure route could not be computed, so no engine ran for this cluster" and a warning, rather than falling back to the class (no silent fallback).
6. *The spelling `HR_PKS`* (underscore) is not a mapping label, so it is an unknown label, where T204's normaliser folded `_` into a space and read it as an iterative PKS. The mapping's FunBGCeX label is `HR-PKS` (and the antiSMASH rules the approved mapping lists); those route `B_HOMOLOGY`. None of the four samples' consolidated reports holds an `HR_PKS`, `NR_PKS` or `PR_PKS` string.
7. *`structure_source` takes the values `assembled` and `none`* (design §7.2 had it as free text); it is derived from the SMILES in one function and is null in an older report.
8. *The older-report path is unchanged:* a record with no `structure_route` renders as before (the web test keeps one) and the stored reports of the three results trees load with the new models (Step 3 and Step 4 ran on them).

**Found in the approved documents** (not changed beyond the notes above; for the user).

- Card item 2 ("one display string per route") against the brief ("`status` strings keep existing spelling"): decision 1.
- Design §3.2 (A-domain calls for the NRPS module of a fused PKS-NRPS under `B_HOMOLOGY`) against the brief and the card's item 1 (A-domain predictors for NRPS and NRPS-like cores): decision 3 (resolved by T237).
- Design §7.2 lists `structure_source` as a free field of the route record; here it is a two-value literal on the Step 2 record only.
- Decision D12 and the design say "the 13 stored one-residue SMILES" of NRPS-like cores; the stored reports hold 14 SMILES on `A_PARTIAL` loci (counted by the branch route, above), which is also the number in this card's list. The difference of one was not traced.

**Not verified.** A web job and a Snakemake run end to end (both call `funsuite structure`, which was run for real; the `onstart` gate and the adapter were not changed, `snakefmt` and `snakemake -n` pass unchanged); widths of 390 and 320 px; BGC-MAP on a real whole structure of an `A_ASSEMBLE` route (none exists on these samples); NP-Classifier, ClassyFire, ADMET-AI and Deep-PK on a new report.

**Follow-up cards suggested** (task files not written; next free id T237): (a) A-domain calls (substrate only) for the NRPS module of a fused PKS-NRPS inside a `B_HOMOLOGY` locus, if the user wants design §3.2 as written (done: T237); (b) retire the `tractability_tier` alias and the three T204 metadata keys together with the web bypass note at 0.2.0 (phase 3 of the redesign); (c) a real whole-SMILES `A_ASSEMBLE` sample to exercise BGC-MAP in the A/B.

**Commands to run and test.**

```bash
conda activate funsuite-bgc-np
funsuite structure results/<sample> --skip-bgc-map            # the route decides which engines run; read the "structure route" log lines
jq -r '.predictions[] | [.bgc_id, .structure_route, .tractability_tier, .structure_source, (.predicted_structure_smiles // "-")] | @tsv' results/<sample>/structures/step2_predictions.json
funsuite maspr results/<sample> --k 5                         # MASPR for the cores the route allows only
funsuite structure results/<sample> --engine maspr|antismash|raichu --skip-bgc-map
funsuite classify -i results/<sample>/structures/step2_predictions.json -o results/<sample>/classification/step3_classification.json --skip-bgc-mac --skip-npclassifier --skip-classyfire
funsuite bioactivity -i results/<sample>/structures/step2_predictions.json -o results/<sample>/bioactivity/step4_bioactivity.json --skip-admet-ai
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web test && npm --prefix web run build
```

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found. Include the before/after table per sample (Tier A, alias, SMILES whole and fragment) and the list of BGCs whose engines changed.
