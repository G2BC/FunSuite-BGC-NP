# T204 · The Tractability Gate never bypasses HR-PKS / NR-PKS from a consolidated report: the class is `PKS`, which it processes (found in T188)

**Status:** done (branch `t204-gate-bypasses-hr-pks-and-nr-pks-by-raw-tool-class`, one commit on `t195-exports-carry-the-nearest-captain`; verified: the unit tier, `ruff`, `snakefmt`, `snakemake -n`, `npm --prefix web test` and `build`, the Step 2 / RiPP / pipeline-runner tests inside a RAIChU-importable interpreter, and a real Step 2 base-vs-branch run through the web runner's own command on both demo samples plus two other real samples, with the BGC page rendered in headless Chrome at 1280 / 390 / 320 px light and dark; not verified: Firefox and Safari, a full web job from the launcher (Step 1 is untouched), Step 3 with BGC-MAC / NP-Classifier / ClassyFire and Step 4 with Deep-PK on the new record (the services are not offered anything for a record with no SMILES; Step 3 and 4 were run with the services skipped and ADMET-AI on), the BiG-SCAPE / MIBiG consolidation (nothing in it reads Step 2). Rule chosen: ANY tool's raw class with the label `HR-PKS` or `NR-PKS`; see `## Outcome`)

Phase 4 · effort S · depends on: T188 · a decision for the user · spec: `docs/step_02_structure_prediction.md` §2.1, §2.2

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` (frontend accessibility, dual-theme, typography and testing rules) applies to every line of this card.

## Decided (the user, 2026-10-07)

**Option 2: bypass by evidence, so the gate does what the guide says** (§2.1, §2.2): HR-PKS and NR-PKS are bypassed by the raw classes the tools recorded (`raw_class` of each `ToolEvidence`: FunBGCeX writes `HR-PKS` / `NR-PKS`, antiSMASH `T1PKS`, f-BGM `PKS`), as the card's option 2 words it: bypass a `PKS` cluster when the tools that name a PKS subtype name an iterative one. Options 1 (leave the behaviour, correct the guide) and 3 are not taken. The card says this option "needs a rule for disagreeing tools, and for antiSMASH, whose `T1PKS` ... does not say whether the enzyme is iterative", and the user's decision does not give that rule: implement the one that follows from the guide's own words, state it (including whether "the tools that name a PKS subtype name an iterative one" means all of them or any) in §2.1 and in the report, and flag any case it leaves undecided. **This changes results**: the card's A/B on the demo `NC_007199.1` BGC_009 (tier, status, A and AT domains and SMILES before and after, `funsuite structure` rerun) must be in the report, `web/src/utils/bypassReason.ts` and the Step 2 tab wording (T188, T203) are re-checked against the new rule, and the guide's §2.3 (written by T188 to document the old behaviour) is rewritten.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-07, after T188)

The Step 2 guide (§2.1, §2.2) and the module docstring say that fungal HR-PKS and NR-PKS are iterative single enzymes with no collinear domain order and are **bypassed** by the Tractability Gate (`step2_structure_predictor.TractabilityGate`). From a consolidated report that never happens, because the gate compares `consensus_class`, and the consolidation's ontology (`consolidation/ontology.py`, `CLASS_MAP`) has already turned `hr-pks`, `nr-pks`, `t1pks`, `t2pks`, `t3pks`, `pks-like` and the others into the canonical `PKS`, which is in `TIER_A_CLASSES`. Verified on 2026-10-07 (`standardize_product_class` then `TractabilityGate.is_tier_a_eligible`): `hr-pks` -> `PKS` -> eligible, `nr-pks` -> `PKS` -> eligible, `indole` -> `Alkaloid` -> bypassed, and the canonical classes the gate bypasses are `Terpene`, `Isocyanide`, `Saccharide`, `Alkaloid` and `Other`. The gate's own `HR-PKS`, `NR-PKS` and `Indole` strings are reached only by a report whose class was not written by the consolidation.

Real data: the demo report `NC_007199.1`, BGC_009. Its tools' own raw classes are antiSMASH `T1PKS, terpene`, SMIPS `trans-AT` and `PKS`, f-BGM `PKS, TC` and **FunBGCeX `HR-PKS, TC (Pyr4), PT (UbiA)`**; the consensus is `PKS`, so Step 2 ran it as a collinear assembly line: tier `Tier A`, status `Eligible - Processed`, an A and an AT domain, and the SMILES `OC(=O)C[*]` (a fragment with a wildcard atom). That is the output the guide says is not meaningful for an iterative PKS.

T188 worded the BGC page's bypass note from §2.1 for HR-PKS and NR-PKS too (the gate's keys), and documented the above in §2.3 without changing behaviour: whether an HR-PKS should be bypassed is a design decision, not a web fix.

## Task card

**T204 · Decide what the gate does with a cluster a tool calls HR-PKS / NR-PKS: make the guide true, or make the gate do what the guide says** — S · spec §2.1, §2.2 —

Files: depends on the decision. Candidates: `docs/step_02_structure_prediction.md` §2.1-§2.3, `src/funsuite_bgc_np/step2_structure_predictor.py` (`TractabilityGate`), `src/funsuite_bgc_np/consolidation/ontology.py`, `tests/test_step2_*.py`, `web/src/utils/bypassReason.ts`.

Options for the user (do not choose for them):
1. Leave the behaviour and correct the guide: the table says what the gate does with the consolidated vocabulary (HR-PKS / NR-PKS are `PKS`, processed; the A and AT domains of an iterative PKS are harvested and a SMILES with wildcard atoms follows, which T113 already flags as a fragment).
2. Bypass by evidence: keep the raw classes (`raw_class` of each `ToolEvidence` is in the report: FunBGCeX writes `HR-PKS`, `NR-PKS`, antiSMASH `T1PKS`, f-BGM `PKS`) and bypass a `PKS` cluster when the tools that name a PKS subtype name an iterative one. Needs a rule for disagreeing tools, and for antiSMASH, whose `T1PKS` on BGC_009 above does not say whether the enzyme is iterative.
3. Bypass every fungal `PKS` that is not trans-AT or modular: not decidable from the report today.

Do (after the decision): reproduce on BGC_009 of the demo, apply the chosen option with a unit test that pins the class of each canonical and raw string, update §2.1-§2.3, and rerun `funsuite structure` on the demo to show the BGC_009 outcome before and after.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web test   # bypassReason.ts keys are checked against TIER_A_CLASSES
```

