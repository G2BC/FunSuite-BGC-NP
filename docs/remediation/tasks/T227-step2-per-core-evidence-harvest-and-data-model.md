# T227 · Step 2 harvests per-core routing evidence from the files Step 1 already wrote, and records it per core

**Status:** todo (blocked until T226 is approved)

**Feature:** Structure routing

Structure routing phase 1a · effort M · depends on: T226 · spec: `docs/step_02_structure_routing.md` §4.1, §4.2, §5.1, §7.2

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

D1 (phased, backend first; nothing half-wired), **D2** (Step 2 reads files already on disk: the antiSMASH region GenBank `aSModule` / `aSDomain` including the KS subtype and `contig_edge`, the antiSMASH JSON `active_site_finder`, FunBGCeX per-protein `core` and `domain_organization`, f-BGM per-gene labels; **no new Step 1 field**), **D7** (the module count comes from antiSMASH `aSModule` when the region exists, else the FunBGCeX domain order; this card records both counts and whether they agree), **D16** (PKS integrity from `active_site_finder` is recorded; NRPS integrity is `not_assessed`), **D17** (record which predictors called each A domain, confidence as given, `null` allowed).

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
# base against branch, on read-only copies of the real samples (a scratch cwd; the Step 2 interpreter is funsuite-raichu):
funsuite structure "$COPY/NC_007199.1" --skip-bgc-map --log-dir "$(mktemp -d)"     # COPY = a copy of ~/funsuite-demo/results-full
jq '[.predictions[] | {bgc_id, cores: [.cores[]? | {locus_tag, module_counts}]}]' "$COPY/NC_007199.1/structures/step2_predictions.json"
jq -S 'del(.predictions[].cores) | del(.predictions[].a_domains[].predictor_calls)' "$COPY/NC_007199.1/structures/step2_predictions.json"   # equal to the base build's file
```

Done when: every prediction record carries `cores` with the module counts of both sources, the three real cases read 3/3, 4/4 and 1/2, the record is otherwise identical to the base build's (the second `jq` equal), an unreadable file is a warning and not a crash, and the frontend tests and build pass.

Commit: `feat(step2): harvest per-core routing evidence from the files Step 1 already wrote`

## Outcome

(empty until the card is done)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found.
