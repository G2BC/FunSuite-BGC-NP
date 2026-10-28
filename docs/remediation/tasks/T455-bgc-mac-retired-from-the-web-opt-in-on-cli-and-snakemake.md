# T455 · BGC-MAC: retired from the web, opt-in on the CLI and in Snakemake with its measured correctness stated

**Status:** done (branch `t455-bgc-mac-retired-from-the-web`, this commit; unit tier 5712 passed / 0 failed, web 1722 pass / 0 fail / 18 skipped (need a local tree), build ok, ruff 0, snakefmt clean, `snakemake -n` ok; live: `funsuite chemical-classification` with and without `--bgc-mac` on 3 real BGCs, and the built app over a real Af293 tree that carries 51 BGC-MAC values, 19 routes x light/dark x 1280/390 px, no BGC-MAC text anywhere; not verified: Snakemake `--use-conda` run with `bgc_mac.enabled: true`, a full web job)

**Feature:** Chemical Classification (Step 4)

Python + web · effort M · audit issue CHEM-05 · Claude Science Phase 0 answer Q9.1 · independent of T443

## Why this card exists

The scientific assessment of 2026-10-23 measured BGC-MAC on the 21 characterised Af293 clusters.

- **Agreement:** its class matched the known compound family 6 times out of 21.
- **Genome-wide bias:** it called Terpene for 27 of 53 BGCs, in a genome whose characterised chemistry is mostly NRPS and PKS.
- **Its probability barely predicts correctness** (Claude Science, M10):

  | Top probability | Correct |
  | --- | --- |
  | below 0.6 | 1 of 5 |
  | 0.6 to 0.8 | 2 of 10 |
  | 0.8 or above | 3 of 6 |

  The median top probability is 0.71.
- **It is trained on MIBiG 4.0** (M3, `third_party/bgc_mac_map/configs/dataset.yaml`: `mibig_json_4.0` + `mibig_gbk_4.0`). Every genome with MIBiG entries is therefore in its training data. No clean evaluation with curated fungal clusters is possible.

Claude Science recommended demoting it to a secondary opinion and setting an abstain threshold only after the core extents of T443 exist, because any threshold named now would be invented.

## Decided (the user, 2026-10-23, decision 55)

> "Retire this tool. Do not delete everything. Keep BGC-MAC command line and snakemake as optional with info about correctness. Remove everything about BGC-MAC from the web frontend."

1. **CLI.** `funsuite chemical-classification` runs BGC-MAC **only when asked**: a new opt-in flag (`--bgc-mac`), default off. The standalone `funsuite bgc-mac` stays.
   - `--skip-bgc-mac` is kept as an accepted no-op that says BGC-MAC is now opt-in, so existing scripts do not break.
   - The `--help` text and the run log state the measured correctness: 6 of 21 on Af293, probability not informative, trained on MIBiG 4.0 so in-distribution for any genome with MIBiG entries.
2. **Snakemake.** A config key (for example `chemical_classification.bgc_mac.enabled: false`), off by default. When it is off, the step's strategy omits BGC-MAC and the `onstart` gate does not require it. `required_tools_for_step("chemical_classification", ...)` follows the flag; T118 asks for one helper per question.
3. **Records.** When BGC-MAC runs, its record carries `bgc_mac_top_probability`, `role: secondary_opinion` and the correctness note. It **never sets or overrides a class**. In Q5.1's class precedence, BGC-MAC is removed. When it is not run, the fields stay `null` and the report records `bgc_mac: not_requested`.
4. **Web: remove everything about BGC-MAC.**
   - The web runner no longer runs BGC-MAC in a job, and there is no launcher option for it.
   - Drop the `bgcmac` Progress card, `BgcMacProbabilityBar`, `BgcMacEnsembleChart`, the "BGC-MAC Prediction" columns of the Discovery tables, its entries in `ClassificationTab`, `toolStates.ts`, `serviceReasons.ts` and `completionSummary.ts`, and the Help and About text (`HomePage`, `HelpPage`, `AboutPipelinePage`, `DiscoveryPage`).
   - **Older reports:** a report that still holds `bgc_mac_*` fields (an older run, or an opt-in CLI run) loads unchanged. The web simply does not show them. Keep the fields in `types/bgc.ts` as data-contract fields, marked "not displayed (decision 55)".
