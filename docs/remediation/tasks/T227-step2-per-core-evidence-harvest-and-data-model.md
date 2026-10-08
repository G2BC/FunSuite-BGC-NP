# T227 · Step 2 harvests per-core routing evidence from the files Step 1 already wrote, and records it per core

**Status:** todo (ready: T226 is done, approved by the user on 2026-10-08; depends on T226 (done); position 1 of 9 in the merge order)

**Feature:** Structure routing

Structure routing phase 1a · effort M · depends on: T226 · spec: `docs/step_02_structure_routing.md` §4.1, §4.2, §5.1, §7.2

**Order.** The cards of this feature merge in the order T227, T228, T229, T233, T234, T230, T235, T231, T236 (T226 is done; T232 waits for the user's go). This card is position 1 of 9 and depends on T226 (done): start its worktree from `origin/main` with the approval branch `docs-structure-routing-approved` merged (or from `origin/main` once that card is merged).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

D1 (phased, backend first; nothing half-wired), **D2** (Step 2 reads files already on disk: the antiSMASH region GenBank `aSModule` / `aSDomain` including the KS subtype and `contig_edge`, the antiSMASH JSON `active_site_finder`, FunBGCeX per-protein `core` and `domain_organization`, f-BGM per-gene labels; **no new Step 1 field**), **D7** (the module count comes from antiSMASH `aSModule` when the region exists, else the FunBGCeX domain order; this card records both counts and whether they agree), **D16** (PKS integrity from `active_site_finder` is recorded; NRPS integrity is `not_assessed`), **D17** (record which predictors called each A domain, confidence as given, `null` allowed).

**Approved on 2026-10-08 (D18, the 29 answers; the list is in card T226) and implemented here:** item 2 (an NRPS call against an NRPS-like call on one gene is settled by the domain order, so the FunBGCeX per-protein `domain_organization` is harvested for every protein, with its order), item 3 (the module counts are kept per protein so that T228 can sum the NRPS proteins of a locus as one group), item 4 (`region_file: null` and `contig_edge: null` when the BGC has no antiSMASH region, which T228 turns into `no_antismash_region`) and item 11 (icsbgc is not read: it is not a routing source).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, `docs/step_02_structure_routing.md` (the design; read the sections this card names) and the files the card lists. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. Rules that apply to every card: no downloads at run time; the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and old reports on disk must still load; `ruff check src workflow tests` stays at 0 findings. The harvest runs in the interpreter Step 2 runs in (`funsuite-raichu` for the web and Snakemake); it needs nothing outside the standard library, Biopython and the package.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-08, after T225)

Step 2 reads two kinds of antiSMASH feature and nothing else: `AntiSmashHarvester.harvest_domains` keeps `AMP-binding` and `PKS_AT` (`step2_structure_predictor.py:556`, `:614`). Everything a routing needs is on disk and unparsed (design section 4.2): in the region GenBank the `aSModule` records (type, domains, `complete`, `starter_module`, `final_module`, `iterative`), the KS subtype in the `aSDomain` qualifier `domain_subtypes` (`Iterative-KS` 16, `Hybrid-KS` 1, `Modular-KS` 0 in the four samples), the per-CDS `gene_functions` lines that name the rule which nominated a protein, and the `region` qualifier `contig_edge` (57 `False`, 4 `True`; `git grep contig_edge src` finds nothing); in the antiSMASH JSON `active_site_finder` (PKS, thioesterase and p450 only); in FunBGCeX's `<genome>_analysis.csv` the `core` and `domain_organization` of every protein (the repository parser reads only the class string of `allBGCs.csv`, `consolidation/parsers/funbgcex.py:105`); and in the consolidated report f-BGM's `putative_core_enzyme` map. 55 of the 116 BGCs have no antiSMASH region, so the harvest must say so and not guess.

