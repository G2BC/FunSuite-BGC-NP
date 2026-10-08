# T236 · Web: the Step 2 tab shows the cores, their routes and reasons, the analog hit and antiSMASH's core structure

**Status:** todo (ready: T226 is done, approved by the user on 2026-10-08; depends on T231 and T229; position 9 of 9 in the merge order)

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

(empty until the card is done)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found. Say plainly what was rendered and what was not.