Done when: the guide and the gate agree for the class strings a consolidated report can carry, the BGC_009 outcome is as the decision says, and the tests pass.

Commit: `fix(step2): the Tractability Gate and the guide agree on HR-PKS and NR-PKS` (or `docs(step2): ...` under option 1)

## Outcome

**The rule (guide §2.1, `TractabilityGate.iterative_pks_evidence`, the only place):** a cluster whose class would run (`PKS`, `NRPS`, `Hybrid PKS-NRPS`; a RiPP is routed first and is not affected) is **bypassed when ANY of its `tool_predictions` has a raw class with the label `HR-PKS` or `NR-PKS`**. A raw class is a list of labels separated by `,` or `;`; a label is read whole after the gate's own folding (case, runs of spaces and underscores), never as a substring (`HR-PKS-like`, `HRPKS`, `NR-PKS/NRPS` are not labels). antiSMASH's `T1PKS` alone never triggers it (it covers modular and iterative type I PKS) and no other tool's `PKS`, `Polyketide`, `trans-AT`, `T3PKS`, `PKS-like` clears it. The consolidated `consensus_class` is not rewritten (BGC_009 stays `PKS`); the record says why: `metadata.reason`, `metadata.gate_rule` (`funsuite-heuristic:iterative-pks-raw-class`) and `metadata.iterative_pks_evidence` (`IterativePksEvidence`: `tool_name`, `original_id`, `raw_class`, `iterative_pks_classes`).

