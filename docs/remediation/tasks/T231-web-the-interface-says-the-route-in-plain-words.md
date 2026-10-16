# T231 · Web: the interface says the structure route in plain words, and the five hard-coded `=== 'Tier A'` comparisons read the route

**Status:** done (t231-web-the-interface-says-the-route-in-plain-words, one commit on `origin/main` `f12ac72`, which holds the whole backend chain T227 to T242; web 809 pass + 18 skipped (base 761 + 18) and the build; unit tier 3599 passed; ruff 0; real data: the six counts of the approved appendix on all 116 BGCs, the reason that decided the route equal to Python's on 116 of 116, base against branch and an older report rendered at 1280, 390 and 320 px, light and dark, 0 horizontal overflow, 0 console errors. NOT verified: Firefox and Safari, a screen reader, a job run from the launcher; see Outcome)

**Feature:** Structure routing

Structure routing phase 3a · effort M · depends on: T235 · spec: `docs/step_02_structure_routing.md` §1.4, §3.1, §3.3, §7.3

**Order.** The cards of this feature merge in the order T227, T228, T229, T233, T234, T230, T235, T231, T236 (T226 is done; T232 waits for the user's go). This card is position 8 of 9 and depends on T235: start its worktree from the branch of T235 (or from `origin/main` once that card is merged).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

**D3**: the interface says plain words (Assembled, Partial, Homology analog, Class only, Needs review, Skipped), **not** "Tier"; `tractability_tier` is a derived alias kept until the next minor version (item 9) (Tier A = assembled or partial; Bypassed = the rest); **fix the stale Help entry "Tractability Tier B & C"** (`HelpPage.tsx:212`). D1: phase 3 is the web UI, a separate card merged separately.

**Approved on 2026-10-08 (D18, the 29 answers; the list is in card T226) and implemented here:** item 9 (the alias `tractability_tier` is kept until the next minor version, so the pages read it only for a report without `structure_route`, and the fallback is removed by a later card with the version bump) and item 10 (the phases stay separate cards: this is phase 3a, after the backend and the CLI, Snakemake and web-runner cards).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, `docs/step_02_structure_routing.md` (the design; read the sections this card names) and the files the card lists. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. Rules that apply to every card: no downloads at run time; the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and old reports on disk must still load; `ruff check src workflow tests` stays at 0 findings. `AGENTS.md`'s frontend rules apply to every line: dual-theme parity, contrast (4.5:1 text, 3:1 components), the focus-ring pair, `type="button"`, `<th scope>`, labelled controls, text at 12.33 px or more, truthful empty states and no mock data in the running app; `web/src/tests/frontendGuidelines.test.mjs` is extended for what the card adds, and the pages fit 390 and 320 px with no sideways page scroll.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-08, after T225)

The pages decide "has a structure" by comparing a string: `tractability_tier === 'Tier A'` in `TractabilityFunnel.tsx:21`, `BgcDataGrid.tsx:121`, `ChemicalStructureViewer.tsx:82`, `DiscoveryPage.tsx:129` and `VisualizerPage.tsx:144`, and `isBypassed()` (`web/src/utils/bypassReason.ts:114`) reads `'Bypassed'`. After T233 the alias widens (Tier A includes `A_PARTIAL`, which has no structure), so each of those places would show a "structure" that does not exist. The Help page's glossary also defines "Tractability Tier B & C" (badge "Iterative / Non-Modular", `HelpPage.tsx:212`), a tier no code ever produced, which collides with the reference card's "Tier B" (design section 1.4). The funnel names its stage `tier_a` (`TractabilityFunnel.tsx:50`). The Step 1 consensus tier (`High` / `Medium` / `Low`) is a different thing and keeps its name.

## Task card

**T231 · The interface words the route; the pages read `structure_route`, with the alias only for older reports** — M · spec §1.4, §3.1, §3.3, §7.3 —

Files (10): `web/src/types/bgc.ts`, `web/src/utils/structureRoute.ts` (new: the six words, the one-line reasons, the fallback from the alias), `web/src/utils/bypassReason.ts`, `web/src/components/discovery/TractabilityFunnel.tsx`, `web/src/components/explorer/BgcDataGrid.tsx`, `web/src/components/structure/ChemicalStructureViewer.tsx`, `web/src/pages/DiscoveryPage.tsx`, `web/src/pages/VisualizerPage.tsx`, `web/src/pages/HelpPage.tsx`, `web/src/tests/frontendGuidelines.test.mjs` (with a new `web/src/tests/structureRoute.test.mjs`).

Do:
0. Check T235 merged; re-verify the line numbers above.
1. `utils/structureRoute.ts`: one pure helper per question the pages ask (`hasStructure(prediction)`: the route is `A_ASSEMBLE` and a SMILES exists; `routeWord(route)`; `routeReason(prediction)`: the first recorded reason verbatim, no reason invented). A report without `structure_route` (written before T228) is read through the alias for the old two words, and nothing is inferred beyond that.
2. Replace the five comparisons and `isBypassed()` with the helper. The funnel's stages are named by the six words (counts from `route_counts` of the report, else counted from the records); the stage id `tier_a` goes.
3. The Help glossary: remove "Tractability Tier B & C"; add one entry for the six routes in plain words, each with its meaning from design section 3.1, in the dual-theme badge classes the file already uses.
4. No UI string says "Tier" for a route; the Step 1 consensus tier keeps its words. `frontendGuidelines.test.mjs` fails any `=== 'Tier A'` / `=== 'Bypassed'` comparison outside `structureRoute.ts`, any "Tier B" or "Tier C" text, and the old `DOCUMENTED_BYPASS_REASONS` pins that T233 left; it runs over mutated sources to prove the scan fails.
5. Truthful states: an older report shows the old words and a one-line note that it predates the routing; a dataset with no BGC shows `NoBgcNotice` as before.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
# data (harnesses below): Step 2 of the merged backend on the copies; $S/base keeps the older reports (the "older report" of the checks)
for s in NC_007199.1 NC_007198.1 Rickiella_edulis GCF_000585535.1; do fs "$WT" structure "$S/branch/$s" --skip-bgc-map --log-dir "$(mktemp -d)"; done
fr "$WT" view "$S/branch" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8231 --no-browser &     # stop it with kill; the older reports: the same with "$S/base" on port 8232
# open #/discovery (the funnel), #/bgcs (the grid), #/bgcs/BGC_008_NC_007199.1 (Assembled), BGC_003 (Partial), BGC_007 (Class only), BGC_005 (Needs review), #/help
# render at 1280, 390 and 320 px, light and dark, headless Chrome (CDP); text contrast and no sideways scroll measured, not assumed
```

Done when: no page compares the alias, the funnel and the grid say the six words, Help has no Tier B or C, an older report still renders with its old words, the frontend tests and build pass and the render check was done (or the report says it was not).

Commit: `feat(web): say the structure route in plain words and read it instead of the Tier A alias`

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

### What the data must show (the approved appendix, section 2)

- The funnel and the grid of the four-sample dataset count the six words: Assembled 1, Partial 20, Homology analog 18, Class only 27, Needs review 10, Skipped 40 (per sample: demo NC_007199.1 1 / 3 / 0 / 4 / 1 / 0). The five comparisons of `tractability_tier` are gone; the same figures come from a report with `route_counts` and from the records when it has none.
- Demo pages: BGC_008 Assembled, BGC_003 Partial, BGC_007 Class only, BGC_005 Needs review, BGC_001 Class only; demo NC_007198.1 BGC_001 Skipped. An older report (the base build's file) still renders with its old two words and the one-line note that it predates the routing. State plainly what was rendered and what was not.

## Outcome

Done on 2026-10-16, one commit on `t231-web-the-interface-says-the-route-in-plain-words` (base `origin/main` `f12ac72`: the backend chain T227 to T242 is merged there, so "start from the branch of T235" is satisfied). The user's go was given on 2026-10-16 ("continue with the 4 left cards"); decisions D1 to D19 and the plain words were approved on 2026-10-08.

**What changed.**
- `web/src/utils/structureRoute.ts` (new, pure): the six words (`ROUTE_WORDS`, a mirror of `structure_routing.ROUTE_WORDS`), the short reasons (`NO_STRUCTURE_WHY`, a mirror), the meanings (`ROUTE_MEANINGS`, table 3.1), `recordedRoute`, `routeLabel`, `hasStructure` (the route is Assembled and a SMILES exists), `isBypassedRecord`, `decidingReason`, `routeExplanation`, and the groups of the funnel (`routeGroups`, `routeFilterId`, `matchesRouteFilter`, `routeFilterEmptyNote`). It is the only file whose code reads `structure_route`, `route_reasons`, `mixed_locus` or `tractability_tier`.
- `web/src/utils/bypassReason.ts`: `isBypassed()` asks the helper (T203's one definition, now decided by the route; the alias only for a record with no route); `BypassNote.routed` is `recordedRoute(...) !== null`.
- `web/src/components/common/StructureRoute.tsx` (new): `StructureRouteBadge` (chip for the grid, box for the Step 2 tab), `StructureRouteNote`, `RouteNotRecordedNote`.
- The five comparisons: `TractabilityFunnel.tsx` (the `tier_a` stage is gone; four narrowing stages plus a row of the six routes, each a `<button aria-pressed>` that filters the gallery), `BgcDataGrid.tsx` (column "Structure route"), `ChemicalStructureViewer.tsx` (the badge and the note), `DiscoveryPage.tsx` (the filter, and the gallery says why a chosen route holds no structure: `MoleculeGallery.tsx`), `VisualizerPage.tsx` (the tab is marked when `hasStructure`).
- `HelpPage.tsx`: "Tractability Tier A" and the stale "Tractability Tier B & C" are replaced by one "Structure Routes" entry (the six words and meanings from the helper, a definition list) and the Step 2 bullet names the routes; `AboutPipelinePage.tsx` and `HomePage.tsx` say "Structure routing" where they said "Tractability".
- Tests: `structureRoute.test.mjs` (new, 43 tests: the words, the reason codes and the meanings read from `structure_routing.py` and the design, a battery of 62 checks (several run over tables), the reason that decided the route of eight real records against Python's, 35 mutants of the helper); `frontendGuidelines.test.mjs` (+5: a scan of every page and component for a read of the route fields, an old-word comparison, `Tier A|B|C` text, a route code or `tier_a` in a string or JSX text, pins for the funnel, the grid, the viewer, the tab, Help, the badge, run over mutated sources); `dataIngestion.test.mjs` and `step2Record.test.mjs` follow the new reader (the "no web file reads the route" pins of T227, T228 and T235 now name the helper). `structureRoute.records.json` holds eight real Step 2 records, trimmed, for the test only.
- Docs: README (Step 2 and Explorer lines, one bullet), CLAUDE.md (a "Frontend stack" bullet), `docs/data_dictionary.md` (the alias row, the routing paragraph), `docs/step_02_structure_prediction.md` (the BGC page paragraph), `docs/step_02_structure_routing.md` (status and 3.3 "As built").

**Choices the card left open (all recorded here).**
- The card said `routeReason` is "the first recorded reason". Python's T240/T242 rule is the first reason that EXPLAINS the route; the first listed is a flag (`integrity_not_assessed`, `class_vote_conflict` ...) for 12 of the 116 BGCs (demo BGC_007 and BGC_008 among them). `decidingReason()` mirrors `deciding_reason`; the test reads the codes from Python and compares the answer on real records, and a live run over all 116 agreed 116 of 116.
- The funnel: the card said "counts from `route_counts` of the report, else counted from the records". The Step 2 report is not part of the dataset the page loads (only the per-BGC records are merged into it), so the counts are tallied from the records: the same figures, since the report's sum is `total_bgcs`. The funnel keeps its four narrowing stages and the route row PARTITIONS the clusters (a route is not a narrowing); the stage cards say their pipeline step (1, 2, 4, 4: they said 1 to 5 by position).
- A route chip with zero clusters is still a button (its filter says "No cluster of this dataset is Skipped.").
- A bypassed record's reason is not said twice: its `BypassedNotice` already carries `metadata.reason`; the note adds "Reason recorded by Step 2" only for Assembled and Partial, plus the short why from `NO_STRUCTURE_WHY` (not for Needs review, whose entry names a TSV the page does not show), and "Mixed locus".
- Side effects, each measured: a cluster with no Step 2 record is "No Step 2 record" in the grid (it was drawn as "Bypassed"); the funnel stages' step numbers; the Step 2 tab is no longer marked for an older report's "Tier A" record that holds no SMILES (the old marker meant "Tier A", the new one "a structure is held"; demo BGC_002 of the older report); the Step 2 badge of an older report is neutral and dashed instead of emerald or amber.

**Real-data A/B** (Step 2 of this branch's code on read-only copies of the four samples, `funsuite structure --skip-bgc-map` in `funsuite-raichu`, then Steps 3 and 4 with `--skip-*` on the demo copies; the older report is the demo's stored Step 2, unchanged):

| Route | NC_007199.1 | NC_007198.1 | Rickiella_edulis | GCF_000585535.1 | Sum | Appendix |
| :-- | --: | --: | --: | --: | --: | --: |
| Assembled | 1 | 0 | 0 | 0 | 1 | 1 |
| Partial | 3 | 0 | 6 | 11 | 20 | 20 |
| Homology analog | 0 | 0 | 13 | 5 | 18 | 18 |
| Class only | 4 | 0 | 14 | 9 | 27 | 27 |
| Needs review | 1 | 0 | 3 | 6 | 10 | 10 |
| Skipped | 0 | 1 | 3 | 36 | 40 | 40 |

The funnel's route row read exactly these figures on each sample, and the demo pages read BGC_008 Assembled, BGC_003 Partial, BGC_007 Class only (mixed locus), BGC_005 Needs review, BGC_001 Class only; NC_007198.1 BGC_001 Skipped (its Step 2 was run, so it has a record).

**Rendered** (headless Chrome 155 through CDP, served by `funsuite view` from a snapshot of the branch build and of `origin/main`, the same data on both): 1280, 390 and 320 px, light and dark, 11 pages (discovery, step2, grid, six BGC pages, Help, About) x 6 = 66 states per build and data set, 0 horizontal overflow (`scrollWidth <= clientWidth`, mobile and desktop emulation) and 0 console errors on all of them. Base against branch on the same route-bearing data, 102 states per build: `#/step1`, `#/step3`, `#/step4`, `#/gcf-network` are identical (text and the rectangle of every element, 6 of 6 each), the header and footer are identical in all 102, `#/` differs by one sentence, and the other 12 pages differ by exactly the wording the card names (the funnel heading and route row, the grid column and chips, the badge and the note, the Help entry, the About heading). An older report (the demo's stored Step 2): 66 states render with its old words ("Tier A (route not recorded) 6", "Bypassed (route not recorded) 3", the grid's "Tier A" / "Bypassed", the tab's stored status) and the one-line note; its pages differ from the base build's by that note and by the funnel and column words only. Text contrast measured from the rendered colours: badges 6.84:1 or more, the route row 4.86:1 or more (the worst is the amber count on the light chip), notes 10.3:1 or more; no text of the new components is under 12.33 px. Keyboard: a real Tab sweep of `#/discovery` (139 stops, three widths) reaches every route chip with its ring (cyan-700 / cyan-400 box-shadow), no stop is under the header, Enter and Space toggle `aria-pressed`, the chip is at least 80 x 40 px. A verification-only variant (scratch only: a 332-character unbroken recorded reason, an older-style record among routed ones, an unknown route value, an Assembled record with no SMILES, a dataset with no Step 2 record at all) fits 320 px and says what each is. Screenshots: `scratchpad/t231/shots/{a,b,c,d,interact,final,long}/`.

**Mutation checks.** In the tests: 35 mutants of the helper (`structureRoute.test.mjs`) and 48 mutated sources of the scans (`frontendGuidelines.test.mjs`), each fails. Outside them, on the real sources: an alias comparison back in `DiscoveryPage`, "Tractability Tier B" in Help, `isBypassed` reading the alias, `aria-pressed` removed, a route code printed on the About page, an informational code dropped from the helper, a word and a meaning changed against the producer and the design: 8 of 8 fail `npm --prefix web test`.

**Not verified.** Firefox and Safari; a screen reader (the accessible names were read from the markup, not from an AT); a job run from the launcher (the route fields of a web job's report are T235's, and the funnel reads the merged dataset like any other); the figures of the Step 3 and 4 pages (they do not read the route: T236).

**Not done, on purpose.** The per-core table, the reasons list, the analog hit and `hint_smiles` on the Step 2 tab (T236). The T188/T203 words still say "bypassed" for four routes ("Step 2 bypassed this cluster", "Not run: bypassed"): see card T244.

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found. Say plainly what was rendered and what was not.