5. **Not in this decision.** **BGC-MAP** (Chemical Structure's structure-to-BGC match score) shares the `funsuite-bgc-mac-map` env and assets but is a different model. It stays as it is until the user decides. Ask on 2026-10-27, because the same MIBiG 4.0 training caveat applies to it. `funsuite setup` keeps installing the shared assets.

## Decided (the user, 2026-10-28): point 5 answered

> **BGC-MAP stays as it is** (in Chemical Structure, in the web job, in the web), and **its training-set caveat is stated wherever its score is shown**: BGC-MAP is trained on MIBiG 4.0, which contains Af293 (in-distribution for the reference genome), and its correctness has not been measured (T441 will).

1. The sentence is worded **once**: `bgc_mac_map.BGC_MAP_TRAINING_CAVEAT` (the way `BGC_MAC_CORRECTNESS_NOTE` words BGC-MAC's measurements). The web mirrors it in `web/src/utils/bgcMapCaveat.ts`; `web/src/tests/bgcMapCaveat.test.mjs` reads the Python constant and fails a copy that differs.
2. **CLI:** the `--help` of `funsuite chemical-structure --skip-bgc-map` and of `funsuite bgc-map`, and the run log of every BGC-MAP run (`ChemicalStructurePredictor.score_pending_bgc_map`, also in a web job's Chemical Structure log; `funsuite bgc-map` prints it too).
3. **Web:** `components/common/BgcMapCaveat.tsx` is drawn wherever a score is drawn (the structure card's tile and the gauge of the Chemical Structure tab, the gallery once, the Explorer's column, the chart that sizes points by the score) and the Help glossary and the About tool table state it. `frontendGuidelines.test.mjs` fails a file that reads `bgc_map_match_score` and does not draw it.
4. **Docs:** `docs/chemical_structure.md` §4.6, `README.md`, `CLAUDE.md`.
5. `funsuite setup` keeps installing the shared `funsuite-bgc-mac-map` env and assets.

## Task

- **Python**, in `chemical_classification.py`, `cli.py`, `setup_tools.required_tools_for_step`, `workflow/` (config, strategy, the `onstart` gate through the helper) and `server/pipeline_runner.py`:
  - opt-in flag and config key;
  - the correctness text, defined once (a constant that the help text, the log and the docs quote);
  - remove BGC-MAC from the web job and its `bgcmac` card.
- **Web:** delete the two components and every reference listed above. Update `frontendGuidelines.test.mjs`, adding a scan that fails any BGC-MAC text, component or field read in `web/src` outside `types/bgc.ts`. Update `resultStates.test.mjs`, `toolStates.test.mjs` and `completionSummary.test.mjs`.
- **Docs:** `docs/chemical_classification.md` gets a "BGC-MAC (opt-in, CLI and Snakemake only)" section with the measurements and the training-data caveat. Update `README.md`, `config/README.md`, `CLAUDE.md` (the Snakemake and web paths) and `docs/data_dictionary.md` (fields filled only when opted in, not displayed).

## Verify

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite chemical-classification results/<sample>              # no BGC-MAC, report says not_requested
funsuite chemical-classification results/<sample> --bgc-mac    # BGC-MAC runs, record carries role and correctness note
```

- Headless Chrome on a tree that holds `bgc_mac_*` values: no BGC-MAC text anywhere in the web at 1280 / 390 / 320 px, light and dark.
- A web job's Progress page has no BGC-MAC card.

## Outcome

**Python.**
- `bgc_mac_map.py`: the two wordings, once: `BGC_MAC_CORRECTNESS_NOTE` (6 of 21 on Af293, Terpene for 27 of 53, the probability bins 1 of 5 / 2 of 10 / 3 of 6, trained on MIBiG 4.0) and `BGC_MAP_TRAINING_CAVEAT` (the 2026-10-28 answer), plus `BGC_MAC_ROLE = "secondary_opinion"`.
- `chemical_classification.py`: `process_sample(bgc_mac=False)` replaces `skip_bgc_mac` (a `skip_bgc_mac=True` is accepted and changes only the recorded reason; with `bgc_mac=True` it is a `ValueError`). Off by default, no region is read for it and no driver is started; the run log says it was not requested, or logs the correctness note when it was. A record it answered carries `bgc_mac_top_probability` (upstream's `confidence`), `bgc_mac_role` and `bgc_mac_correctness_note` (`models.py`, `types/bgc.ts`, data dictionary); the report says `metadata.bgc_mac` = `requested` / `not_requested` (+ `bgc_mac_reason`). The TSV gains two trailing columns (`bgc_mac_top_probability`, `bgc_mac_role`).
- **Orchestrator's note for T452 (2026-10-28), done:** every record of a run that did not ask for BGC-MAC carries `metadata.bgc_mac_error` starting `skipped (`: `skipped (BGC-MAC is opt-in: --bgc-mac not given)`, or the old `skipped (--skip-bgc-mac)` when the accepted no-op flag was given; a run that asked writes the warnings as before. `metadata.bgc_mac_requested` tells the two apart.
- `cli.py`: `--bgc-mac` (help quotes the note), `--skip-bgc-mac` kept as an accepted no-op that prints a warning (with `--bgc-mac`: usage error, exit 2); `funsuite bgc-mac` help and run quote the note; the `--skip-bgc-map` and `funsuite bgc-map` help and the BGC-MAP run log (`score_pending_bgc_map`) quote the caveat.
- `setup_tools.required_tools_for_step(..., bgc_mac=False)` replaces `skip_bgc_mac` and `chemical_classification_options_from_config` reads `chemical_classification.bgc_mac.enabled`; `funsuite setup` still installs the shared env and assets (`--tools chemical_classification` still selects `bgc_mac_map`).
- Workflow: `chemical_classification.bgc_mac.enabled: false` (config, integration config, `common.smk` keys, rule param, `bgc_mac_cli_options` of the adapter, strategy, rule script); the strategy keeps its registered name `bgc_mac` (renaming it would break every config); `onstart` gate follows the flag. `mem_mb: 16000` was measured with BGC-MAC and is left, with a comment.
- Server: `bgcmac` card removed (`job_manager.py`, `_map_tool_id`, the Chemical Classification step), `bgc_mac=False` passed, `metadata.parameters.chemical_classification.bgc_mac` is `{"requested": false}` (was the ESM limit; BGC-MAP's `esm_working_set_mb` stays).
- **It sets no class anywhere** (audited): the only readers of `bgc_mac_prediction` in `src/` are the producer, the model, `tool_scope.py` and the CLI's count (`TestBgcMacSetsNoClass` pins the set and runs a Terpene answer on an NRPS record: the rule class stays `NRP`); there is no class precedence in the code to remove it from (the web's `classifiedCount` stopped counting it); the merge, the annotation exports and `attach_bgc_annotation` never read it. Live: BGC_039 got BGC-MAC `RiPP` and kept no rule class.

**Web.** `BgcMacProbabilityBar` and `BgcMacEnsembleChart` deleted; the Discovery page's chart, "BGC-MAC Prediction" column and text, `ClassificationTab`, `toolStates.ts`, `serviceReasons.ts`, `completionSummary.ts` and the Home / Help / About texts lose BGC-MAC. A dataset that carries `bgc_mac_*` values loads unchanged and the web shows nothing of it (the `mac`, `cfdown_macfail` and `skipall` scenarios are real records of runs that ran it; the tests prove the tool states are identical with and without those fields). `types/bgc.ts` keeps the five fields, marked NOT DISPLAYED. `frontendGuidelines.test.mjs` fails any BGC-MAC text, file or field read in `web/src` outside `types/bgc.ts` (mutants), and any file that reads `bgc_map_match_score` without `<BgcMapCaveat />`. The BGC-MAP caveat is on the Chemical Structure tab (tile and gauge), the gallery (once), the Explorer column, the chart that sizes points by the score, the Help glossary and the About table; `bgcMapCaveat.test.mjs` keeps the web sentence equal to the Python constant.

**Docs.** `docs/chemical_classification.md` §2.6 (BGC-MAC opt-in, CLI and Snakemake only, the measurements, how to ask), `docs/chemical_structure.md` §4.6 (the caveat), `docs/data_dictionary.md`, `README.md`, `config/README.md` (`chemical_classification.bgc_mac`), `CLAUDE.md`.

**Verified live (real BGC-MAC, a watchdog killing the process tree above 12 GB).** Three real BGCs of the 53-BGC Af293 tree (`BGC_022`, `BGC_039`, `BGC_049`: their consolidated slices are 3 to 6 KB), `FUNSUITE_BGC_MAC_MAP_ESM_MB=2000`: 31 s, 5.3 GB peak; classes equal the full-sample run (Terpene 0.9422, RiPP 0.9951, Other 0.6477). Without the flag: `metadata.bgc_mac = not_requested`, every `bgc_mac_*` null, nothing verified or run. The built app was served over a copy of the older full Af293 tree (51 BGC-MAC values, 4 BGC-MAP scores) in headless Chrome 156: 19 routes (every step page, the Explorer, the BGC page tabs, Help, About) x light/dark x 1280/390 px: no BGC-MAC text in the DOM, its attributes or aria labels, no horizontal overflow, the caveat on every score; the Progress page of a real (failed at pre-flight) job record lists 23 cards and none of BGC-MAC; `GET /api/pipeline/tools` has no `bgcmac`.

**Not verified.** A Snakemake `--use-conda` run with `bgc_mac.enabled: true` (dry run and the gate tests only); a full web job; the BGC-MAC driver ran with the main checkout's funsuite code (the T455 code ran in the CLI process only); Firefox and Safari.

**Left for others.** T466: the completion dialog has no Chemical Classification line any more (its only result card was BGC-MAC's). The memory/threads figures of `config/README.md` were measured with BGC-MAC and are not remeasured without it. The strategy name `bgc_mac` (`chemical_classification.method`) could be renamed in a breaking release.