**Any vs all, measured** (four real consolidated reports: demo `NC_007199.1` 9 BGCs, demo `NC_007198.1` 1, `Rickiella_edulis` 39, `GCF_000585535.1` 67; script and output in the card's scratchpad, `measure_rules.py`): `any` flags 1 / 0 / 11 / 3 clusters. An `all` rule ("every tool that names a PKS subtype names an iterative one") with `T1PKS` counted as naming a subtype flags **0 everywhere** (antiSMASH writes `T1PKS` in every one), and with `T1PKS` neutral and any other specific subtype (`trans-AT`, `T3PKS`, `PKS-like`, `PKS-NRPS`, `NRPS-PKS hybrid`) clearing it flags 0 / 0 / 10 / 2: it keeps the demo's own BGC_009 (SMIPS calls its anchor `trans-AT`), `Rickiella_edulis` BGC_003 (`HR-PKS, PKS-like`) and `GCF_000585535.1` BGC_038. So `all` cannot be the rule the card's own example needs. The one place where `any` reaches a cluster whose consolidated class the guide's §2.2 lists as Tier A is `GCF_000585535.1` BGC_038 (`Hybrid PKS-NRPS`: antiSMASH `T1PKS`, FunBGCeX `HR-PKS`, SMIPS `NRPS-PKS hybrid`): its base record was one AT domain and the fragment `OC(=O)C[*]`, the same non-structure as BGC_009's, so nothing the guide wants predicted is lost; it is bypassed and flagged here as the rule's one judgment call (exempting `Hybrid PKS-NRPS` would be one condition in `route_bgc`).

**Real Step 2 base vs branch** (`funsuite structure --skip-bgc-map` with the `funsuite-raichu` interpreter, base = `git archive` of `21e3f59`, branch = the worktree; every prediction compared as `jq -S` equivalent; the demo samples are scratch copies):

| sample | BGCs | byte-identical | changed | Tier A -> | bypassed -> |
| --- | --- | --- | --- | --- | --- |
| demo `NC_007199.1` | 9 | 8 | BGC_009 | 6 -> 5 | 3 -> 4 |
| demo `NC_007198.1` | 1 | 1 | none | 0 -> 0 | 1 -> 1 |
| `Rickiella_edulis` | 39 | 28 | BGC_003, 006, 014, 016, 018, 019, 020, 022, 024, 026, 032 | 20 -> 9 | 19 -> 30 |
| `GCF_000585535.1` | 67 | 64 | BGC_012, 014, 038 | 24 -> 21 | 43 -> 46 |

BGC_009 of `NC_007199.1`, before: `Tier A`, `Eligible - Processed`, A domain `pyr1` (AMP-binding, Stachelhaus-NN `Ile`) and AT domain `AFUA_6G13930` (`pk`), monomers `["Ile", "pk"]`, SMILES `OC(=O)C[*]` (partial, `structure_completeness` flagged, `metadata.withheld.bgc_map`), `method upstream:raichu@1.0.2`, a RAIChU diagram. After: `Bypassed`, `Bypassed - Non-tractable assembly line`, no domains, no monomers, SMILES `null`, no `structure_completeness`, no `withheld`, no diagram, `metadata` = the reason, the rule and `[{FunBGCeX, BGC10, "HR-PKS, TC (Pyr4), PT (UbiA)", ["HR-PKS"]}]`. The 14 clusters that changed in the two other samples were each either without a SMILES (RAIChU itself refused the modular reading: "Substrate of cis-AT PKS starter module is not a starter substrate", "No product to release") or the same fragment `OC(=O)C[*]`; none had a whole structure. The same run through the web runner's own argument vector (`pipeline_runner.step2_command`, with BGC-MAP, 4 CPUs, peak 10.7 GB) gives the same 8 identical records of 9 and BGC-MAP scores identical for the three scored ones.

**Downstream** (Step 3 `--skip-bgc-mac --skip-npclassifier --skip-classyfire`, Step 4 with ADMET-AI in `funsuite-admet-ai`, both run on the base and branch Step 2 reports): only BGC_009 differs in each. Step 3: SMILES `null`, no `structure_completeness`, `monomer_count` 0, `funsuite_rule_based_class` still `Polyketide` (from the class). Step 4: no `structure_completeness`, no `metadata.withheld.admet_ai` (nothing to withhold), "1 partial structure" instead of 2. Consolidation exports (TSV, GFF3, GBK) never read Step 2. One hazard found and fixed: rerunning Step 2 into a results directory keeps the old `structures/raichu/<id>_raichu_*.svg`, and `merge_step_reports` embedded `<id>_raichu_product.svg` by name for any record, so the web would have drawn the old structure under the bypass note (measured: base code over the rerun directory embeds both diagrams of BGC_009; the branch embeds none and still embeds BGC_008's).

**Web** (`bypassReason.ts`, `BypassedNotice.tsx`, `types/bgc.ts`): for a record with `metadata.iterative_pks_evidence` the note says "The Tractability Gate bypassed this cluster, whose consolidated class is PKS", the recorded reason, "Tool classes that name an iterative PKS: FunBGCeX BGC10: HR-PKS, TC (Pyr4), PT (UbiA)" (the tool's string as written) and the guide's *Iterative Fungal PKS* sentence, labelled as the guide's. Rendered in headless Chrome on the real record (1280 and 390 px, light and dark; 320 px light): 4 paragraphs at 13.33 px, text contrast 8.75:1 light / 14.77:1 dark, border 5.0 / 9.0:1, icon 6.8 / 12.8:1, no horizontal page scroll (`scrollWidth == clientWidth`, `innerWidth` = device width), and the notes of the three other bypassed clusters have the same rectangles, sizes and contrast as on the base build. The Step 2 tab of BGC_009 reads "No structure: Step 2 bypassed this cluster, so no engine ran." with "Not predicted: bypassed" / "Not run: bypassed" cells and the BGC-MAP card "Not Run"; no drawing, also in the rerun-over-old-files directory.

**One code path** (`tests/test_step2_iterative_pks.py`): `test_the_web_job_and_the_snakemake_rule_both_run_funsuite_structure` (the web `step2_command` and the Snakemake `EnsembleStructureStrategy` both shell out to `funsuite structure`), `test_every_step2_route_asks_the_same_gate` (`predict_bgc`, `process_sample` and `predict_sample_with_maspr` call `TractabilityGate.route_bgc`), `test_the_gate_decision_is_made_in_one_module` (no other module in `src/` or `workflow/` uses the gate's helpers or spells the labels), and `test_standalone_driver_sends_nothing_for_a_cluster_a_tool_calls_an_iterative_pks` in `tests/test_step2.py` (`funsuite maspr` queries nothing for such a cluster and queries the same cluster without the raw class). The file has 95 tests: 59 label spellings in `LABEL_TABLE`, 18 real clusters in `REAL`, and 13 hand mutants of the gate (one label, a separator, a substring, `all`, the RiPP order, the reason and evidence fields) all fail it.

**Left as the guide words it:** `PR-PKS` and FunBGCeX's `PKS-NRPS` / `NRPS-PKS` hybrids are intentionally left Tier A, as §2.2 of the guide words it; the user will open a card on that subject.
