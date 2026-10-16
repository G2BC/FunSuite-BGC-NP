# T236 · Web: the Step 2 tab shows the cores, their routes and reasons, the analog hit and antiSMASH's core structure

**Status:** done (t236-web-the-step-2-tab-shows-the-cores-their-routes-and-reasons, one commit on t231-web-the-interface-says-the-route-in-plain-words 8b8ace7; web 857 pass + 18 skipped (base 809 + 18), build, unit tier 3681 passed, ruff 0; real data: the cores, reasons, analog hits and hints of the four samples rendered on 24 BGC pages at 1280, 390 and 320 px, light and dark, 0 horizontal overflow, text 6.84:1 or more, base against branch region by region, an older report identical; NOT verified: Firefox and Safari, a screen reader, a job run from the launcher; the hint is shown as text, drawing it is card T245; see Outcome)

**Feature:** Structure routing

Structure routing phase 3b · effort M · depends on: T231 and T229 · spec: `docs/step_02_structure_routing.md` §3.3, §7.2

**Order.** The cards of this feature merge in the order T227, T228, T229, T233, T234, T230, T235, T231, T236 (T226 is done; T232 waits for the user's go). This card is position 9 of 9 and depends on T231 and T229: start its worktree from the branch of T231 (T229 is earlier in the stack), or from `origin/main` once T231 is merged.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

**D1** (phase 3 is the web UI), **D4** (the analog is a name, accession and similarity, never a structure), **D15** (`hint_smiles` is recorded with `collinearity_assumed = true`, never shown as predicted, wildcard fragments flagged), **D16** (`integrity_not_assessed` is a visible route reason), **D3** (plain words, no "Tier").

**Approved on 2026-10-08 (D18, the 29 answers; the list is in card T226) and implemented here:** item 5 (a mixed locus shows its locus route and the route of each core, and says that no structure is predicted for an `A_ASSEMBLE` core of a mixed locus), items 2, 6, 13 and 14 (the reason codes shown verbatim include `tool_disagreement`, `iterative_nrps_signature` with the matched label, accession or FunBGCs id, and the recorded gate codes such as `module_count_sources_disagree` when G3 decided), and item 28 (a fungal RiPP without a precursor ORF reads `REVIEW`).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, `docs/step_02_structure_routing.md` (the design; read the sections this card names) and the files the card lists. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. Rules that apply to every card: no downloads at run time; the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and old reports on disk must still load; `ruff check src workflow tests` stays at 0 findings. `AGENTS.md`'s frontend rules apply to every line: dual-theme parity, contrast (4.5:1 text, 3:1 components), the focus-ring pair, `type="button"`, `<th scope>`, labelled controls, text at 12.33 px or more, truthful empty states and no mock data in the running app; `web/src/tests/frontendGuidelines.test.mjs` is extended for what the card adds, and the pages fit 390 and 320 px with no sideways page scroll.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-08, after T225)

The BGC page's "Step 2: Structure & Assembly" tab is written for two cases, Tier A (a structure, an assembly ribbon, a domain table) and Bypassed (a `role="note"` with the class and one recorded reason, `ChemicalStructureViewer.tsx`, `BypassedNotice.tsx`, `utils/step2Record.ts`, `utils/bypassReason.ts`). With six routes and per-core records it has to say, per core, what was found and why it was routed as it was, and to show the two objects that stand where a structure cannot: the closest characterised cluster by name and similarity, and antiSMASH's own core structure as an assumption and never as a prediction. The tab must not draw a `hint_smiles` where the structure canvas draws a prediction, and it must not word a value the record does not hold (T125, T203, T213).

## Task card

**T236 · A per-core table with routes and reasons, the analog-hit block and the `hint_smiles` block on the Step 2 tab** — M · spec §3.3, §7.2 —

Files (10): `web/src/components/structure/CoreRouteTable.tsx` (new), `web/src/components/structure/ChemicalStructureViewer.tsx`, `web/src/components/common/BypassedNotice.tsx` (reworked into the route notice), `web/src/pages/VisualizerPage.tsx`, `web/src/utils/step2Record.ts`, `web/src/utils/structureRoute.ts`, `web/src/types/bgc.ts`, `web/src/tests/step2Record.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs`, `docs/step_02_structure_prediction.md` (§2.3: what the tab says, per route).

Do:
0. Check T231 and T229 merged; re-verify references.
1. `CoreRouteTable`: one row per core (`locus_tag`, canonical class, route in plain words, the A-T module count of each source and whether they agree, the KS subtype for a PKS, `integrity`, the reason codes in words). A real `<table>` with `<th scope>`, a scroll region with the T154 rule, the focus-ring pair, no wrap at 320 px that pushes the page sideways.
2. The route notice replaces the bypass note: the locus route in plain words and every recorded reason verbatim (a record with none says so, nothing is invented), including `integrity_not_assessed` for an `A_ASSEMBLE` core (D16) and `iterative_risk` when it is `unknown`.
3. The analog-hit block: for each entry the source (MIBiG KnownClusterBlast or FunBGCeX Similar BGC), accession, name and similarity as recorded, with "no structure is recorded for it" (D4). The `hint_smiles` block is labelled "antiSMASH's core structure, assuming collinear assembly: not a prediction", shows a wildcard fragment as one (T113), and never uses the structure canvas or the SVG of the prediction.
4. The cells and states of T203 and T213 stay worded from the record; an older report (no routes) shows its old tab unchanged.
5. Tests: pure words in `step2Record.ts` with an oracle table and mutants, a source scan that no component prints "Tier", that the hint never reaches the structure canvas, and that every new interactive element carries the guideline classes.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
# data (harnesses below): Step 2 of the merged backend (T233 and T229) on the copies; $S/base keeps the older reports
for s in NC_007199.1 NC_007198.1 Rickiella_edulis GCF_000585535.1; do fs "$WT" structure "$S/branch/$s" --skip-bgc-map --log-dir "$(mktemp -d)"; done
fr "$WT" view "$S/branch" --upload-dir "$(mktemp -d)" --host 127.0.0.1 --port 8236 --no-browser &     # stop it with kill
# open #/bgcs/BGC_007_NC_007199.1 (a mixed locus: Class only, two A_ASSEMBLE cores), BGC_009 (Class only, mixed: HR-PKS, terpene synthase and an excluded prenyltransferase; a wildcard hint_smiles), BGC_005 (Needs review: a lone prenyltransferase), BGC_008 (Assembled), a Rickiella HR-PKS BGC (Homology analog), Rickiella BGC_027 (Homology analog by the NRP-metallophore label, FunBGCs analog FBGC00372) and GCF BGC_052 (Homology analog by FBGC00374, sources disagree recorded)
# render at 1280, 390 and 320 px, light and dark, headless Chrome (CDP); measure contrast and sideways scroll; Tab through the tab and count the focus stops
```

Done when: each route renders its own words and reasons, the analog hit and the hint are shown as what they are, an older report renders as before, the frontend tests and build pass and the render check was done (or the report says it was not).

Commit: `feat(web): the Step 2 tab shows each core's route and reasons, the analog hit and antiSMASH's core structure`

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

### What the data must show (the approved appendix, sections 6 and 7)

- Per core: demo BGC_007 three cores (two NRPS `A_ASSEMBLE` with 3 / 3 A-T modules, a terpene synthase `B_CLASS`) under a `Class only` locus; BGC_008 two NRPS cores `A_ASSEMBLE`, 4 / 4, `integrity_not_assessed` and `iterative_risk` unknown shown; GCF BGC_052 1 / 2 modules with `module_count_sources_disagree`; GCF BGC_054 `A_PARTIAL` with `tool_disagreement`.
- 37 BGCs have a `hint_smiles` (12 whole, 25 wildcard) that is never drawn on the structure canvas; 23 BGCs have an analog hit, shown as a name, accession and similarity with no structure. An older report renders its old tab unchanged.

## Outcome

Done on 2026-10-16, one commit on `t236-web-the-step-2-tab-shows-the-cores-their-routes-and-reasons`, stacked on `t231-web-the-interface-says-the-route-in-plain-words` (8b8ace7, itself on `origin/main` `f12ac72`, which holds the whole backend chain T227 to T242). The user's go was given on 2026-10-16 ("continue with the 4 left cards"); D1 to D19 were approved on 2026-10-08. No Python producer changed: the data of the checks is the Step 2 of the merged backend.

**What changed.**
- `web/src/utils/structureRoute.ts` (still the ONLY reader of the record): `coreEvidence()` (one `CoreView` per core: locus tag, the mapping's class, its own route in its word, the other routes of the same protein (`alsoRoutes`: a fused PKS-NRPS adds its NRPS module as Partial), the A-T modules of each tool and whether the counts agree, the KS subtype, the integrity, the reason that explains the core's route, every reason, the nominating labels, the predictors' calls on the core's own A domains), `locusReasons()` (the deciding reason first, every recorded reason in the recorded order), `assembledCoresWithoutStructure()` / `assembledNoStructureNote()` (design 3.2 note 3), `analogHits()`, `hintSmiles()` (one group per distinct structure, a wildcard fragment from the producer's `structure_completeness`, the consumers withheld in the interface's names) and the fixed sentences (`HINT_*`, `ANALOG_*`, `CORES_*`, `NO_REASON_RECORDED`). Each answers `null` for a record with no route; an absent field (`not_recorded`) and an empty one (`none`) are told apart.
- `web/src/components/structure/`: `Step2RoutingPanel.tsx` (between the structure card and the assembly ribbon, `key` = the BGC), `CoreRouteTable.tsx` (a real table with a caption and `<th scope>` in a labelled scroll region; the deciding reason first and every reason behind one `aria-expanded` button; a "Details" button under the locus tag that opens, BELOW the table, the labels, reasons, active-site findings and predictor calls of that core), `AnalogHitBlock.tsx` (source, accession, name, the MIBiG cluster type and the tool's own similarity with the number it is, "No structure is recorded for it"), `HintSmilesBlock.tsx` (the hint as text under "antiSMASH's core structure, assuming collinear assembly: not a prediction", "Hint, not a prediction", a fragment flagged, what was not run on it). `VisualizerPage.tsx` renders the panel (3 lines). `HelpPage.tsx` gains one sentence about the tab; `types/bgc.ts` only its comments.
- Tests: `structureRoute.test.mjs` 43 to 89 tests (a battery over eleven real records in `structureRoute.evidence.json` and hand-written ones, six vocabulary tests that read `models.py`, `routing_evidence.py`, `structure_completeness.py`, the design and the Step 2 guide, 40 mutants of the helper); `frontendGuidelines.test.mjs` (+2 tests: the T231 one-reader scan now fails `.cores`, `.canonical_class`, `.module_counts`, `.ks_subtype`, `.iterative_risk`, `.contributions`, `.source_labels`, `.analog_hit`, `.hint_smiles`, `.predictor_calls` outside the helper, and a T236 block pins the components over 44 mutated sources); `dataIngestion.test.mjs` and `tests/test_routing_analog_hint.py` follow (the pins "no web file reads the analog hit or the hint" now say "only the route helper").
- Docs: Step 2 guide §2.3 (the three blocks and every sentence, word for word: the test checks them) and §4.10, the data dictionary (§7.H paragraph, the analog and hint paragraph, §7.T), the design (status, 3.3 "As built (T236)"), README (a bullet and the Step 2 line), CLAUDE.md "Frontend stack", the Help page.
- A new card, `T245` (todo): draw the hint through the backend.

**Choices the card left open (all recorded here).**
- Item 2 asks the route notice to replace `BypassedNotice`. It does not: the prompt keeps the T188 / T203 "bypassed" sentences as they are until the user decides card T244, so the route, the deciding reason and every recorded reason are a new block beside it (`Decided by:` + "All N recorded reasons"). The header's one-line reason of T231 stays as it was.
- The hint is shown as TEXT, never drawn: the structure canvas shows RAIChU's pre-rendered SVG, the report holds no drawing of a hint and the browser has no chemistry toolkit. The block says so ("Shown as text: ...") and the drawing is proposed as T245 (PIKAChU in `funsuite-raichu`, the SVG recorded on the hint) for the user to decide. No component imports the structure viewer and the viewer knows nothing of either object (both pinned).
- Entries of one region that carry one structure are one group listing their candidate clusters (the demo's BGC_007 has candidate clusters 4 and 5 with one SMILES): lossless, tested.
- A core that takes no route (a siderophore-pathway component, `canonical_class` null) reads "No route" with the producer's reason; a core the producer left out of the roll-up (`excluded_from_roll_up`) says "Not counted in the cluster's route" (a tailoring core can read "Needs review" while the cluster reads "Class only").
- The per-core deciding reason is the first reason of the core that explains its route (`explainsRoute`, the rule `decidingReason()` applies to the cluster); Python has no per-core counterpart, so the test checks it on real cores and by hand, not against Python.
- "Assembled core of a cluster that is not Assembled gets no structure" is said only when the record holds no SMILES (a report between the shadow phase and T233 kept the old gate's).
- `predictor_calls` (named in the brief, not in the card's column list) are in each core's Details, with the confidence as the predictor gave it and "not a probability" in the dictionary's sense; `CatalyticDomainTable.tsx` and `AssemblyRibbon.tsx` are untouched (T239 stacks cleanly).
- The analog block has no link: a name, an accession and a similarity, as D4 says.
- A view property never reuses a record field's name (`rows`, `alsoRoutes`): the one-reader scan would fail it.
- `dataIngestion.test.mjs` said that T236 would show the Step 3 / Step 4 record's `structure_route_reason`; the card does not, and the Step 3 and 4 pages still say nothing of the route. The pin stays (nothing reads it); its comment now says so. Not done, no card: showing the route on those pages if the user wants it.

**Real data.** Step 2 of the merged backend on read-only copies of the four samples, rerun `funsuite structure --skip-bgc-map` in `funsuite-raichu` by T231 (no Python changed since, so the same records), Steps 3 and 4 with `--skip-*` on the demo copies; the older report is the demo's stored Step 2. Served by `funsuite view` from non-git snapshots of this branch's build and of the T231 tip (8b8ace7), four servers on 8236 to 8239 (routes/branch, routes/base, old/branch, old/base), one headless Chrome 155 over CDP.
- Pages rendered with the panel: demo `NC_007199.1` BGC_001 to 009 (BGC_007 a mixed locus with two Assembled cores and a terpene synthase, BGC_008 Assembled with its A-domain calls and a fragment hint, BGC_005 a lone prenyltransferase, Needs review, BGC_009 a mixed locus with a left-out prenyltransferase and a failed HR-PKS), `NC_007198.1` BGC_001 (Skipped, no core), `Rickiella_edulis` BGC_003, 006, 007 (a fused PKS-NRPS: Homology analog with its NRPS module Partial and its A-domain call), 014, 027 (an iterative NRPS by label and a siderophore component with no route, FunBGCs analog FBGC00372), 030 and `GCF_000585535.1` BGC_004, 010, 012, 014, 019, 028, 052 (the two tools count 1 and 2 modules; `module_count_sources_disagree`; two analog hits, MIBiG 25 % and FunBGCs 52.5), 054 (`tool_disagreement`, one tool counted): 24 pages x 3 widths x 2 themes = 144 states with every disclosure open: 0 horizontal overflow (`scrollWidth <= clientWidth`, mobile and desktop emulation), 0 console errors, no text under 12.33 px, every `<th>` scoped, no "Tier", text contrast 6.84:1 or more at its worst (measured from the rendered colours, alpha composited over the page), the table and the details fit 320 px (the table scrolls inside its labelled region; the details open below it).
- Base against branch, 114 states per build and data set (19 pages x 3 widths x 2 themes), the rectangle and text of every element: on the route-bearing data the ten pages that are not a BGC page are identical, the header and footer are identical in all 114, and the nine BGC pages differ by the inserted panel alone (54 states): every element above it is unmoved and every element below it shifted by one constant per state (spread 0.1 px of rounding), three ancestor boxes grew; on the older report all 114 states are identical (the panel renders nothing: 0 of 54 BGC states carry it). The Help page differs by the one sentence (checked with its accordion open).
- Verification-only variant (scratch only, a copy of the demo's Step 2 JSON edited): BGC_001 with 332-character unbroken tokens in every recorded string (reasons, codes, locus tag, class, labels, KS subtype, findings, analog name, accession, MIBiG class, hint SMILES, polymer, region, gene order, withheld reason and an unknown consumer), BGC_002 `cores: []`, BGC_003 with no `analog_hit` and no `hint_smiles` key, BGC_004 twelve cores, BGC_005 unknown values (a core route `A_FOO`, an integrity flag `weird`, junk module counts, an unknown analog source and basis, an empty hint SMILES and a hint with no wildcard check), BGC_006 an older-style record among routed ones (no panel), BGC_007 a route with no reason, BGC_009 `cores: null`: 74 states (the nine pages at 1280, 390 and 320 px, BGC_001 and BGC_005 also at 1024 and 768 px, light and dark): 0 overflow of the page and of any block (a first pass found the long MIBiG cluster type overflowing the analog block at 1280 px, where its description list has two columns: fixed with `[overflow-wrap:anywhere]` and `min-w-0`, the same classes on the hint block's lists), no console error, each state says what it is (no core, cores not recorded, no reason recorded, analog hit and hint not recorded).
- Keyboard (real `Input.dispatchKeyEvent`): a Tab and Shift+Tab sweep of 160 stops each way at 1280 (light), 390 (dark) and 320 px (light) on demo BGC_007, `Rickiella_edulis` BGC_007 and the twelve-core variant: every stop inside the panel (the scroll region and the buttons) draws its indicator, none is sideways off screen, none is under the sticky header except that the twelve-core variant's scroll region is taller than the window (1,119 px at 1280, 1,244 px at 390 and 320), so its box starts above the window (the indicator is visible along its sides; the other two pages: 0); Enter and Space toggle `aria-expanded`, open and close the details and keep the focus on the button.

**Mutation checks.** In the tests: 40 mutants of the helper and 44 mutated sources of the scans, each fails. Outside them, on the real sources, 14 of 14 fail `npm --prefix web test` (a component reading `.analog_hit`, the hint block drawing an SVG, the viewer reading the hint, the table scroller without `tabIndex`, the disclosure without `aria-expanded`, a reason lower-cased, the panel shown for an older report, the page without the key, hints no longer grouped, a hint with no check called whole, a consumer word changed, the Assembled-core sentence reworded, a sentence of the guide changed, an analog sentence reworded in the helper).

**Not verified.** Firefox and Safari; a screen reader (the names were read from the markup, not from an assistive technology); a job run from the launcher (the route fields of a web job's report are T235's; the tab reads the merged dataset like any other); the user's own datasets other than the four; the indicator of a scroll region taller than the window beyond what is said above.

**Not done, on purpose.** The T188 / T203 "bypassed" sentences (card T244); drawing the hint (card T245); the T239 note about a module that took the first drawable call; the Step 3 and 4 pages' route.


## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found. Say plainly what was rendered and what was not.