Real values the tests must reproduce (read from the author's host): demo `NC_007199.1` BGC_007: `AFUA_6G09610` `C-A-T-E` and `AFUA_6G09660` `A-T-C-A-T-C-T`, 3 A-T modules by both sources; BGC_008: `A-T-CT` and `A-T-C-A-T-E-C-A-T-CT`, 4 by both; `GCF_000585535.1` BGC_052: `A-T-C-A-T-CT`, 1 by antiSMASH and 2 by FunBGCeX.

## Task card

**T227 · Harvest per-core routing evidence from the files on disk and add the per-core data model** — M · spec §4.1, §4.2, §5.1, §7.2 —

Files (11 with the guide; the new fixtures are one directory): `src/funsuite_bgc_np/routing_evidence.py` (new), `src/funsuite_bgc_np/step2_structure_predictor.py` (call the harvest from `predict_bgc` and `process_sample`; record only), `src/funsuite_bgc_np/consolidation/models.py` (`CoreEvidence`, `ADomainFeature.predictor_calls`, `TierAStructurePrediction.cores`), `src/funsuite_bgc_np/consolidation/__init__.py` (exports), `web/src/types/bgc.ts`, `docs/data_dictionary.md` (§7), `web/src/tests/dataIngestion.test.mjs`, `tests/test_routing_evidence.py` (new), `tests/fixtures/routing/` (new: trimmed real excerpts) with `tests/fixtures/README.md`, `docs/step_02_structure_prediction.md` (a new subsection of §4 for the harvest).

Do:
0. Check that T226's `**Status:**` is `done`; if not, stop and report. Re-verify every `file:line` of the design against the current code.
1. `routing_evidence.py`, pure readers with no engine and no network: (a) the antiSMASH region GenBank of the BGC, chosen as RAIChU chooses it (`raichu_details.region_file`; the locator `antismash_region_lookup`, T102) and shifted by its origin (`antismash_region_origin`, T150): per CDS the `gene_functions` rule nominations, `aSModule` records, `aSDomain` names with scaffold coordinates and `domain_subtypes`, `contig_edge`; (b) the antiSMASH JSON `active_site_finder` pairings for PKS cores (stream or load as the harvester does; Step 2's memory budget is `mem_mb` 12000); (c) FunBGCeX `<genome>_analysis.csv` rows (ignore the `_modified.csv` twin; a protein with `core` `none` is no core; a `core` of two classes joined by `,` is two nominations); (d) f-BGM `putative_core_enzyme` from the BGC's `ToolEvidence`.
2. `CoreEvidence` per core protein (design section 7.2): `locus_tag`, coordinates and strand (from the consolidated gene; a strand not recorded is `0`, never forward), `source_labels`, `domain_architecture`, `modules`, `module_counts` (`antismash`, `funbgcex`, `agree`; an A-T module is an `aSModule` of type `nrps` with an `AMP-binding` and a `PCP`, `PP-binding` or `ACP` domain; for FunBGCeX the adjacent `A`,`T` tokens), `ks_subtype`, `has_sat`, `has_pt`, `release_domain`, `integrity` (`not_assessed` for NRPS; for PKS the `active_site_finder` checks), `contig_edge`, `region_file`.
3. `ADomainFeature.predictor_calls`: every predictor that called the domain (antiSMASH consensus, Stachelhaus-NN, MASPR, an external predictions file) with `tool`, `method`, `substrate`, `confidence` as given, `rank`. The existing `tool` / `method` stay the single producer of the headline call.
4. A file that is missing, empty, cut or not UTF-8 is a `step2_warnings` entry (stage `routing-evidence`, T115) and leaves that evidence absent; nothing is downloaded and nothing is guessed. A BGC with no antiSMASH region says so (`region_file: null`).
5. Models, TypeScript, dictionary and `dataIngestion.test.mjs` change together; every new field is optional, so an older report loads unchanged.
6. Tests (unit tier) with real trimmed excerpts as fixtures (the region GenBank features of the demo's regions 4, 5 and 6, the FunBGCeX rows of BGC_007, 008 and 009, an `active_site_finder` excerpt; `git add -f` the `.csv`; note them in `tests/fixtures/README.md`): the three module-count cases above, a protein with two classes, an HR-PKS with `Iterative-KS`, a region without `aSModule` (terpene), an unreadable file, a strand-less feature, an older report.
7. No routing in this card: no class, no gate, no route field, no change of any engine or of `tractability_tier`.

Verify:

```bash
python -m pytest -m "not integration" -q tests/test_routing_evidence.py tests/test_step2.py
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
# real data (the harness of the next section defines S, fs and norm): base against branch on the demo
fs "$S/src-base" structure "$S/base/NC_007199.1" --skip-bgc-map --log-dir "$(mktemp -d)"
fs "$WT" structure "$S/branch/NC_007199.1" --skip-bgc-map --log-dir "$(mktemp -d)"
jq '[.predictions[] | {bgc_id, cores: [.cores[]? | {locus_tag, module_counts}]}]' "$S/branch/NC_007199.1/structures/step2_predictions.json"
diff <(norm "$S/base/NC_007199.1/structures/step2_predictions.json" . "$S/base") \
     <(norm "$S/branch/NC_007199.1/structures/step2_predictions.json" 'del(.predictions[].cores) | del(.predictions[].a_domains[].predictor_calls)' "$S/branch") && echo identical
```

Done when: every prediction record carries `cores` with the module counts of both sources, the three real cases read 3/3, 4/4 and 1/2, the record is otherwise identical to the base build's (the second `jq` equal), an unreadable file is a warning and not a crash, and the frontend tests and build pass.

Commit: `feat(step2): harvest per-core routing evidence from the files Step 1 already wrote`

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

### What the four samples must show (the approved appendix, `docs/step_02_structure_routing_impact.md`)

Run `fs "$WT" structure "$S/branch/<sample>" --skip-bgc-map --log-dir "$(mktemp -d)"` on each of the four samples, then read `cores` of every prediction:

- **Module counts (antiSMASH `aSModule` / FunBGCeX adjacent `A`,`T`):** demo BGC_007 3 / 3 (`AFUA_6G09610` `C-A-T-E`, `AFUA_6G09660` `A-T-C-A-T-C-T`), BGC_008 4 / 4, `Rickiella_edulis` BGC_027 4 / 4, `GCF_000585535.1` BGC_019 3 / 3, **BGC_052 1 / 2** (the one real disagreement; it ends in `module_count_sources_disagree` in T228).
- **`contig_edge`:** 61 BGCs have an antiSMASH region, 57 `False` and 4 `True` (`Rickiella_edulis` BGC_003, 018, 026, 032); 55 have none and carry `region_file: null`.
- **Cores:** 81 of the 116 BGCs have at least one core protein named by a routing tool; the other 35 (24 with no entry, 11 with only an f-BGM `Other`) have none. The two-class protein `A1O5_05364` (`ICS,NRPS-like`) is two nominations of one core; `RICKED_008325` carries the antiSMASH rules `NRP-metallophore` and `NRPS`, `RICKED_008327` only `NRP-metallophore`.
- **Nothing else changes:** the `diff` of the Verify block is empty on the four samples (`created_at` and the copy's root are normalised away).

## Outcome

(empty until the card is done)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found.
